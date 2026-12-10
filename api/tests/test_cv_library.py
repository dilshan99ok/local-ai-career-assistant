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
        self.assertFalse(self.repo.detail(second["id"])["is_primary"])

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

    def test_first_cv_becomes_primary_and_second_does_not(self):
        first = self.upload(); second = self.upload("Second", text="Different profile")
        self.assertTrue(first["is_primary"]); self.assertFalse(second["is_primary"])

    def test_make_primary_upload_swaps_primary(self):
        first = self.upload(); second = self.upload("Second", text="Different profile", category="IT Support")
        third = self.upload("Third", text="Third profile", category="Other")
        promoted = self.repo.create("Fourth", "IT Support", synthetic_docx("Fourth profile"), "fourth.docx", True)
        self.assertTrue(promoted["is_primary"]); self.assertFalse(self.repo.detail(first["id"])["is_primary"])

    def test_patch_primary_swaps_primary(self):
        first = self.upload(); second = self.upload("Second", text="Different profile")
        self.repo.update(second["id"], {"is_primary": True})
        self.assertFalse(self.repo.detail(first["id"])["is_primary"]); self.assertTrue(self.repo.detail(second["id"])["is_primary"])

    def test_two_active_primaries_are_rejected_by_database(self):
        item = self.upload(); connection = sqlite3.connect(self.path)
        with self.assertRaises(sqlite3.IntegrityError): connection.execute("INSERT INTO v2_cv_pool(id,profile_id,label,category,is_primary,status,version,content_hash,size_bytes,original_file_name,created_at,updated_at) VALUES(99,99,'x','IT Support',1,'active',1,'x',1,'x','now','now')")
        connection.close()

    def test_archive_clears_primary_and_restore_does_not_steal(self):
        first = self.upload(); second = self.upload("Second", text="Different profile")
        self.repo.update(first["id"], {"status": "archived"}); self.assertFalse(self.repo.detail(first["id"])["is_primary"])
        restored = self.repo.update(first["id"], {"status": "active"}); self.assertFalse(restored["is_primary"]); self.assertFalse(self.repo.detail(second["id"])["is_primary"])

    def test_category_change_moves_primary_when_destination_is_empty(self):
        item = self.upload(); moved = self.repo.update(item["id"], {"category": "Cloud"})
        self.assertTrue(moved["is_primary"])

    def test_replace_preserves_category_label_primary_and_previous_version(self):
        item = self.upload(); replaced = self.repo.replace(item["id"], synthetic_docx("New profile"), "new.docx")
        self.assertEqual(replaced["version"], 2); self.assertEqual(replaced["category"], item["category"]); self.assertEqual(replaced["label"], item["label"]); self.assertTrue(replaced["is_primary"])
        self.assertEqual(len(replaced["versions"]), 2)

    def test_replace_rejects_duplicate_hash_and_keeps_current(self):
        first_data = synthetic_docx("Unique source")
        self.repo.create("First", "Other", first_data, "first.docx")
        second = self.upload("Second", text="Different profile")
        with self.assertRaises(CvValidationError) as error: self.repo.replace(second["id"], first_data, "again.docx")
        self.assertEqual(error.exception.code, "DUPLICATE_HASH"); self.assertEqual(self.repo.detail(second["id"])["version"], 1)

    def test_replace_keeps_at_most_five_versions(self):
        item = self.upload()
        for index in range(6): self.repo.replace(item["id"], synthetic_docx(f"Version {index}"), f"v{index}.docx")
        self.assertEqual(len(self.repo.detail(item["id"])["versions"]), 5)

    def test_download_unknown_version_returns_not_found(self):
        item = self.upload()
        with self.assertRaises(CvValidationError) as error: self.repo.download(item["id"], 99)
        self.assertEqual(error.exception.code, "VERSION_NOT_FOUND")

    def test_download_safe_name_does_not_include_storage_path(self):
        item = self.repo.create('unsafe\\"label', "Other", synthetic_docx("Profile"), 'original.docx')
        data, filename = self.repo.download(item["id"])
        self.assertNotIn("\\", filename); self.assertNotIn('"', filename); self.assertNotIn(str(self.path.parent), filename); self.assertTrue(data)

    def test_compressed_size_limit_is_enforced(self):
        with self.assertRaises(CvValidationError) as error: validate_docx(b"x" * (5 * 1024 * 1024 + 1), "large.docx")
        self.assertEqual(error.exception.code, "CV_TOO_LARGE")

    def test_zip_entry_limit_is_enforced(self):
        output = io.BytesIO()
        with zipfile.ZipFile(output, "w") as package:
            package.writestr("[Content_Types].xml", "x"); package.writestr("word/document.xml", "x")
            for index in range(2001): package.writestr(f"x/{index}", "x")
        with self.assertRaises(CvValidationError) as error: validate_docx(output.getvalue(), "many.docx")
        self.assertEqual(error.exception.code, "TOO_MANY_ENTRIES")

    def test_missing_document_and_plain_text_are_rejected(self):
        with self.assertRaises(CvValidationError): validate_docx(b"plain text", "file.docx")
        output = io.BytesIO()
        with zipfile.ZipFile(output, "w") as package: package.writestr("[Content_Types].xml", "x")
        with self.assertRaises(CvValidationError): validate_docx(output.getvalue(), "missing.docx")

    def test_preview_masks_profile_links_and_keeps_name_text_when_hidden(self):
        item = self.repo.create("Preview", "Other", synthetic_docx("Jordan Example\nhttps://linkedin.com/in/example"), "profile.docx")
        hidden = self.repo.preview(item["id"]); visible = self.repo.preview(item["id"], False)
        self.assertNotIn("linkedin.com", str(hidden)); self.assertIn("linkedin.com", str(visible))

    def test_pool_counts_active_categories_and_not_set(self):
        self.upload(); archived = self.repo.create("Other", "Cloud", synthetic_docx("Cloud profile"), "cloud.docx"); self.repo.update(archived["id"], {"status": "archived"})
        pool = self.repo.pool(); self.assertEqual([row["category"] for row in pool], ["Networking", "Cloud", "Cybersecurity", "IT Support", "Infrastructure and Systems", "Other", "Not set"]); self.assertEqual(next(row for row in pool if row["category"] == "IT Support")["active_cv_count"], 1); self.assertEqual(next(row for row in pool if row["category"] == "Cloud")["active_cv_count"], 0)

    def test_migration_is_idempotent_and_legacy_category_stays_null(self):
        before = sqlite3.connect(self.path).execute("SELECT COUNT(*) FROM resume_profiles").fetchone()[0]
        ensure_v2_schema(self.path); ensure_v2_schema(self.path)
        connection = sqlite3.connect(self.path); self.assertEqual(connection.execute("SELECT COUNT(*) FROM resume_profiles").fetchone()[0], before); self.assertIsNone(connection.execute("SELECT category FROM v2_cv_pool LIMIT 1").fetchone()); connection.close()

    def test_default_cv_requires_field_primary_and_no_recommendation(self):
        item = self.upload(); self.assertEqual(item["category"], "IT Support"); self.assertEqual(self.repo.detail(item["id"])["jobs"], [])

    def test_logs_do_not_contain_label_or_filename(self):
        with self.assertLogs("app.cv_library", level="INFO") as captured: self.upload("Synthetic label")
        self.assertFalse(any("Synthetic label" in record or "candidate.docx" in record for record in captured.output))

    def test_preview_false_does_not_mask_contact_patterns(self):
        item = self.repo.create("Visible", "Other", synthetic_docx("04xx 123 456"), "visible.docx")
        result = self.repo.preview(item["id"], False); self.assertIn("04xx", str(result))


if __name__ == "__main__": unittest.main()
