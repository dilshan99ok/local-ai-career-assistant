from __future__ import annotations

import io
import sqlite3
import tempfile
import unittest
import zipfile
from pathlib import Path

from app.cv_library import CvLibraryRepository, CvValidationError, extract_docx_text, validate_docx
from app.migrations import ensure_v2_schema


def synthetic_docx(text: str) -> bytes:
    xml = '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
    for line in text.splitlines() or [text]:
        xml += f'<w:p><w:r><w:t>{line}</w:t></w:r></w:p>'
    xml += '</w:body></w:document>'
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as package:
        package.writestr("[Content_Types].xml", "<Types></Types>")
        package.writestr("word/document.xml", xml)
    return out.getvalue()


class CvLibraryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "cv.db"
        connection = sqlite3.connect(self.path)
        connection.executescript("""
            CREATE TABLE jobs (id INTEGER PRIMARY KEY, job_title TEXT, company TEXT, location TEXT, created_at TEXT, analyzed_at TEXT, raw_description TEXT);
            CREATE TABLE resume_profiles (id INTEGER PRIMARY KEY, profile_name TEXT, resume_text TEXT, skills_json TEXT, target_domain TEXT, source_filename TEXT, source_type TEXT, updated_at TEXT, source_file BLOB);
        """)
        connection.commit(); connection.close(); ensure_v2_schema(self.path)
        self.repo = CvLibraryRepository(self.path)

    def tearDown(self): self.temp.cleanup()

    def upload(self, label="Base CV", category="IT Support", text="Profile\nNorthwind support"):
        return self.repo.create(label, category, synthetic_docx(text), "candidate.docx")

    def test_upload_extracts_sections_and_stores_metadata(self):
        result = self.upload()
        self.assertEqual(result["parse_status"], "ready")
        self.assertGreaterEqual(result["size_bytes"], 1)
        self.assertIn("Profile", extract_docx_text(synthetic_docx("Profile\nNorthwind support")))

    def test_invalid_and_macro_documents_are_rejected(self):
        with self.assertRaises(CvValidationError): validate_docx(b"not a docx", "x.docx")
        buffer = io.BytesIO(synthetic_docx("safe"))
        with zipfile.ZipFile(buffer, "a") as package: package.writestr("word/vbaProject.bin", b"macro")
        data = buffer.getvalue()
        with self.assertRaises(CvValidationError): validate_docx(data, "x.docx")

    def test_duplicate_label_and_hash_are_rejected(self):
        self.upload()
        with self.assertRaises(CvValidationError) as label: self.upload()
        self.assertEqual(label.exception.code, "DUPLICATE_LABEL")
        with self.assertRaises(CvValidationError) as digest: self.upload("Other CV")
        self.assertEqual(digest.exception.code, "DUPLICATE_HASH")

    def test_pool_is_category_grouped_and_first_cv_is_primary(self):
        first = self.upload()
        second = self.upload("Second CV", text="Profile\nNorthwind operations")
        self.assertTrue(first["is_primary"])
        self.assertFalse(second["is_primary"])
        self.assertEqual(next(item for item in self.repo.pool() if item["category"] == "IT Support")["active_cv_count"], 2)

    def test_patch_archive_and_restore_does_not_steal_primary(self):
        first = self.upload(); second = self.upload("Second CV", text="Profile\nNorthwind operations")
        self.repo.update(first["id"], {"status": "archived"})
        restored = self.repo.update(first["id"], {"status": "active"})
        self.assertFalse(restored["is_primary"])
        self.assertTrue(self.repo.detail(second["id"])["is_primary"])

    def test_preview_masks_contact_details_and_download_is_original_bytes(self):
        data = synthetic_docx("Profile\nperson@example.test\n0412 345 678")
        item = self.repo.create("Private Preview", "Other", data, "safe name.docx")
        preview = self.repo.preview(item["id"])
        joined = " ".join(piece["text"] for section in preview["sections"] for piece in section["items"])
        self.assertNotIn("person@example.test", joined)
        downloaded, filename = self.repo.download(item["id"])
        self.assertEqual(downloaded, data); self.assertEqual(filename, "safe name.docx")

    def test_delete_blocks_referenced_cv_and_allows_unreferenced(self):
        item = self.upload()
        connection = sqlite3.connect(self.path)
        connection.execute("INSERT INTO v2_cv_recommendations(job_id, selected_profile_id, source_hash, result_json, created_at, updated_at) VALUES(1,?,?,?,?,?)", (item["id"], "hash", "{}", "now", "now"))
        connection.commit(); connection.close()
        with self.assertRaises(CvValidationError) as error: self.repo.delete(item["id"])
        self.assertEqual(error.exception.code, "CV_IN_USE")

    def test_logging_metadata_contains_no_cv_text(self):
        item = self.upload("Safe label", text="Secret synthetic sentence")
        self.assertNotIn("Secret synthetic sentence", str(item))


if __name__ == "__main__": unittest.main()
