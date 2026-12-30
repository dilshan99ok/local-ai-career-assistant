import io
import unittest
import tempfile
from dataclasses import replace
from pathlib import Path
from zipfile import ZipFile
import pymupdf as pdf
from app.docx_export import apply_targets, inspect_target, DocxExportError
from app.layout import compare
from app.cv_library import extract_docx_text
from tests.test_api import make_docx


def fixture(edit):
    buf = io.BytesIO()
    with ZipFile(io.BytesIO(make_docx("Testing example", split_at=7))) as src, ZipFile(buf,"w") as dst:
        for item in src.infolist():
            raw = src.read(item)
            dst.writestr(item, edit(raw.decode()).encode() if item.filename=="word/document.xml" else raw)
        dst.writestr("word/header1.xml", "<header/>")
    return buf.getvalue()


class WordLayout(unittest.TestCase):
    def test_preserve_styles_whitespace_empty_runs_and_manifest(self):
        src = fixture(lambda x:x.replace("</w:r><w:r>",'</w:r><w:r><w:t></w:t></w:r><w:r>'))
        original = "Testing example"
        expected = "Test revised Example"
        t = inspect_target(src,original,expected,allow_cross=True).target
        self.assertEqual(len(t.segments),3)
        out, manifest = apply_targets(src,[t])
        self.assertEqual(out,apply_targets(src,[t])[0])
        self.assertEqual(manifest[0]["schema"],2)
        self.assertEqual(extract_docx_text(out),expected)
        self.assertEqual(extract_docx_text(src),original)
        with ZipFile(io.BytesIO(out)) as package:
            self.assertIn(b'<w:i/>',package.read("word/document.xml"))
            self.assertEqual(package.read("word/header1.xml"),b"<header/>")
        with self.assertRaises(DocxExportError):
            apply_targets(src,[replace(t,replacement_text="unapproved")])

    def test_spaces_and_numbered_paragraphs(self):
        src = fixture(lambda x:x.replace("<w:pPr>","<w:pPr><w:numPr><w:numId w:val=\"1\"/></w:numPr>"))
        change = inspect_target(src,"Testing example","New text ",allow_cross=True)
        out,_ = apply_targets(src,[change.target])
        with ZipFile(io.BytesIO(out)) as z:
            xml = z.read("word/document.xml")
            self.assertIn(b'xml:space="preserve"',xml)
            self.assertIn(b'<w:numPr>',xml)

    def test_protected_structures(self):
        for tag in ("tbl","sdt","txbxContent","ins","hyperlink","fldSimple","drawing"):
            src = fixture(lambda x:x.replace("<w:p>",f"<w:{tag}><w:p>").replace("</w:p>",f"</w:p></w:{tag}>"))
            self.assertIsNone(inspect_target(src,"Testing example","New example here",allow_cross=True).target)
        dup = fixture(lambda x:x.replace("</w:p>","</w:p><w:p><w:r><w:t>Testing example</w:t></w:r></w:p>"))
        self.assertIsNone(inspect_target(dup,"Testing example","Replacement",allow_cross=True).target)

    def test_render_gate(self):
        def page(text):
            doc = pdf.open()
            p = doc.new_page()
            p.insert_text((70,80),text)
            p.insert_text((70,160),"Unchanged text")
            return doc
        with tempfile.TemporaryDirectory() as tmp, page("Before") as a, page("After") as b:
            args = (a,b,[("Before","After")],Path(tmp))
            self.assertEqual(compare(*args),1)
            b[0].insert_text((70,220),"Unexpected")
            with self.assertRaisesRegex(DocxExportError,"outside"):
                compare(*args)
            b.new_page()
            with self.assertRaisesRegex(DocxExportError,"count"):
                compare(*args)
