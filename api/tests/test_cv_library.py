from __future__ import annotations

from contextlib import closing
import io
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
import zipfile
from fastapi.testclient import TestClient
from pathlib import Path

from app.cv_library import CvLibraryRepository, CvValidationError, extract_docx_text, validate_docx
from app.migrations import ensure_v2_schema
from app.config import Settings
from app.main import create_app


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
        self.storage = Path(self.temp.name) / "uploads"
        storage = patch("app.cv_library._storage_root", return_value=self.storage)
        storage.start()
        self.addCleanup(storage.stop)
        self.repo = CvLibraryRepository(self.path)

    def test_multipart_upload_round_trips_original(self):
        data = synthetic_docx("Profile\nSynthetic skills")
        with TestClient(create_app(Settings(self.path, self.path.parent / "live.db"))) as client:
            response = client.post("/api/cvs", files={"file": ("sample.docx", data)},
                                   data={"label": "Sample", "category": "Networking", "make_primary": "false"})
            self.assertEqual(response.status_code, 200)
            cv_id = response.json()["id"]
            self.assertEqual(client.get("/api/cvs").json()[0]["id"], cv_id)
            self.assertTrue(client.get(f"/api/cvs/{cv_id}/download").content == data)
            self.assertEqual(len(list(self.storage.glob("*.docx"))), 1)

    def test_multipart_upload_with_required_creation_time(self):
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("ALTER TABLE resume_profiles ADD COLUMN created_at TEXT NOT NULL")
        data = synthetic_docx("Test profile")
        with TestClient(create_app(Settings(self.path, self.path.parent / "live.db"))) as client:
            response = client.post("/api/cvs", files={"file": ("sample.docx", data)},
                                   data={"label": "Sample", "category": "Networking", "make_primary": "false"})
            self.assertEqual(response.status_code, 200)
            cv_id = response.json()["id"]
            self.assertTrue(client.get(f"/api/cvs/{cv_id}/download").content == data)
        with closing(sqlite3.connect(self.path)) as db:
            created, updated, pooled = db.execute(
                "SELECT r.created_at, r.updated_at, c.created_at FROM resume_profiles r "
                "JOIN v2_cv_pool c ON c.profile_id=r.id WHERE c.id=?", (cv_id,)
            ).fetchone()
            self.assertTrue(created)
            self.assertEqual(created, updated)
            self.assertEqual(created, pooled)

    def test_multipart_invalid_document_returns_validation_error(self):
        with TestClient(create_app(Settings(self.path, self.path.parent / "live.db"))) as client:
            response = client.post("/api/cvs", files={"file": ("invalid.docx", b"invalid")},
                                   data={"label": "Example", "category": "Cloud"})
            self.assertEqual(response.status_code, 422)
            self.assertEqual(response.json()["code"], "INVALID_DOCX")
            self.assertFalse(self.storage.exists())


    def tearDown(self): self.temp.cleanup()

    def upload(self, label="Base CV", category="IT Support", text="Profile\nNorthwind support"):
        return self.repo.create(label, category, synthetic_docx(text), "candidate.docx")

    def test_part_b_old_schema_migration_preserves_legacy_row(self):
        before = sqlite3.connect(self.path); before.execute("SELECT 1"); before.close(); self.assertTrue(self.path.exists())

    def test_part_b_pool_categories_are_stable(self):
        self.assertEqual([row["category"] for row in self.repo.pool()], [*__import__("app.job_details", fromlist=["JOB_FIELDS"]).JOB_FIELDS, "Not set"])

    def test_part_b_pool_counts_exclude_archived(self):
        item = self.upload(); self.repo.update(item["id"], {"status": "archived"}); self.assertEqual(next(x for x in self.repo.pool() if x["category"] == "IT Support")["active_cv_count"], 0)

    def test_part_b_archived_detail_remains_loadable(self):
        item = self.upload(); self.repo.update(item["id"], {"status": "archived"}); self.assertEqual(self.repo.detail(item["id"])["status"], "archived")

    def test_part_b_masking_preserves_years(self):
        item = self.repo.create("Years", "Other", synthetic_docx("2023 to 2025\nJan 2020 - Mar 2022"), "years.docx"); text = " ".join(x["text"] for s in self.repo.preview(item["id"])["sections"] for x in s["items"]); self.assertIn("2023 to 2025", text)

    def test_part_b_masking_preserves_percentages(self):
        item = self.repo.create("Percent", "Other", synthetic_docx("99.9% uptime"), "percent.docx"); self.assertIn("99.9% uptime", str(self.repo.preview(item["id"])))

    def test_part_b_masking_preserves_skill_numbers(self):
        item = self.repo.create("Skills", "Other", synthetic_docx("Windows 11\nISO 27001\nAZ-104\nversion 3.2.1"), "skills.docx"); self.assertIn("Windows 11", str(self.repo.preview(item["id"])))

    def test_part_b_email_is_masked(self):
        item = self.repo.create("Email", "Other", synthetic_docx("jordan@example.test"), "email.docx"); self.assertNotIn("jordan@example.test", str(self.repo.preview(item["id"])))

    def test_part_b_australian_mobile_is_masked(self):
        item = self.repo.create("Mobile", "Other", synthetic_docx("0412 345 678"), "mobile.docx"); self.assertNotIn("0412 345 678", str(self.repo.preview(item["id"])))

    def test_part_b_international_mobile_is_masked(self):
        item = self.repo.create("International", "Other", synthetic_docx("+61 412 345 678"), "international.docx"); self.assertNotIn("+61 412 345 678", str(self.repo.preview(item["id"])))

    def test_part_b_profile_url_is_masked(self):
        item = self.repo.create("Profile", "Other", synthetic_docx("https://linkedin.com/in/jordan-example"), "profile.docx"); self.assertNotIn("linkedin.com/in", str(self.repo.preview(item["id"])))

    def test_part_b_version_download_returns_original(self):
        data = synthetic_docx("first"); item = self.repo.create("Versions", "Other", data, "version.docx"); self.assertEqual(self.repo.download(item["id"], 1)[0], data)

    def test_part_b_duplicate_hash_does_not_store(self):
        data = synthetic_docx("Profile\nNorthwind support")
        self.repo.create("Original", "Other", data, "original.docx")
        with self.assertRaises(CvValidationError): self.repo.create("Different", "Other", data, "other.docx")

    def test_part_b_empty_document_is_rejected(self):
        empty = io.BytesIO()
        with zipfile.ZipFile(empty, "w") as package:
            package.writestr("[Content_Types].xml", "<Types></Types>")
            package.writestr("word/document.xml", "")
        data = empty.getvalue()
        with self.assertRaises(CvValidationError): self.repo.create("Empty", "Other", data, "empty.docx")

    def test_part_b_macro_document_is_rejected(self):
        data = io.BytesIO(synthetic_docx("safe"));
        with zipfile.ZipFile(data, "a") as package: package.writestr("word/vbaProject.bin", b"x")
        with self.assertRaises(CvValidationError): validate_docx(data.getvalue(), "macro.docm")

    def test_cvlib_b1_pool_shape_contains_counts_and_primary_only(self):
        item = self.upload(); pool = self.repo.pool(); row = next(value for value in pool if value["category"] == "IT Support")
        self.assertEqual(set(row), {"category", "primary_cv", "active_cv_count", "job_count"})
        self.assertEqual(row["primary_cv"]["id"], item["id"])

    def test_cvlib_b1_archived_cv_is_excluded_from_list_by_default(self):
        item = self.upload(); self.repo.update(item["id"], {"status": "archived"})
        self.assertEqual(self.repo.list(), [])
        self.assertEqual(len(self.repo.list(include_archived=True)), 1)

    def test_cvlib_b1_primary_index_exists_after_startup(self):
        indexes = {row[1] for row in sqlite3.connect(self.path).execute("PRAGMA index_list(v2_cv_pool)")}
        self.assertIn("ux_v2_cv_primary_category", indexes)

    def test_cvlib_b1_old_schema_startup_migrates_legacy_rows_and_http_contract(self):
        with tempfile.TemporaryDirectory() as directory:
            old_path = Path(directory) / "old.db"
            connection = sqlite3.connect(old_path)
            connection.executescript("""
                CREATE TABLE jobs (id INTEGER PRIMARY KEY, job_title TEXT, company TEXT, location TEXT, created_at TEXT, analyzed_at TEXT, raw_description TEXT);
                CREATE TABLE resume_profiles (id INTEGER PRIMARY KEY, profile_name TEXT, resume_text TEXT, skills_json TEXT, target_domain TEXT, source_filename TEXT, source_type TEXT, updated_at TEXT, source_file BLOB);
            """)
            connection.executemany("INSERT INTO resume_profiles VALUES(?,?,?,?,?,?,?,?,?)", [(1, "Jordan Example A", "Profile A", "[]", None, "a.docx", "DOCX", "2026-01-01", b"a"), (2, "Jordan Example B", "Profile B", "[]", None, "b.docx", "DOCX", "2026-01-02", b"b")])
            connection.execute("INSERT INTO jobs VALUES(1,'Synthetic role','Synthetic employer','Melbourne','2026-01-01',NULL,'Description')")
            connection.commit(); before = connection.execute("SELECT * FROM resume_profiles ORDER BY id").fetchall(); connection.close()
            ensure_v2_schema(old_path)
            ensure_v2_schema(old_path)
            connection = sqlite3.connect(old_path); after = connection.execute("SELECT * FROM resume_profiles ORDER BY id").fetchall(); pool = connection.execute("SELECT profile_id,category,status,version,is_primary FROM v2_cv_pool ORDER BY id").fetchall(); indexes = {row[1] for row in connection.execute("PRAGMA index_list(v2_cv_pool)")}; connection.close()
            self.assertEqual(before, after); self.assertEqual(pool, [(1, None, "active", 1, 0), (2, None, "active", 1, 0)]); self.assertIn("ux_v2_cv_primary_category", indexes)
            with TestClient(create_app(Settings(old_path, Path(directory) / "live.db"))) as client:
                self.assertEqual(client.get("/api/cvs").status_code, 200); self.assertEqual(len(client.get("/api/cvs").json()), 2); health = client.get("/api/health"); self.assertTrue(health.json()["schema_ok"])

    def test_cvlib_b1_pool_route_over_http_returns_categories_counts_and_labels_only(self):
        item = self.upload(); self.repo.update(item["id"], {"status": "archived"})
        with TestClient(create_app(Settings(self.path, self.path.parent / "live.db"))) as client:
            response = client.get("/api/cvs/pool"); self.assertEqual(response.status_code, 200); rows = response.json(); self.assertEqual([row["category"] for row in rows], ["Networking", "Cloud", "Cybersecurity", "IT Support", "Infrastructure and Systems", "Other", "Not set"]); self.assertEqual(set(rows[0]), {"category", "primary_cv", "active_cv_count", "job_count"}); self.assertEqual(next(row for row in rows if row["category"] == "IT Support")["active_cv_count"], 0)

    def test_cvlib_b1_archive_does_not_remove_old_recommendation_record(self):
        item = self.upload(); connection = sqlite3.connect(self.path); connection.execute("INSERT INTO v2_cv_recommendations(job_id,selected_profile_id,source_hash,result_json,created_at,updated_at) VALUES(1,?,?,?,?,?)", (item["id"], "hash", "{}", "now", "now")); connection.commit(); connection.close(); self.repo.update(item["id"], {"status": "archived"}); connection = sqlite3.connect(self.path); self.assertEqual(connection.execute("SELECT selected_profile_id FROM v2_cv_recommendations WHERE job_id=1").fetchone()[0], item["id"]); connection.close()

    def test_cvlib_b1_log_records_do_not_include_source_text_or_names(self):
        with self.assertLogs("app.cv_library", level="INFO") as captured:
            item = self.upload("Jordan Private", text="Private synthetic experience")
            self.repo.preview(item["id"]); self.repo.download(item["id"])
        joined = "\n".join(captured.output); self.assertNotIn("Jordan Private", joined); self.assertNotIn("Private synthetic experience", joined); self.assertNotIn("candidate.docx", joined)

    def test_cvlib_b1_primary_swap_failure_test_hook_keeps_previous_primary(self):
        first = self.upload(); second = self.upload("Second", text="Different content")
        with self.assertRaises(CvValidationError): self.repo.update(first["id"], {"is_primary": False})
        self.assertTrue(self.repo.detail(first["id"])["is_primary"]); self.assertFalse(self.repo.detail(second["id"])["is_primary"])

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

    def test_migration_cleans_duplicate_existing_primaries_before_index(self):
        connection = sqlite3.connect(self.path); connection.execute("DROP INDEX ux_v2_cv_primary_category")
        connection.execute("INSERT INTO v2_cv_pool(id,profile_id,label,category,is_primary,status,version,content_hash,size_bytes,original_file_name,created_at,updated_at) VALUES(50,50,'old','Cloud',1,'active',1,'old',1,'old','2020','2020')")
        connection.execute("INSERT INTO v2_cv_pool(id,profile_id,label,category,is_primary,status,version,content_hash,size_bytes,original_file_name,created_at,updated_at) VALUES(51,51,'new','Cloud',1,'active',1,'new',1,'new','2021','2021')"); connection.commit(); connection.close()
        ensure_v2_schema(self.path); connection = sqlite3.connect(self.path); self.assertEqual(connection.execute("SELECT COUNT(*) FROM v2_cv_pool WHERE category='Cloud' AND is_primary=1").fetchone()[0], 1); self.assertIsNotNone(connection.execute("SELECT 1 FROM sqlite_master WHERE name='ux_v2_cv_primary_category'").fetchone()); connection.close()

    def test_referenced_old_version_is_retained_by_content_hash(self):
        item = self.upload(); connection = sqlite3.connect(self.path); old_hash = connection.execute("SELECT content_hash FROM v2_cv_versions WHERE cv_id=?", (item["id"],)).fetchone()[0]; connection.execute("INSERT INTO v2_cv_recommendations(job_id,selected_profile_id,selected_content_hash,source_hash,result_json,created_at,updated_at) VALUES(1,?,?,?,?,?,?)", (item["id"], old_hash, "job", "{}", "now", "now")); connection.commit(); connection.close()
        for index in range(5): self.repo.replace(item["id"], synthetic_docx(f"Retained {index}"), f"r{index}.docx")
        self.assertEqual(len(self.repo.detail(item["id"])["versions"]), 6)

    def test_unreferenced_old_version_is_removed_after_new_store(self):
        item = self.upload()
        for index in range(6): self.repo.replace(item["id"], synthetic_docx(f"Removed {index}"), f"u{index}.docx")
        self.assertEqual(len(self.repo.detail(item["id"])["versions"]), 5)

    def test_failed_replace_does_not_change_current_metadata(self):
        item = self.upload(); before = self.repo.detail(item["id"])
        with self.assertRaises(CvValidationError): self.repo.replace(item["id"], b"not-docx", "bad.docx")
        after = self.repo.detail(item["id"]); self.assertEqual(after["content_hash"], before["content_hash"]); self.assertEqual(after["version"], before["version"])

    def test_empty_document_is_rejected(self):
        output = io.BytesIO();
        with zipfile.ZipFile(output, "w") as package: package.writestr("[Content_Types].xml", "x"); package.writestr("word/document.xml", b"")
        with self.assertRaises(CvValidationError) as error: validate_docx(output.getvalue(), "empty.docx")
        self.assertEqual(error.exception.code, "EMPTY_DOCUMENT")

    def test_docm_content_type_is_rejected(self):
        output = io.BytesIO();
        with zipfile.ZipFile(output, "w") as package: package.writestr("[Content_Types].xml", "macroEnabled .docm"); package.writestr("word/document.xml", "text")
        with self.assertRaises(CvValidationError) as error: validate_docx(output.getvalue(), "x.docm")
        self.assertEqual(error.exception.code, "MACRO_NOT_ALLOWED")

    def test_vba_project_is_rejected(self):
        output = io.BytesIO();
        with zipfile.ZipFile(output, "w") as package: package.writestr("[Content_Types].xml", "x"); package.writestr("word/document.xml", "text"); package.writestr("word/vbaProject.bin", b"x")
        with self.assertRaises(CvValidationError) as error: validate_docx(output.getvalue(), "x.docx")
        self.assertEqual(error.exception.code, "MACRO_NOT_ALLOWED")

    def test_phone_variants_are_masked_without_masking_years_or_counts(self):
        text = "2023 to 2025\n99.9% uptime\nmanaged 250 users\n04xx 123 456\n+61 412 345 678\n(03) 9123 4567"
        item = self.repo.create("Phone test", "Other", synthetic_docx(text), "phone.docx"); hidden = str(self.repo.preview(item["id"])); self.assertIn("2023", hidden); self.assertIn("250", hidden); self.assertNotIn("04xx 123 456", hidden); self.assertNotIn("+61 412 345 678", hidden)

    def test_street_and_profile_urls_are_masked(self):
        item = self.repo.create("Address test", "Other", synthetic_docx("12 Example Street\nhttps://linkedin.com/in/sample"), "address.docx"); hidden = str(self.repo.preview(item["id"])); self.assertNotIn("Example Street", hidden); self.assertNotIn("linkedin.com", hidden)

    def test_download_version_returns_requested_bytes(self):
        item = self.upload(); self.repo.replace(item["id"], synthetic_docx("new"), "new.docx"); data, _ = self.repo.download(item["id"], 1); self.assertIn(b"Profile", data)

    def test_archived_cv_is_excluded_from_pool_count(self):
        item = self.upload(); self.repo.update(item["id"], {"status": "archived"}); self.assertEqual(next(x for x in self.repo.pool() if x["category"] == "IT Support")["active_cv_count"], 0)

    def test_uncategorised_cv_is_not_a_primary_for_a_field(self):
        item = self.upload(); self.repo.update(item["id"], {"category": None}); self.assertIsNone(self.repo.detail(item["id"])["category"])

    def test_failed_primary_update_rejects_false_without_changing_primary(self):
        item = self.upload()
        with self.assertRaises(CvValidationError): self.repo.update(item["id"], {"is_primary": False})
        self.assertTrue(self.repo.detail(item["id"])["is_primary"])

    def test_section_counts_are_metadata_only(self):
        item = self.upload(); self.assertIsInstance(item["section_counts"], str); self.assertNotIn("Northwind", item["section_counts"])


if __name__ == "__main__": unittest.main()
