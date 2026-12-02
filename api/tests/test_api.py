from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import ConfigurationError, Settings
from app.main import create_app


def build_database(path: Path, *, recommendation=True, profile=True) -> None:
    connection = sqlite3.connect(path)
    connection.executescript(
        """
        CREATE TABLE jobs (
            id INTEGER PRIMARY KEY, job_title TEXT, company TEXT, location TEXT,
            created_at TEXT, analyzed_at TEXT
        );
        CREATE TABLE applications (
            id INTEGER PRIMARY KEY, job_id INTEGER, current_status TEXT, location TEXT
        );
        CREATE TABLE job_resume_recommendations (
            job_id INTEGER PRIMARY KEY, profile_id INTEGER, context_hash TEXT,
            result_json TEXT, created_at TEXT
        );
        CREATE TABLE resume_profiles (
            id INTEGER PRIMARY KEY, profile_name TEXT, resume_text TEXT, skills_json TEXT,
            target_domain TEXT, source_filename TEXT, source_type TEXT, updated_at TEXT,
            source_file BLOB
        );
        CREATE TABLE job_skills (
            job_id INTEGER, raw_skill TEXT, specific_skill TEXT
        );
        CREATE TABLE job_cv_checklists (
            job_id INTEGER PRIMARY KEY, version INTEGER, updated_at TEXT
        );
        """
    )
    connection.execute(
        "INSERT INTO jobs VALUES (1, 'Support Engineer', 'Example Health', 'Melbourne, VIC', "
        "'2026-01-01 09:00:00', '2026-01-01 09:00:00')"
    )
    connection.execute("INSERT INTO applications VALUES (1, 1, 'Applied', 'Melbourne, VIC')")
    connection.execute(
        "INSERT INTO job_skills VALUES (1, 'Microsoft 365', 'Microsoft 365')"
    )
    connection.execute(
        "INSERT INTO job_skills VALUES (1, 'Active Directory', 'Active Directory')"
    )
    connection.execute(
        "INSERT INTO job_cv_checklists VALUES (1, 1, '2026-01-01 09:00:00')"
    )
    if profile:
        skills = json.dumps(
            [{"skill": "Microsoft 365", "raw_skill": "Office 365", "basket": "Cloud"}]
        )
        resume = "# Candidate Name\n## Profile\nSupport-focused engineer.\n## Experience\n- Maintained production systems."
        connection.execute(
            "INSERT INTO resume_profiles VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                7,
                "Support CV",
                resume,
                skills,
                "IT Support",
                "support.docx",
                "DOCX",
                "2026-01-01 09:00:00",
                b"BLOB_SECRET_MUST_NOT_LEAK",
            ),
        )
    if recommendation:
        result = {
            "selected_profile_id": 7,
            "checklist_version": 1,
            "criteria_snapshot": [
                {"id": "c1", "kind": "Required", "criterion": "Support production systems"},
                {"id": "c2", "kind": "Required", "criterion": "Use Active Directory"},
            ],
            "reason": "This CV contains the strongest verified support evidence.",
            "cv_reviews": [
                {
                    "profile_id": 7,
                    "complete": True,
                    "raw_model_responses": ["RAW_SECRET_MUST_NOT_LEAK"],
                    "pipeline_trace": {"internal": "TRACE_SECRET_MUST_NOT_LEAK"},
                    "assessments": [
                        {"criterion_id": "c1", "status": "Demonstrated"},
                        {"criterion_id": "c2", "status": "Not shown"},
                    ],
                }
            ],
        }
        connection.execute(
            "INSERT INTO job_resume_recommendations VALUES (?, ?, ?, ?, ?)",
            (1, 7, "context", json.dumps(result), "2026-01-02 09:00:00"),
        )
    connection.commit()
    connection.close()


class ApiTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.database = self.root / "development.db"
        self.live = self.root / "live-v1.db"
        self.live.touch()

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def client(self) -> TestClient:
        settings = Settings(self.database, self.live, ("http://localhost:5173",))
        return TestClient(create_app(settings))

    def test_loads_saved_job_recommendation_measures_and_sections(self) -> None:
        build_database(self.database)
        with self.client() as client:
            response = client.get("/api/jobs/1/studio")
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["job"]["title"], "Support Engineer")
        self.assertEqual(payload["recommended_cv"]["id"], 7)
        self.assertEqual(payload["evidence_measure"]["numerator"], 1)
        self.assertEqual(payload["evidence_measure"]["denominator"], 2)
        self.assertEqual(payload["keyword_measure"]["numerator"], 1)
        self.assertEqual(payload["keyword_measure"]["denominator"], 2)
        self.assertIn("Experience", [section["name"] for section in payload["sections"]])

    def test_missing_job_has_clear_error(self) -> None:
        build_database(self.database)
        with self.client() as client:
            response = client.get("/api/jobs/999/studio")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["code"], "JOB_NOT_FOUND")

    def test_missing_recommendation_does_not_choose_a_cv(self) -> None:
        build_database(self.database, recommendation=False)
        with self.client() as client:
            response = client.get("/api/jobs/1/studio")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["code"], "RECOMMENDATION_MISSING")

    def test_unavailable_recommended_cv_does_not_fall_back(self) -> None:
        build_database(self.database, profile=False)
        with self.client() as client:
            response = client.get("/api/jobs/1/studio")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["code"], "RECOMMENDED_CV_UNAVAILABLE")

    def test_sensitive_fields_and_blobs_are_not_returned(self) -> None:
        build_database(self.database)
        with self.client() as client:
            response = client.get("/api/jobs/1/studio")
        payload = response.json()

        def keys(value):
            if isinstance(value, dict):
                return set(value).union(*(keys(item) for item in value.values()))
            if isinstance(value, list):
                return set().union(*(keys(item) for item in value)) if value else set()
            return set()

        returned_keys = keys(payload)
        serialized = response.text
        self.assertNotIn("source_file", returned_keys)
        self.assertNotIn("raw_model_responses", returned_keys)
        self.assertNotIn("pipeline_trace", returned_keys)
        self.assertNotIn("result_json", returned_keys)
        self.assertNotIn("BLOB_SECRET_MUST_NOT_LEAK", serialized)
        self.assertNotIn("RAW_SECRET_MUST_NOT_LEAK", serialized)
        self.assertNotIn("TRACE_SECRET_MUST_NOT_LEAK", serialized)

    def test_refuses_live_v1_database_path(self) -> None:
        self.live.write_bytes(b"database")
        settings = Settings(self.live, self.live)
        with self.assertRaises(ConfigurationError):
            settings.validate()


if __name__ == "__main__":
    unittest.main()
