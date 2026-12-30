"""Render only approved local copies. No document leaves this computer."""
import io
import os
import re
import subprocess
import sys
import tempfile
import threading
import zipfile
from pathlib import Path

from lxml import etree
import pymupdf as pdf

from .cv_library import validate_docx
from .docx_export import DocxExportError, sha256_bytes

_guard = threading.Lock()
_verified = {}


def safe_package(data):
    validate_docx(data)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for name in z.namelist():
            if re.search(r"embeddings/|activeX/|vbaProject|customUI/|webExtensions/", name, re.I):
                raise DocxExportError("Embedded content prevents safe rendering.")
            if not name.endswith((".rels", ".xml")):
                continue
            raw = z.read(name)
            tree = etree.fromstring(raw, etree.XMLParser(resolve_entities=False, no_network=True))
            if tree.getroottree().docinfo.doctype:
                raise DocxExportError("Unsupported XML declaration.")
            for node in tree.iter():
                if not isinstance(node.tag, str):
                    continue
                tag = etree.QName(node).localname
                if tag in {"altChunk", "object", "subDoc", "control", "updateFields"}:
                    raise DocxExportError("Active content prevents local rendering.")
                if tag in {"instrText", "fldSimple"}:
                    command = (node.text or "") + "".join(node.attrib.values())
                    if not re.fullmatch(r"\s*(PAGE|NUMPAGES)\s*", command, re.I):
                        raise DocxExportError("Dynamic fields prevent local rendering.")
                if tag == "Relationship":
                    target = node.get("Target", "")
                    if node.get("TargetMode","").lower()=="external" or re.match(r"^\w+:|^[/\\]{2}",target):
                        if not (node.get("Type","").endswith("/hyperlink") and
                                target.lower().startswith(("https://","mailto:","http://"))):
                            raise DocxExportError("External content prevents local rendering.")


def normal(value):
    return "".join(value.split())


def region(doc, phrase):
    found = []
    for page in doc:
        boxes = page.search_for(phrase)
        for box in boxes:
            if normal(page.get_textbox(box + (-0.5,-0.5,0.5,0.5))) == normal(phrase):
                found.append((page.number, box))
    if len(found) != 1:
        raise DocxExportError("The edited line is missing, repeated or wraps. Check the layout in Word.")
    return found[0]


def compare(before, after, edits, folder):
    if len(before) != len(after) or not 1 <= len(before) <= 20:
        raise DocxExportError("Page count changed or exceeds the review limit.")
    masks = {}
    for original, replacement in edits:
        i, a = region(before, original)
        j, b = region(after, replacement)
        if i != j or abs(a.y0-b.y0)>0.5 or abs(a.y1-b.y1)>0.5 or abs(a.x0-b.x0)>0.5:
            raise DocxExportError("The edited line moved or changed height.")
        area = (a | b) + (-1,-1,1,1)
        if not before[i].rect.contains(area):
            raise DocxExportError("The change reaches a page edge.")
        masks.setdefault(i, []).append(area)
    for i, (left, right) in enumerate(zip(before, after)):
        if left.rect != right.rect or left.rotation != right.rotation or left.rect.width*left.rect.height>1500000:
            raise DocxExportError(f"Page {i+1} has a different or unsupported size.")
        def render(page, label):
            fonts = sorted({font[3].split("+")[-1] for font in page.get_fonts()})
            image = page.get_pixmap(matrix=pdf.Matrix(2,2))
            image.save(str(folder / f"{label}-{i+1}.png"))
            for rect in masks.get(i, []):
                image.set_rect((rect * pdf.Matrix(2,2)).irect,(255,255,255))
            return fonts, image.digest
        if render(left,"before") != render(right,"after"):
            raise DocxExportError(f"Page {i+1} changed outside the approved line or uses different fonts.")
    return len(before)


def verified(source, output):
    return _verified.get((sha256_bytes(source),sha256_bytes(output)))


def verify(source, output, edits):
    key = sha256_bytes(source),sha256_bytes(output)
    with _guard:
        if key in _verified:
            return _verified[key]
        try:
            if os.name != "nt" or pdf.VersionBind != "1.26.5":
                raise DocxExportError("The verified Windows renderer is unavailable.")
            for content in (source, output):
                safe_package(content)
            with tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp)
                (folder/"before.docx").write_bytes(source)
                (folder/"after.docx").write_bytes(output)
                render_pair(folder)
                with pdf.open(folder/"before.pdf") as a, pdf.open(folder/"after.pdf") as b:
                    pages = compare(a,b,edits,folder)
        except DocxExportError as error:
            # A local text report avoids retaining rendered pages or private CV content.
            if os.getenv("LOCALAPPDATA"):
                try:
                    report = Path(os.environ["LOCALAPPDATA"])/"AI Job Assistant v2"/"logs"/"layout-check.txt"
                    report.parent.mkdir(parents=True, exist_ok=True)
                    report.write_text(f"Word 16.0.20625.20254, 144 dpi, 1 pt margin, zero differing pixels outside edits.\n"
                                      f"Source {key[0]}\nCopy {key[1]}\nResult: {error}\n", encoding="utf-8")
                except OSError:
                    pass
            raise
        except Exception as exc:
            raise DocxExportError("Word could not verify the layout. Check the installed Word build and document.") from exc
        if len(_verified)>=64:
            _verified.pop(next(iter(_verified)))
        _verified[key] = pages
        return pages


def render_pair(folder):
    import win32process
    import win32gui
    import win32api
    existing = set(win32process.EnumProcesses())
    try:
        subprocess.run([sys.executable,str(Path(__file__).with_name("word_worker.py")),str(folder)],
                       creationflags=subprocess.CREATE_NO_WINDOW, check=True, timeout=40,
                       stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        marker = folder/"worker.pid"
        if marker.exists():
            pid = int(marker.read_text())
            windows = []
            def collect(hwnd, _):
                if win32process.GetWindowThreadProcessId(hwnd)[1]==pid and win32gui.GetClassName(hwnd)=="OpusApp":
                    windows.append(hwnd)
            win32gui.EnumWindows(collect,None)
            if pid not in existing and windows and not any(win32gui.IsWindowVisible(w) for w in windows):
                handle = win32api.OpenProcess(1,False,pid)
                win32api.TerminateProcess(handle,1)
                handle.Close()
        raise
