import sqlite3
import tempfile
import unittest
import os
import importlib.util
from unittest.mock import patch
from pathlib import Path

from app.job_details import FIELD_CACHE, detect_arrangement, detect_field, detect_state
from app.migrations import ensure_v2_schema
from fastapi.testclient import TestClient
from app.config import Settings
from app.main import create_app


class JobDetailDetectionTests(unittest.TestCase):
    def _make_old_jobs_db(self, directory: str) -> Path:
        path = Path(directory) / "old.db"
        connection = sqlite3.connect(path)
        connection.execute("CREATE TABLE jobs (id INTEGER PRIMARY KEY, job_title TEXT, company TEXT, location TEXT, work_mode TEXT, raw_description TEXT, source_url TEXT, created_at TEXT)")
        connection.execute("INSERT INTO jobs VALUES (1, 'Synthetic role', 'Synthetic employer', 'Melbourne', NULL, 'Technical support', NULL, '2026-01-01')")
        connection.execute("CREATE TABLE v2_job_analysis (job_id INTEGER PRIMARY KEY, source_hash TEXT NOT NULL DEFAULT '', analysis_json TEXT NOT NULL DEFAULT '{}', detail_overrides_json TEXT NOT NULL DEFAULT '{}', analysis_overrides_json TEXT NOT NULL DEFAULT '{}', created_at TEXT NOT NULL DEFAULT '', updated_at TEXT NOT NULL DEFAULT '')")
        connection.commit(); connection.close()
        return path

    def test_new_schema_melbourne_detect_and_apply_saves_vic_as_auto(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "new.db"
            connection = sqlite3.connect(path)
            connection.execute("CREATE TABLE jobs (id INTEGER PRIMARY KEY, job_title TEXT, company TEXT, location TEXT, state_territory TEXT, work_mode TEXT, raw_description TEXT, source_url TEXT, created_at TEXT)")
            connection.execute("INSERT INTO jobs VALUES (1, 'Synthetic role', 'Synthetic employer', 'Melbourne', NULL, NULL, 'Technical support', NULL, '2026-01-01')")
            connection.commit(); connection.close()
            with TestClient(create_app(Settings(path, Path(directory) / "live.db"))) as client:
                proposal = client.post("/api/jobs/1/detect-details").json()["state_territory"]
                self.assertEqual((proposal["proposed"], proposal["evidence"], proposal["state_storage"]), ("VIC", "Melbourne", "available"))
                self.assertEqual(client.post("/api/jobs/1/apply-detected-details", json={"fields": ["state_territory"]}).status_code, 200)
                detail = client.get("/api/jobs/1").json()
                self.assertEqual((detail["state_territory"], detail["state_source"]), ("VIC", "auto"))

    def test_old_schema_detects_melbourne_and_marks_state_storage_unavailable(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self._make_old_jobs_db(directory)
            from app.job_intake import JobIntakeRepository
            proposal = JobIntakeRepository(path).detect_details(1)["state_territory"]
            self.assertEqual((proposal["proposed"], proposal["evidence"], proposal["state_storage"]), ("VIC", "Melbourne", "unavailable"))

    def test_old_schema_routes_are_not_500_after_startup_migration(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self._make_old_jobs_db(directory)
            with TestClient(create_app(Settings(path, Path(directory) / "live.db"))) as client:
                statuses = [client.get("/api/jobs/1").status_code, client.get("/api/jobs").status_code, client.patch("/api/jobs/1", json={"state_territory": "VIC"}).status_code, client.post("/api/jobs/1/detect-details").status_code, client.get("/api/dashboard/summary").status_code]
                self.assertTrue(all(status in {200, 404} for status in statuses), statuses)

    def test_health_schema_ok_and_missing_columns_contract(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self._make_old_jobs_db(directory)
            with TestClient(create_app(Settings(path, Path(directory) / "live.db"))) as client:
                self.assertTrue(client.get("/api/health").json()["schema_ok"])
            from unittest.mock import patch
            with TestClient(create_app(Settings(path, Path(directory) / "live2.db"))) as client:
                with patch("app.main.schema_status", return_value={"schema_ok": False, "missing_columns": ["jobs.state_territory"]}):
                    health = client.get("/api/health").json()
                self.assertEqual((health["schema_ok"], health["missing_columns"]), (False, ["jobs.state_territory"]))
    def test_state_detection_handles_city_name_postcode_and_conflict(self):
        self.assertEqual(detect_state("Gold Coast, Queensland").value, "QLD")
        self.assertEqual(detect_state("3000").value, "VIC")
        self.assertIsNone(detect_state("Richmond").value)
        self.assertEqual(detect_state("Caulfield East, Victoria", "Based in NSW").value, "VIC")

    def test_state_abbreviations_require_uppercase_and_location_wins(self):
        self.assertIsNone(detect_state("You'll act as the main point of contact").value)
        self.assertIsNone(detect_state("we sat down").value)
        self.assertEqual(detect_state("Gold Coast", "The role mentions act and wa in ordinary prose").value, "QLD")
        self.assertEqual(detect_state("Melbourne VIC 3000").value, "VIC")
        self.assertEqual(detect_state("", "Based in Perth, Western Australia").value, "WA")
        self.assertEqual(detect_state("ACT").value, "ACT")

    def test_state_detection_uses_strict_description_fallback_and_conflict_reason(self):
        self.assertEqual(detect_state("Melbourne, VIC", "Travel across NSW and QLD").value, "VIC")
        self.assertEqual(detect_state("Gold Coast").value, "QLD")
        self.assertIsNone(detect_state("Sydney, NSW and Melbourne, VIC").value)
        self.assertEqual(detect_state("", "Location: Perth, WA").value, "WA")
        self.assertIsNone(detect_state("", "Location: Perth, WA; Location: Melbourne, VIC").value)

    def test_common_city_state_hints_and_ambiguous_richmond(self):
        expected = {"Melbourne": "VIC", "Sydney": "NSW", "Brisbane": "QLD", "Perth": "WA", "Adelaide": "SA", "Hobart": "TAS", "Darwin": "NT", "Canberra": "ACT", "Gold Coast": "QLD", "Newcastle": "NSW", "Geelong": "VIC", "Wollongong": "NSW", "Sunshine Coast": "QLD", "Cairns": "QLD", "Townsville": "QLD"}
        failures = {city: detect_state(city).value for city, state in expected.items() if detect_state(city).value != state}
        self.assertEqual(failures, {})
        self.assertIsNone(detect_state("Richmond").value)

    def test_arrangement_detection_is_conservative(self):
        self.assertEqual(detect_arrangement("remote and on-site words without hybrid").value, "Unknown")
        self.assertEqual(detect_arrangement("3 days in the office").value, "Hybrid")
        self.assertEqual(detect_arrangement("fully remote").value, "Remote")
        self.assertEqual(detect_arrangement("on-site only").value, "On-site")
        self.assertEqual(detect_arrangement("This is not a remote role and is office based").value, "On-site")
        self.assertEqual(detect_arrangement("Flexible workplace").value, "Unknown")

    def test_field_detection_is_role_independent(self):
        self.assertEqual(detect_field("Network Engineer", "routing and switching").value, "Networking")
        self.assertEqual(detect_field("Cloud Administrator", "Azure platform operations").value, "Cloud")
        self.assertIsNone(detect_field("Security Analyst", "incident response").value)
        self.assertIsNone(detect_field("Office Manager", "calendar coordination").value)

    def test_field_fallback_counts_description_and_ties_are_unknown(self):
        self.assertIsNone(detect_field("Cloud Infrastructure Engineer", "cloud infrastructure").value)
        self.assertIsNone(detect_field("Cloud Infrastructure Engineer", "cloud infrastructure").value)

    def test_field_title_synonyms_and_strong_description_evidence(self):
        self.assertEqual(detect_field("ICT Support Officer", "security security incident response").value, "IT Support")
        self.assertEqual(detect_field("IT Support Engineer", "security security incident response").value, "IT Support")
        self.assertEqual(detect_field("Neutral role", "cybersecurity incident response threat detection information security network").value, "Cybersecurity")
        self.assertIsNone(detect_field("Neutral role", "cybersecurity").value)

    def test_mocked_model_cases_and_no_model(self):
        old = os.environ.get("AIJA_V2_CHECKLIST_MODEL")
        old_key = os.environ.get("OPENAI_API_KEY")
        os.environ["AIJA_V2_CHECKLIST_MODEL"] = "synthetic"
        os.environ["OPENAI_API_KEY"] = "test-key"
        try:
            self.assertEqual(detect_field("Unrelated", "plain", lambda title, description: {"field": "Cloud", "confidence": "high"}).method, "model")
            self.assertEqual(detect_field("Cloud Administrator", "cloud", lambda title, description: {"field": "Other value", "confidence": "high"}).method, "rules")
            self.assertEqual(detect_field("Cloud Administrator", "cloud", lambda title, description: {"field": "Cloud", "confidence": "low"}).method, "rules")
            self.assertEqual(detect_field("Cloud Administrator", "cloud", lambda title, description: (_ for _ in ()).throw(RuntimeError("provider"))).method, "rules")
        finally:
            if old is None: os.environ.pop("AIJA_V2_CHECKLIST_MODEL", None)
            else: os.environ["AIJA_V2_CHECKLIST_MODEL"] = old
            if old_key is None: os.environ.pop("OPENAI_API_KEY", None)
            else: os.environ["OPENAI_API_KEY"] = old_key
        self.assertEqual(detect_field("Cloud Administrator", "cloud", lambda title, description: {"field": "Cloud", "confidence": "high"}).method, "rules")

    def test_model_payload_is_limited_and_redacted(self):
        old = os.environ.get("AIJA_V2_CHECKLIST_MODEL")
        os.environ["AIJA_V2_CHECKLIST_MODEL"] = "synthetic"
        captured = []
        try:
            detect_field("Synthetic title", "email me at person@example.com or call 0400 123 456\n" + "x" * 3000, lambda title, description: (captured.append((title, description)) or {"field": "Cloud", "confidence": "high"}))
        finally:
            if old is None: os.environ.pop("AIJA_V2_CHECKLIST_MODEL", None)
            else: os.environ["AIJA_V2_CHECKLIST_MODEL"] = old
        self.assertEqual(captured[0][0], "Synthetic title")
        self.assertLessEqual(len(captured[0][1]), 2000)
        self.assertNotIn("person@example.com", captured[0][1])
        self.assertNotIn("0400 123 456", captured[0][1])

    def test_cache_hit_and_rules_confidence_skip_model(self):
        old = os.environ.get("AIJA_V2_CHECKLIST_MODEL")
        os.environ["AIJA_V2_CHECKLIST_MODEL"] = "synthetic"
        FIELD_CACHE.clear(); calls = []
        try:
            requester = lambda title, description: (calls.append(1) or {"field": "Cloud", "confidence": "high"})
            detect_field("Unrelated", "cloud", requester)
            detect_field("Unrelated", "cloud", requester)
            detect_field("Cloud Administrator", "cloud", lambda *_: (_ for _ in ()).throw(AssertionError("must not call")))
        finally:
            if old is None: os.environ.pop("AIJA_V2_CHECKLIST_MODEL", None)
            else: os.environ["AIJA_V2_CHECKLIST_MODEL"] = old
        self.assertEqual(len(calls), 1)

    def test_empty_description_never_calls_model(self):
        old = os.environ.get("AIJA_V2_CHECKLIST_MODEL")
        os.environ["AIJA_V2_CHECKLIST_MODEL"] = "synthetic"
        try:
            result = detect_field("Unrelated", "", lambda *_: (_ for _ in ()).throw(AssertionError("must not call")))
        finally:
            if old is None: os.environ.pop("AIJA_V2_CHECKLIST_MODEL", None)
            else: os.environ["AIJA_V2_CHECKLIST_MODEL"] = old
        self.assertEqual(result.method, "rules")

    def test_field_evaluation_script_counts_results(self):
        script = Path(__file__).parents[2] / "scripts" / "eval_field_detection.py"
        spec = importlib.util.spec_from_file_location("field_eval", script)
        module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as directory:
            corpus = Path(directory); (corpus / "one.txt").write_text("cloud azure", encoding="utf-8")
            counts, rows = module.evaluate(corpus, {"one.txt": "NONE"})
            self.assertEqual(counts, {"correct": 1, "wrong": 0, "blank": 0})
            self.assertEqual(rows[0]["file_name"], "one.txt")

    def test_detection_module_contains_no_fixture_specific_strings(self):
        source = Path(__file__).parents[1] / "app" / "job_details.py"
        text = source.read_text(encoding="utf-8").casefold()
        corpus_root = Path(__file__).parents[1] / "tests"
        for path in list((corpus_root / "fixtures").glob("*.txt")) + list((corpus_root / "corpus").glob("*.txt")):
            for phrase in ("ASSA ABLOY", "Data3", "IT Infrastructure Specialist"):
                self.assertNotIn(phrase.casefold(), text)

    def test_migration_is_additive_for_old_schema(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "old.db"
            connection = sqlite3.connect(path)
            connection.execute("CREATE TABLE jobs (id INTEGER PRIMARY KEY, job_title TEXT, company TEXT, location TEXT, state_territory TEXT, work_mode TEXT, raw_description TEXT)")
            connection.execute("INSERT INTO jobs VALUES (1, 'Role', 'Employer', 'Gold Coast', NULL, 'Legacy wording', 'Description')")
            connection.commit()
            connection.close()
            ensure_v2_schema(path)
            connection = sqlite3.connect(path)
            row = connection.execute("SELECT job_title, work_mode, field, state_territory, arrangement_source, field_source, state_source FROM jobs WHERE id=1").fetchone()
            columns = {item[1] for item in connection.execute("PRAGMA table_info(jobs)")}
            connection.close()
            self.assertEqual(row, ("Role", "Legacy wording", None, None, None, None, None))
            self.assertIn("state_territory", columns)

    def test_migration_12_backfills_legacy_state_once_without_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "legacy.db"
            connection = sqlite3.connect(path)
            connection.execute("CREATE TABLE jobs (id INTEGER PRIMARY KEY, job_title TEXT, company TEXT, location TEXT, state TEXT, state_territory TEXT, raw_description TEXT)")
            connection.executemany("INSERT INTO jobs VALUES (?, ?, ?, ?, ?, ?, ?)", [(1, "Role", "Employer", "Melbourne", "Victoria", None, "x"), (2, "Role", "Employer", "Sydney", "NSW", "QLD", "x"), (3, "Role", "Employer", "Unknown", "Atlantis", None, "x")])
            connection.commit(); connection.close()
            ensure_v2_schema(path)
            connection = sqlite3.connect(path)
            self.assertEqual(connection.execute("SELECT state_territory FROM jobs ORDER BY id").fetchall(), [("VIC",), ("QLD",), (None,)])
            before = connection.execute("SELECT id, job_title, company, location, state, state_territory, raw_description FROM jobs ORDER BY id").fetchall()
            ensure_v2_schema(path)
            after = connection.execute("SELECT id, job_title, company, location, state, state_territory, raw_description FROM jobs ORDER BY id").fetchall()
            connection.close()
            self.assertEqual(before, after)

    def test_jobs_list_reads_canonical_state_not_analysis_override(self):
        with tempfile.TemporaryDirectory() as directory:
            path = self._make_old_jobs_db(directory)
            ensure_v2_schema(path)
            connection = sqlite3.connect(path)
            connection.execute("UPDATE jobs SET state_territory='VIC' WHERE id=1")
            connection.execute("UPDATE v2_job_analysis SET detail_overrides_json=? WHERE job_id=1", ('{"state_territory":"NSW"}',))
            connection.commit(); connection.close()
            from app.job_intake import JobIntakeRepository
            self.assertEqual(JobIntakeRepository(path).list_jobs()[0].state_territory, "VIC")

    def test_health_reports_schema_after_old_database_startup_migration(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "old.db"
            connection = sqlite3.connect(path)
            connection.execute("CREATE TABLE jobs (id INTEGER PRIMARY KEY, job_title TEXT, company TEXT, location TEXT, work_mode TEXT, raw_description TEXT)")
            connection.execute("INSERT INTO jobs VALUES (1, 'Role', 'Employer', 'Melbourne', NULL, 'Description')")
            connection.commit(); connection.close()
            with TestClient(create_app(Settings(path, Path(directory) / "live.db"))) as client:
                health = client.get("/api/health").json()
                self.assertTrue(health["schema_ok"])
                self.assertEqual(health["missing_columns"], [])

    def test_patch_allowed_values_are_saved_with_user_source_and_invalid_values_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "v2.db"
            connection = sqlite3.connect(path)
            connection.execute("CREATE TABLE jobs (id INTEGER PRIMARY KEY, job_title TEXT, company TEXT, location TEXT, state_territory TEXT, work_mode TEXT, raw_description TEXT, source_url TEXT, created_at TEXT)")
            connection.execute("INSERT INTO jobs VALUES (1, 'Synthetic role', 'Synthetic employer', 'Melbourne, VIC', NULL, NULL, 'Cloud operations', NULL, '2026-01-01')")
            connection.commit(); connection.close()
            with TestClient(create_app(Settings(path, Path(directory) / "live.db"))) as client:
                for field, value in (("field", "Infrastructure and Systems"), ("work_mode", "Hybrid"), ("state_territory", "VIC")):
                    response = client.patch("/api/jobs/1", json={field: value})
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.json()[field], value)
                    source_key = {"field": "field_source", "work_mode": "arrangement_source", "state_territory": "state_source"}[field]
                    self.assertEqual(response.json()[source_key], "user")
                invalid = client.patch("/api/jobs/1", json={"field": "Made up"})
                self.assertEqual(invalid.status_code, 422)
                self.assertIn("field", invalid.text)
                cleared = client.patch("/api/jobs/1", json={"field": None})
                self.assertEqual(cleared.status_code, 200)

    def test_unchanged_job_value_keeps_auto_source_and_changed_value_becomes_user(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "v2.db"
            connection = sqlite3.connect(path)
            connection.execute("CREATE TABLE jobs (id INTEGER PRIMARY KEY, job_title TEXT, company TEXT, location TEXT, state_territory TEXT, work_mode TEXT, raw_description TEXT, source_url TEXT, created_at TEXT)")
            connection.execute("INSERT INTO jobs VALUES (1, 'Synthetic role', 'Synthetic employer', 'Melbourne', 'VIC', 'Hybrid', 'Cloud operations', NULL, '2026-01-01')")
            connection.commit(); connection.close()
            ensure_v2_schema(path)
            connection = sqlite3.connect(path); connection.execute("UPDATE jobs SET field='Cloud', field_source='auto', work_mode='Hybrid', arrangement_source='auto' WHERE id=1"); connection.commit(); connection.close()
            with TestClient(create_app(Settings(path, Path(directory) / "live.db"))) as client:
                self.assertEqual(client.patch("/api/jobs/1", json={"field": "Cloud"}).json()["field_source"], "auto")
                self.assertEqual(client.patch("/api/jobs/1", json={"field": "IT Support"}).json()["field_source"], "user")

    def test_detection_and_application_routes_respect_preview_and_overwrite_rules(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "v2.db"
            connection = sqlite3.connect(path)
            connection.execute("CREATE TABLE jobs (id INTEGER PRIMARY KEY, job_title TEXT, company TEXT, location TEXT, state_territory TEXT, work_mode TEXT, raw_description TEXT, source_url TEXT, created_at TEXT)")
            connection.execute("INSERT INTO jobs VALUES (1, 'Cloud role', 'Synthetic employer', 'Melbourne, VIC', NULL, 'Hybrid', 'Hybrid cloud operations and Azure', NULL, '2026-01-01')")
            connection.commit(); connection.close()
            with TestClient(create_app(Settings(path, Path(directory) / "live.db"))) as client:
                preview = client.post("/api/jobs/1/detect-details")
                self.assertEqual(preview.status_code, 200)
                self.assertIn("current", preview.json()["field"])
                self.assertFalse(preview.json()["work_mode"]["will_change"])
                self.assertEqual(client.post("/api/jobs/1/apply-detected-details", json={"fields": ["field"]}).status_code, 200)
                self.assertEqual(client.get("/api/jobs/1").json()["field"], "Cloud")
                client.patch("/api/jobs/1", json={"field": "IT Support"})
                client.post("/api/jobs/1/apply-detected-details", json={"fields": ["field"]})
                self.assertEqual(client.get("/api/jobs/1").json()["field"], "IT Support")
                client.post("/api/jobs/1/apply-detected-details", json={"fields": ["field"], "overwrite_user_values": True})
                self.assertEqual(client.get("/api/jobs/1").json()["field"], "Cloud")
                self.assertEqual(client.post("/api/jobs/999/detect-details").status_code, 404)
                self.assertEqual(client.post("/api/jobs/999/apply-detected-details", json={}).status_code, 404)

    def test_apply_detected_details_survives_detail_list_and_summary_refreshes(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "v2.db"
            connection = sqlite3.connect(path)
            connection.execute("CREATE TABLE jobs (id INTEGER PRIMARY KEY, job_title TEXT, company TEXT, location TEXT, state_territory TEXT, work_mode TEXT, raw_description TEXT, source_url TEXT, created_at TEXT)")
            connection.execute("INSERT INTO jobs VALUES (1, 'Support role', 'Synthetic employer', 'Gold Coast', 'QLD', NULL, 'Cybersecurity operations', NULL, '2026-01-01')")
            connection.commit(); connection.close()
            with TestClient(create_app(Settings(path, Path(directory) / "live.db"))) as client:
                proposal = {
                    "state_territory": {"current": "QLD", "current_source": None, "proposed": "ACT", "reason": "test", "method": "rules", "confidence": "high", "will_change": True, "would_overwrite_user_value": False},
                    "work_mode": {"current": None, "current_source": None, "proposed": "Unknown", "reason": "test", "method": "rules", "confidence": "high", "will_change": True, "would_overwrite_user_value": False},
                    "field": {"current": None, "current_source": None, "proposed": "Cybersecurity", "reason": "test", "method": "rules", "confidence": "high", "will_change": True, "would_overwrite_user_value": False},
                }
                with patch.object(client.app.state.job_intakes, "detect_details", return_value=proposal):
                    applied = client.post("/api/jobs/1/apply-detected-details", json={"fields": ["state_territory", "work_mode", "field"], "overwrite_user_values": True})
                self.assertEqual(applied.status_code, 200, applied.text)
                self.assertEqual(applied.json()["field"], "Cybersecurity")
                self.assertEqual(client.get("/api/jobs/1").status_code, 200)
                self.assertEqual(client.get("/api/jobs").status_code, 200)
                self.assertEqual(client.get("/api/dashboard/summary").status_code, 200)

    def test_apply_location_proposal_updates_cleaned_location(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "v2.db"
            connection = sqlite3.connect(path)
            connection.execute("CREATE TABLE jobs (id INTEGER PRIMARY KEY, job_title TEXT, company TEXT, location TEXT, state_territory TEXT, work_mode TEXT, raw_description TEXT, source_url TEXT, created_at TEXT)")
            connection.execute("INSERT INTO jobs VALUES (1, 'Support role', 'Synthetic employer', 'Melbourne, Victoria, Australia 99 applicants', 'VIC', NULL, 'Support operations', NULL, '2026-01-01')")
            connection.commit(); connection.close()
            with TestClient(create_app(Settings(path, Path(directory) / "live.db"))) as client:
                response = client.post("/api/jobs/1/apply-detected-details", json={"fields": ["location"]})
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(response.json()["location"], "Melbourne, Victoria, Australia")

    def test_apply_field_works_when_legacy_state_column_is_absent(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "v2.db"
            connection = sqlite3.connect(path)
            connection.execute("CREATE TABLE jobs (id INTEGER PRIMARY KEY, job_title TEXT, company TEXT, location TEXT, work_mode TEXT, raw_description TEXT, source_url TEXT, created_at TEXT)")
            connection.execute("INSERT INTO jobs VALUES (1, 'ICT Support Officer', 'Synthetic employer', 'Gold Coast', NULL, 'Technical support and service desk', NULL, '2026-01-01')")
            connection.commit(); connection.close()
            with TestClient(create_app(Settings(path, Path(directory) / "live.db"))) as client:
                response = client.post("/api/jobs/1/apply-detected-details", json={"fields": ["field"]})
                self.assertEqual(response.status_code, 200, response.text)
                self.assertEqual(response.json()["field"], "IT Support")

    def test_detect_details_response_has_the_complete_ui_contract(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "v2.db"
            connection = sqlite3.connect(path)
            connection.execute("CREATE TABLE jobs (id INTEGER PRIMARY KEY, job_title TEXT, company TEXT, location TEXT, state_territory TEXT, work_mode TEXT, raw_description TEXT, source_url TEXT, created_at TEXT)")
            connection.execute("INSERT INTO jobs VALUES (1, 'Cloud role', 'Synthetic employer', 'Melbourne, VIC', NULL, NULL, 'Cloud operations', NULL, '2026-01-01')")
            connection.commit(); connection.close()
            with TestClient(create_app(Settings(path, Path(directory) / "live.db"))) as client:
                response = client.post("/api/jobs/1/detect-details")
                self.assertEqual(response.status_code, 200)
                payload = response.json()
                for field in ("state_territory", "work_mode", "field", "location"):
                    expected = {"current", "current_source", "proposed", "reason", "method", "confidence", "will_change", "would_overwrite_user_value", "evidence", "state_storage", "status"}
                    self.assertEqual(set(payload[field]), expected)
                    self.assertIsInstance(payload[field]["will_change"], bool)
                    self.assertIsInstance(payload[field]["would_overwrite_user_value"], bool)

    def test_detect_location_noise_proposes_clean_value_and_capped_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "v2.db"
            connection = sqlite3.connect(path)
            connection.execute("CREATE TABLE jobs (id INTEGER PRIMARY KEY, job_title TEXT, company TEXT, location TEXT, state_territory TEXT, work_mode TEXT, raw_description TEXT, source_url TEXT, created_at TEXT)")
            connection.execute("INSERT INTO jobs VALUES (1, 'Role', 'Company', 'Melbourne, Victoria, Australia 99 applicants', 'VIC', NULL, 'Support', NULL, '2026-01-01')")
            connection.commit(); connection.close()
            with TestClient(create_app(Settings(path, Path(directory) / "live.db"))) as client:
                item = client.post("/api/jobs/1/detect-details").json()["location"]
                self.assertEqual(item["proposed"], "Melbourne, Victoria, Australia")
                self.assertEqual(item["evidence"], "99 applicants")
                self.assertLessEqual(len(item["evidence"]), 60)
                self.assertTrue(item["will_change"])
                self.assertEqual(item["reason"], "Removed posting noise")

    def test_detect_clean_location_has_no_suggestion_or_evidence(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "v2.db"
            connection = sqlite3.connect(path)
            connection.execute("CREATE TABLE jobs (id INTEGER PRIMARY KEY, job_title TEXT, company TEXT, location TEXT, state_territory TEXT, work_mode TEXT, raw_description TEXT, source_url TEXT, created_at TEXT)")
            connection.execute("INSERT INTO jobs VALUES (1, 'Role', 'Company', 'Melbourne VIC', 'VIC', NULL, 'Support', NULL, '2026-01-01')")
            connection.commit(); connection.close()
            with TestClient(create_app(Settings(path, Path(directory) / "live.db"))) as client:
                item = client.post("/api/jobs/1/detect-details").json()["location"]
                self.assertIsNone(item["proposed"]); self.assertIsNone(item["evidence"]); self.assertFalse(item["will_change"])

    def test_apply_location_only_preserves_other_job_details(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "v2.db"
            connection = sqlite3.connect(path)
            connection.execute("CREATE TABLE jobs (id INTEGER PRIMARY KEY, job_title TEXT, company TEXT, location TEXT, state_territory TEXT, work_mode TEXT, field TEXT, raw_description TEXT, source_url TEXT, created_at TEXT)")
            connection.execute("INSERT INTO jobs VALUES (1, 'Role', 'Company', 'Melbourne, Victoria 99 applicants', 'VIC', 'Hybrid', 'Cloud', 'Support', NULL, '2026-01-01')")
            connection.commit(); connection.close()
            with TestClient(create_app(Settings(path, Path(directory) / "live.db"))) as client:
                response = client.post("/api/jobs/1/apply-detected-details", json={"fields": ["location"]})
                self.assertEqual(response.status_code, 200)
                saved = response.json()
                self.assertEqual(saved["location"], "Melbourne, Victoria")
                self.assertEqual((saved["state_territory"], saved["work_mode"], saved["field"]), ("VIC", "Hybrid", "Cloud"))

    def test_clean_location_does_not_infer_a_different_city_as_noise(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "v2.db"
            connection = sqlite3.connect(path)
            connection.execute("CREATE TABLE jobs (id INTEGER PRIMARY KEY, job_title TEXT, company TEXT, location TEXT, state_territory TEXT, work_mode TEXT, raw_description TEXT, source_url TEXT, created_at TEXT)")
            connection.execute("INSERT INTO jobs VALUES (1, 'Role', 'Company', 'Sydney NSW', 'NSW', NULL, 'Melbourne role', NULL, '2026-01-01')")
            connection.commit(); connection.close()
            with TestClient(create_app(Settings(path, Path(directory) / "live.db"))) as client:
                item = client.post("/api/jobs/1/detect-details").json()["location"]
                self.assertIsNone(item["proposed"]); self.assertFalse(item["will_change"])

    def test_job_details_options_route_is_the_frontend_source_of_truth(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "v2.db"
            connection = sqlite3.connect(path)
            connection.execute("CREATE TABLE jobs (id INTEGER PRIMARY KEY, job_title TEXT, company TEXT, location TEXT, state_territory TEXT, work_mode TEXT, raw_description TEXT, source_url TEXT, created_at TEXT)")
            connection.commit(); connection.close()
            with TestClient(create_app(Settings(path, Path(directory) / "live.db"))) as client:
                response = client.get("/api/job-details/options")
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json(), {"work_arrangements": ["On-site", "Hybrid", "Remote", "Unknown"], "fields": ["Networking", "Cloud", "Cybersecurity", "IT Support", "Infrastructure and Systems", "Other"], "states": ["ACT", "NSW", "NT", "QLD", "SA", "TAS", "VIC", "WA", "Unknown"]})

    def test_all_allowed_manual_values_save_with_user_source(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "v2.db"
            connection = sqlite3.connect(path)
            connection.execute("CREATE TABLE jobs (id INTEGER PRIMARY KEY, job_title TEXT, company TEXT, location TEXT, state_territory TEXT, work_mode TEXT, raw_description TEXT, source_url TEXT, created_at TEXT)")
            connection.execute("INSERT INTO jobs VALUES (1, 'Synthetic role', 'Synthetic employer', 'Melbourne, VIC', NULL, NULL, 'Description', NULL, '2026-01-01')")
            connection.commit(); connection.close()
            with TestClient(create_app(Settings(path, Path(directory) / "live.db"))) as client:
                options = client.get("/api/job-details/options").json()
                self.assertEqual(client.get("/api/job-details/options").status_code, 200)
                for value in options["fields"]:
                    self.assertEqual(client.patch("/api/jobs/1", json={"field": value}).status_code, 200)
                    self.assertEqual(client.get("/api/jobs/1").json()["field_source"], "user")
                for value in options["work_arrangements"]:
                    self.assertEqual(client.patch("/api/jobs/1", json={"work_mode": value}).status_code, 200)
                    self.assertEqual(client.get("/api/jobs/1").json()["arrangement_source"], "user")
                for value in options["states"]:
                    self.assertEqual(client.patch("/api/jobs/1", json={"state_territory": value}).status_code, 200)
                    self.assertEqual(client.get("/api/jobs/1").json()["state_source"], "user")

    def test_none_detection_proposal_does_not_clear_existing_value(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "v2.db"
            connection = sqlite3.connect(path)
            connection.execute("CREATE TABLE jobs (id INTEGER PRIMARY KEY, job_title TEXT, company TEXT, location TEXT, state_territory TEXT, work_mode TEXT, raw_description TEXT, source_url TEXT, created_at TEXT)")
            connection.execute("INSERT INTO jobs VALUES (1, 'General role', 'Synthetic employer', 'Richmond', 'VIC', 'Remote', 'General duties', NULL, '2026-01-01')")
            connection.commit(); connection.close()
            with TestClient(create_app(Settings(path, Path(directory) / "live.db"))) as client:
                client.patch("/api/jobs/1", json={"field": "Cloud"})
                client.post("/api/jobs/1/apply-detected-details", json={"fields": ["field", "state_territory", "work_mode"], "overwrite_user_values": True})
                detail = client.get("/api/jobs/1").json()
                self.assertEqual(detail["field"], "Cloud")
                self.assertEqual(detail["state_territory"], "VIC")
                self.assertEqual(detail["work_mode"], "Remote")

    def test_provider_timeout_retries_once_and_rules_result_is_returned(self):
        from app import ai_usage
        from app.ai_settings import StudioSettings
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        token = ai_usage.current.set(StudioSettings(Path(tmp.name) / "studio.dpapi"))
        self.addCleanup(ai_usage.current.reset, token)
        FIELD_CACHE.clear()
        old = os.environ.get("AIJA_V2_CHECKLIST_MODEL")
        old_key = os.environ.get("OPENAI_API_KEY")
        os.environ["AIJA_V2_CHECKLIST_MODEL"] = "gpt-6-luna"
        os.environ["OPENAI_API_KEY"] = "test-key"
        try:
            with patch("app.job_details.httpx.post", side_effect=TimeoutError("timeout")) as request:
                result = detect_field("Unrelated", "cloud", model_requester=None)
            self.assertEqual(request.call_count, 2)
            self.assertEqual(result.reason, "model unavailable")
        finally:
            if old is None: os.environ.pop("AIJA_V2_CHECKLIST_MODEL", None)
            else: os.environ["AIJA_V2_CHECKLIST_MODEL"] = old
            if old_key is None: os.environ.pop("OPENAI_API_KEY", None)
            else: os.environ["OPENAI_API_KEY"] = old_key


if __name__ == "__main__":
    unittest.main()
