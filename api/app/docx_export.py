from __future__ import annotations

import hashlib
import html
import io
import json
import re
import zipfile
from dataclasses import asdict, dataclass
from xml.sax.saxutils import escape


DOCUMENT_PART = "word/document.xml"
PARAGRAPH_PATTERN = re.compile(r"<w:p(?:\s[^>]*)?>.*?</w:p>", re.DOTALL)
TEXT_PATTERN = re.compile(r"(<w:t(?:\s[^>]*)?>)(.*?)(</w:t>)", re.DOTALL)
UNSUPPORTED_MARKERS = ("<w:tbl", "<w:txbxContent", "<w:fldChar", "<w:instrText")


class DocxExportError(RuntimeError):
    pass


@dataclass(frozen=True)
class DocxTarget:
    part_name: str
    paragraph_index: int
    text_node_index: int
    local_start: int
    local_end: int
    replacement_text: str
    paragraph_properties_sha256: str
    run_properties_sha256: str
    segments: tuple = ()
    source_hash: str = ""
    original: str = ""
    approved: str = ""


@dataclass(frozen=True)
class TargetInspection:
    state: str
    reason: str
    target: DocxTarget | None = None


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _visible_text(paragraph_xml: str) -> str:
    return "".join(html.unescape(match.group(2)) for match in TEXT_PATTERN.finditer(paragraph_xml))


def _property_hash(xml: str, tag: str) -> str:
    match = re.search(rf"<{tag}(?:\s[^>]*)?>.*?</{tag}>", xml, re.DOTALL)
    return sha256_bytes((match.group(0) if match else "").encode("utf-8"))


def _changed_span(original: str, replacement: str) -> tuple[int, int, str] | None:
    if original == replacement:
        return None
    prefix = 0
    limit = min(len(original), len(replacement))
    while prefix < limit and original[prefix] == replacement[prefix]:
        prefix += 1
    suffix = 0
    remaining_original = len(original) - prefix
    remaining_replacement = len(replacement) - prefix
    while (
        suffix < remaining_original
        and suffix < remaining_replacement
        and original[len(original) - suffix - 1] == replacement[len(replacement) - suffix - 1]
    ):
        suffix += 1
    original_end = len(original) - suffix
    replacement_end = len(replacement) - suffix
    return prefix, original_end, replacement[prefix:replacement_end]


def inspect_target(source_docx: bytes, original: str, replacement: str, *, allow_cross=False) -> TargetInspection:
    if not source_docx or not zipfile.is_zipfile(io.BytesIO(source_docx)):
        return TargetInspection("unavailable", "The selected CV does not contain a valid source DOCX.")
    with zipfile.ZipFile(io.BytesIO(source_docx)) as package:
        if DOCUMENT_PART not in package.namelist():
            return TargetInspection("unsupported", "The source DOCX has no editable main document part.")
        try:
            document_xml = package.read(DOCUMENT_PART).decode("utf-8")
        except UnicodeDecodeError:
            return TargetInspection("unsupported", "The main DOCX document uses an unsupported XML encoding.")

    matches: list[tuple[int, str, str]] = []
    for index, paragraph_match in enumerate(PARAGRAPH_PATTERN.finditer(document_xml)):
        paragraph_xml = paragraph_match.group(0)
        visible = _visible_text(paragraph_xml)
        # The CV parser trims whitespace and removes literal bullet prefixes.
        prefix = re.match(r"^\s*(?:[-*•]\s+)?", visible).group()
        if visible == original:
            matches.append((index, paragraph_xml, ""))
        elif visible[len(prefix):].rstrip() == original:
            matches.append((index, paragraph_xml, prefix))
    if not matches:
        return TargetInspection("unsupported", "The exact approved source passage was not found in the original DOCX.")
    if len(matches) > 1:
        return TargetInspection("unsupported", "The approved source passage occurs more than once in the original DOCX.")

    paragraph_index, paragraph_xml, prefix = matches[0]
    from .word_runs import paragraph
    para = paragraph(document_xml, paragraph_index, _visible_text(paragraph_xml))
    if para is None or any(c in replacement for c in "\n\r\t"):
        return TargetInspection("unsupported", "This passage contains a protected Word structure.")
    if any(marker in paragraph_xml for marker in UNSUPPORTED_MARKERS):
        return TargetInspection("unsupported", "The passage is inside an unsupported DOCX structure.")
    changed = _changed_span(original, replacement)
    if changed is None:
        return TargetInspection("unavailable", "The approved wording does not change the source passage.")
    change_start, change_end, replacement_fragment = changed

    change_start += len(prefix)
    change_end += len(prefix)
    offset = 0
    containing: list[tuple[int, re.Match[str], int, int]] = []
    text_matches = list(TEXT_PATTERN.finditer(paragraph_xml))
    for node_index, match in enumerate(text_matches):
        node_text = html.unescape(match.group(2))
        node_start, node_end = offset, offset + len(node_text)
        if change_start == change_end:
            inside = node_start <= change_start <= node_end
        else:
            inside = node_start <= change_start and change_end <= node_end
        if inside:
            containing.append((node_index, match, node_start, node_end))
        offset = node_end
    if len(containing) != 1:
        if allow_cross and change_end > change_start:
            from .word_runs import cross_target
            return cross_target(para, paragraph_index, change_start, change_end, replacement_fragment,
                                original, replacement, source_docx)
        return TargetInspection(
            "unsupported",
            "The approved change crosses formatted DOCX runs and cannot be applied safely.",
        )
    node_index, text_match, node_start, _node_end = containing[0]
    local_start = change_start - node_start
    local_end = change_end - node_start

    run_start = paragraph_xml.rfind("<w:r", 0, text_match.start())
    run_end = paragraph_xml.find("</w:r>", text_match.end())
    if run_start < 0 or run_end < 0:
        return TargetInspection("unsupported", "The target text is not contained in a standard DOCX run.")
    run_xml = paragraph_xml[run_start : run_end + len("</w:r>")]
    target = DocxTarget(
        part_name=DOCUMENT_PART,
        paragraph_index=paragraph_index,
        text_node_index=node_index,
        local_start=local_start,
        local_end=local_end,
        replacement_text=replacement_fragment,
        paragraph_properties_sha256=_property_hash(paragraph_xml, "w:pPr"),
        run_properties_sha256=_property_hash(run_xml, "w:rPr"),
        source_hash=sha256_bytes(source_docx), original=original, approved=replacement,
    )
    return TargetInspection("ready", "The exact passage maps to one safely editable DOCX text run.", target)


def apply_targets(source_docx: bytes, targets: list[DocxTarget]) -> tuple[bytes, list[dict]]:
    if not targets:
        raise DocxExportError("At least one approved DOCX edit is required.")
    if any(t.segments for t in targets):
        from .word_runs import patch_runs
        return patch_runs(source_docx, targets)
    source_stream = io.BytesIO(source_docx)
    with zipfile.ZipFile(source_stream) as source_package:
        original_parts = {info.filename: source_package.read(info.filename) for info in source_package.infolist()}
        infos = source_package.infolist()
    document_xml = original_parts[DOCUMENT_PART].decode("utf-8")
    manifest: list[dict] = []

    for target in sorted(targets, key=lambda item: item.paragraph_index, reverse=True):
        paragraphs = list(PARAGRAPH_PATTERN.finditer(document_xml))
        if target.paragraph_index >= len(paragraphs):
            raise DocxExportError("A DOCX target changed before export could be completed.")
        paragraph_match = paragraphs[target.paragraph_index]
        paragraph_xml = paragraph_match.group(0)
        text_matches = list(TEXT_PATTERN.finditer(paragraph_xml))
        if target.text_node_index >= len(text_matches):
            raise DocxExportError("A DOCX text run changed before export could be completed.")
        text_match = text_matches[target.text_node_index]
        node_text = html.unescape(text_match.group(2))
        updated_text = (
            node_text[: target.local_start]
            + target.replacement_text
            + node_text[target.local_end :]
        )
        opening = text_match.group(1)
        if updated_text.strip() != updated_text and "xml:space" not in opening:
            opening = opening[:-1] + ' xml:space="preserve">'
        updated_node = opening + escape(updated_text) + text_match.group(3)
        updated_paragraph = (
            paragraph_xml[: text_match.start()]
            + updated_node
            + paragraph_xml[text_match.end() :]
        )
        if _property_hash(updated_paragraph, "w:pPr") != target.paragraph_properties_sha256:
            raise DocxExportError("Paragraph formatting changed unexpectedly during export.")
        run_start = updated_paragraph.rfind("<w:r", 0, text_match.start())
        run_end = updated_paragraph.find("</w:r>", text_match.start())
        run_xml = updated_paragraph[run_start : run_end + len("</w:r>")]
        if _property_hash(run_xml, "w:rPr") != target.run_properties_sha256:
            raise DocxExportError("Run formatting changed unexpectedly during export.")
        document_xml = (
            document_xml[: paragraph_match.start()]
            + updated_paragraph
            + document_xml[paragraph_match.end() :]
        )
        manifest.append(asdict(target))

    updated_parts = dict(original_parts)
    updated_parts[DOCUMENT_PART] = document_xml.encode("utf-8")
    changed_parts = [name for name in original_parts if original_parts[name] != updated_parts[name]]
    if changed_parts != [DOCUMENT_PART]:
        raise DocxExportError("An unrelated DOCX package part changed during export.")

    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as destination:
        for info in infos:
            destination.writestr(info, updated_parts[info.filename])
    return output.getvalue(), manifest


def manifest_json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)
