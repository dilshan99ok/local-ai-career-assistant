"""Namespace-aware patching of adjacent ordinary text runs in a main-body paragraph."""
import io
from dataclasses import asdict
from zipfile import ZipFile
from lxml import etree as ET

from .docx_export import DOCUMENT_PART, DocxExportError, DocxTarget, TargetInspection, inspect_target, sha256_bytes

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
SPACE = "{http://www.w3.org/XML/1998/namespace}space"


def parse(data):
    return ET.fromstring(data, ET.XMLParser(resolve_entities=False, no_network=True))


def visible(p):
    return "".join(n.text or "" for n in p.iter(W+"t"))


def paragraph(xml, index, expected):
    try:
        root = parse(xml.encode())
        p = list(root.iter(W+"p"))[index]
        if root.getroottree().docinfo.doctype or p.getparent().tag != W+"body" or visible(p) != expected:
            return None
        if sum(visible(node)==expected for node in root.iter(W+"p")) != 1:
            return None
        blocked = {W+t for t in ("hyperlink","fldSimple","ins","del","sdt","drawing","txbxContent","moveTo","moveFrom")}
        if any(n.tag in blocked for n in p.iter()):
            return None
        return p
    except (ET.XMLSyntaxError, IndexError, AttributeError):
        return None


def props(element, name):
    child = element.find(W+name)
    return sha256_bytes(ET.tostring(child) if child is not None else b"")


def cross_target(p, index, start, end, fragment, original, approved, source):
    unsupported = TargetInspection("unsupported", "Only adjacent plain Word runs can be checked.")
    if any(n.tag not in {W+"pPr",W+"r"} for n in p):
        return unsupported
    segments = []
    cursor = 0
    for i, node in enumerate(p.iter(W+"t")):
        run = node.getparent()
        if run.tag != W+"r" or any(n.tag not in {W+"rPr",W+"t"} for n in run):
            return unsupported
        value = node.text or ""
        limit = cursor+len(value)
        if cursor < end and limit > start:
            segments.append((i,max(0,start-cursor),min(len(value),end-cursor),value,props(run,"rPr")))
        cursor = limit
    if len(segments)<2 or any(n.tag not in {W+"rPr",W+"t"} for r in p.findall(W+"r") for n in r):
        return unsupported
    first = segments[0]
    target = DocxTarget(DOCUMENT_PART,index,first[0],first[1],first[2],fragment,props(p,"pPr"),
                        first[4],tuple(segments),sha256_bytes(source),original,approved)
    return TargetInspection("unsupported","Check this edit across Word runs before downloading.",target)


def patch_runs(source, targets):
    with ZipFile(io.BytesIO(source)) as package:
        infos = package.infolist()
        parts = {entry.filename: package.read(entry) for entry in infos}
    if len(parts)!=len(infos) or len(set(t.paragraph_index for t in targets))!=len(targets):
        raise DocxExportError("Duplicate document parts or overlapping edits.")
    root = parse(parts[DOCUMENT_PART])
    paragraphs = list(root.iter(W+"p"))
    expected = [visible(p) for p in paragraphs]
    manifest = []
    for t in targets:
        if inspect_target(source,t.original,t.approved,allow_cross=True).target != t:
            raise DocxExportError("The source or approved wording changed. Review the edit again.")
        p = paragraphs[t.paragraph_index]
        nodes = list(p.iter(W+"t"))
        paragraph_hash = sha256_bytes(visible(p).encode())
        expected[t.paragraph_index] = visible(p).replace(t.original,t.approved,1)
        segments = t.segments or ((t.text_node_index,t.local_start,t.local_end,nodes[t.text_node_index].text or "",t.run_properties_sha256),)
        for j,(i,start,end,text,_) in enumerate(segments):
            node = nodes[i]
            node.text = text[:start]+(t.replacement_text if j==0 else "")+text[end:]
            if node.text.strip()!=node.text:
                node.set(SPACE,"preserve")
        manifest.append(dict(asdict(t),schema=2,segments=segments,paragraph_hash=paragraph_hash,
                             approved_hash=sha256_bytes(t.approved.encode())))
    output = io.BytesIO()
    with ZipFile(output,"w") as z:
        for info in infos:
            z.writestr(info,ET.tostring(root,encoding="UTF-8",xml_declaration=True,standalone=True)
                       if info.filename==DOCUMENT_PART else parts[info.filename])
    with ZipFile(output) as z:
        result = parse(z.read(DOCUMENT_PART))
        if ([visible(p) for p in result.iter(W+"p")]!=expected or
                any(z.read(n)!=data for n,data in parts.items() if n!=DOCUMENT_PART)):
            raise DocxExportError("Unexpected text or package changes.")
        def structure(tree):
            for node in tree.iter(W+"t"):
                node.text = None
                node.attrib.pop(SPACE,None)
            return ET.tostring(tree,method="c14n")
        if structure(result)!=structure(parse(parts[DOCUMENT_PART])):
            raise DocxExportError("Word formatting or document structure changed.")
    return output.getvalue(),manifest
