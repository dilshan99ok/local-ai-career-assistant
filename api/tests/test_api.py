from __future__ import annotations

import json
import hashlib
import io
import re
import sqlite3
import tempfile
import unittest
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import ConfigurationError, Settings
from app.main import create_app


def make_docx(paragraph: str, *, split_at: int | None = None) -> bytes:
    if split_at is None:
        runs = f'<w:r><w:rPr><w:color w:val="223344"/></w:rPr><w:t>{paragraph}</w:t></w:r>'
    else:
        runs = (
            f'<w:r><w:rPr><w:b/></w:rPr><w:t>{paragraph[:split_at]}</w:t></w:r>'
            f'<w:r><w:rPr><w:i/></w:rPr><w:t>{paragraph[split_at:]}</w:t></w:r>'
        )
    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '<w:body><w:p><w:pPr><w:spacing w:after="120"/></w:pPr>' + runs
        + '</w:p><w:sectPr/></w:body></w:document>'
    )
    parts = {
        '[Content_Types].xml': (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
            '</Types>'
        ),
        '_rels/.rels': (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
            '</Relationships>'
        ),
        'word/document.xml': document,
    }
    output = io.BytesIO()
    with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as package:
        for name, value in parts.items():
            package.writestr(name, value)
    return output.getvalue()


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
        resume = (
            "# Candidate Name\n## Profile\nSupport-focused engineer.\n## Skills\n"
            "Productivity support: Microsoft 365 administration and user support.\n"
            "## Experience\n- Maintained production systems."
        )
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
                make_docx("Productivity support: Microsoft 365 administration and user support."),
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
                        {
                            "criterion_id": "c1", "status": "Demonstrated",
                            "evidence_state": "direct",
                            "evidence": "Productivity support: Microsoft 365 administration and user support.",
                            "reason": "The CV directly states Microsoft 365 support work.",
                        },
                        {
                            "criterion_id": "c2", "status": "Not shown",
                            "evidence_state": "none", "evidence": "",
                        },
                    ],
                }
            ],
            "suggestions": [
                {
                    "criterion_id": "c1", "edit_section": "Skills",
                    "suggested_wording": "Microsoft 365 administration and user support.",
                    "clarify": "",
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
        self.assertEqual(
            {term["label"]: term["state"] for term in payload["keyword_terms"]},
            {"Active Directory": "missing", "Microsoft 365": "matched"},
        )
        self.assertIn("Experience", [section["name"] for section in payload["sections"]])

    def test_cosmetic_or_rearrangement_only_suggestion_is_not_supported(self) -> None:
        build_database(self.database)
        connection = sqlite3.connect(self.database)
        result = json.loads(connection.execute(
            "SELECT result_json FROM job_resume_recommendations WHERE job_id = 1"
        ).fetchone()[0])
        result["suggestions"][0]["suggested_wording"] = (
            "Productivity support — Microsoft 365 administration and user support."
        )
        connection.execute(
            "UPDATE job_resume_recommendations SET result_json = ? WHERE job_id = 1",
            (json.dumps(result),),
        )
        connection.commit()
        connection.close()
        with self.client() as client:
            suggestion = client.post("/api/jobs/1/draft").json()["suggestions"][0]
        self.assertEqual(suggestion["support_state"], "needs_input")
        self.assertEqual(suggestion["proposed_text"], suggestion["original_text"])
        self.assertIn("cosmetic", suggestion["reason"].lower())

    def test_present_term_with_unproven_experience_level_requests_evidence(self) -> None:
        build_database(self.database)
        connection = sqlite3.connect(self.database)
        result = json.loads(connection.execute(
            "SELECT result_json FROM job_resume_recommendations WHERE job_id = 1"
        ).fetchone()[0])
        assessment = result["cv_reviews"][0]["assessments"][0]
        assessment["status"] = "Partially demonstrated"
        assessment["evidence_state"] = "related_insufficient"
        assessment["clarification"] = "What Microsoft 365 administration tasks did you perform?"
        connection.execute(
            "UPDATE job_resume_recommendations SET result_json = ? WHERE job_id = 1",
            (json.dumps(result),),
        )
        connection.commit()
        connection.close()
        with self.client() as client:
            suggestion = client.post("/api/jobs/1/draft").json()["suggestions"][0]
        self.assertEqual(suggestion["support_state"], "needs_input")
        self.assertIn("does not establish", suggestion["reason"])
        self.assertEqual(
            suggestion["clarification"],
            "What Microsoft 365 administration tasks did you perform?",
        )

    def test_legacy_generated_edit_is_repaired_when_evidence_no_longer_supports_it(self) -> None:
        build_database(self.database)
        with self.client() as client:
            draft = client.post("/api/jobs/1/draft").json()
        suggestion = draft["suggestions"][0]
        connection = sqlite3.connect(self.database)
        result = json.loads(connection.execute(
            "SELECT result_json FROM job_resume_recommendations WHERE job_id = 1"
        ).fetchone()[0])
        assessment = result["cv_reviews"][0]["assessments"][0]
        assessment["status"] = "Partially demonstrated"
        assessment["evidence_state"] = "related_insufficient"
        connection.execute(
            "UPDATE job_resume_recommendations SET result_json = ? WHERE job_id = 1",
            (json.dumps(result),),
        )
        connection.execute(
            "UPDATE v2_tailoring_suggestions "
            "SET action_state = 'accepted', edited_text = proposed_text, support_state = 'supported' "
            "WHERE id = ?",
            (suggestion["id"],),
        )
        connection.commit()
        connection.close()
        with self.client() as client:
            repaired = client.get("/api/jobs/1/draft").json()["suggestions"][0]
        connection = sqlite3.connect(self.database)
        history = connection.execute(
            "SELECT event_type, snapshot_json, explanation "
            "FROM v2_tailoring_suggestion_history WHERE suggestion_id = ?",
            (suggestion["id"],),
        ).fetchone()
        connection.close()
        self.assertEqual(repaired["support_state"], "needs_input")
        self.assertEqual(repaired["action_state"], "pending")
        self.assertEqual(repaired["proposed_text"], repaired["original_text"])
        self.assertEqual(repaired["current_text"], repaired["original_text"])
        self.assertTrue(repaired["review_required"])
        self.assertIn("preserved in suggestion history", repaired["review_note"])
        self.assertEqual(history[0], "legacy_revalidation_reset")
        historical = json.loads(history[1])
        self.assertEqual(historical["action_state"], "accepted")
        self.assertEqual(historical["support_state"], "supported")
        self.assertEqual(historical["proposed_text"], suggestion["proposed_text"])
        self.assertIn("Review required", history[2])

    def test_genuine_supported_suggestion_is_kept(self) -> None:
        build_database(self.database)
        with self.client() as client:
            suggestion = client.post("/api/jobs/1/draft").json()["suggestions"][0]
        self.assertEqual(suggestion["support_state"], "supported")
        self.assertNotEqual(suggestion["original_text"], suggestion["proposed_text"])
        self.assertEqual(suggestion["export_state"], "ready")

    def test_job_specific_draft_accepts_supported_edit_without_changing_source(self) -> None:
        build_database(self.database)
        with self.client() as client:
            source_before = sqlite3.connect(self.database).execute(
                "SELECT resume_text FROM resume_profiles WHERE id = 7"
            ).fetchone()[0]
            created = client.post("/api/jobs/1/draft")
            self.assertEqual(created.status_code, 200)
            draft = created.json()
            suggestion = next(item for item in draft["suggestions"] if item["support_state"] == "supported")
            accepted = client.patch(
                f"/api/jobs/1/draft/suggestions/{suggestion['id']}",
                json={
                    "action_state": "accepted",
                    "edited_text": "Microsoft 365 administration.",
                },
            )
            self.assertEqual(accepted.status_code, 200)
            accepted_payload = accepted.json()
            preview_text = [
                item["text"]
                for section in accepted_payload["preview_sections"]
                for item in section["items"]
            ]
            self.assertIn(
                "Microsoft 365 administration.",
                preview_text,
            )
            reopened = client.get("/api/jobs/1/draft")
            self.assertEqual(reopened.json()["suggestions"][0]["action_state"], "accepted")
            source_after = sqlite3.connect(self.database).execute(
                "SELECT resume_text FROM resume_profiles WHERE id = 7"
            ).fetchone()[0]
            history_count = sqlite3.connect(self.database).execute(
                "SELECT COUNT(*) FROM v2_tailoring_suggestion_history "
                "WHERE suggestion_id = ? AND event_type = 'user_accepted'",
                (suggestion["id"],),
            ).fetchone()[0]
        self.assertEqual(source_before, source_after)
        self.assertEqual(history_count, 1)

    def test_download_patches_only_approved_text_and_records_manifest(self) -> None:
        build_database(self.database)
        connection = sqlite3.connect(self.database)
        source_before = connection.execute(
            "SELECT source_file FROM resume_profiles WHERE id = 7"
        ).fetchone()[0]
        source_hash = hashlib.sha256(source_before).hexdigest()
        connection.close()
        with self.client() as client:
            draft = client.post("/api/jobs/1/draft").json()
            suggestion = next(item for item in draft["suggestions"] if item["support_state"] == "supported")
            accepted = client.patch(
                f"/api/jobs/1/draft/suggestions/{suggestion['id']}",
                json={"action_state": "accepted", "edited_text": None},
            ).json()
            self.assertTrue(accepted["download_available"])
            response = client.get("/api/jobs/1/draft/download")
        self.assertEqual(response.status_code, 200)
        output = response.content
        with zipfile.ZipFile(io.BytesIO(source_before)) as source_package, zipfile.ZipFile(io.BytesIO(output)) as output_package:
            source_parts = {name: source_package.read(name) for name in source_package.namelist()}
            output_parts = {name: output_package.read(name) for name in output_package.namelist()}
        self.assertEqual(source_parts.keys(), output_parts.keys())
        changed = [name for name in source_parts if source_parts[name] != output_parts[name]]
        self.assertEqual(changed, ["word/document.xml"])
        source_xml = source_parts["word/document.xml"].decode("utf-8")
        output_xml = output_parts["word/document.xml"].decode("utf-8")
        self.assertIn("Productivity support: Microsoft 365 administration and user support.", source_xml)
        self.assertIn("Microsoft 365 administration and user support.", output_xml)
        self.assertEqual(re.findall(r"<w:pPr>.*?</w:pPr>", source_xml), re.findall(r"<w:pPr>.*?</w:pPr>", output_xml))
        self.assertEqual(re.findall(r"<w:rPr>.*?</w:rPr>", source_xml), re.findall(r"<w:rPr>.*?</w:rPr>", output_xml))
        connection = sqlite3.connect(self.database)
        source_after = connection.execute(
            "SELECT source_file FROM resume_profiles WHERE id = 7"
        ).fetchone()[0]
        manifest_count = connection.execute(
            "SELECT COUNT(*) FROM v2_tailoring_exports"
        ).fetchone()[0]
        connection.close()
        self.assertEqual(hashlib.sha256(source_after).hexdigest(), source_hash)
        self.assertEqual(manifest_count, 1)

    def test_pending_or_rejected_suggestions_are_not_downloaded(self) -> None:
        build_database(self.database)
        with self.client() as client:
            draft = client.post("/api/jobs/1/draft").json()
            self.assertFalse(draft["download_available"])
            pending_download = client.get("/api/jobs/1/draft/download")
            suggestion = draft["suggestions"][0]
            client.patch(
                f"/api/jobs/1/draft/suggestions/{suggestion['id']}",
                json={"action_state": "rejected", "edited_text": None},
            )
            rejected_download = client.get("/api/jobs/1/draft/download")
        self.assertEqual(pending_download.status_code, 409)
        self.assertEqual(rejected_download.status_code, 409)

    def test_cross_run_docx_target_blocks_download(self) -> None:
        build_database(self.database)
        original = "Productivity support: Microsoft 365 administration and user support."
        connection = sqlite3.connect(self.database)
        connection.execute(
            "UPDATE resume_profiles SET source_file = ? WHERE id = 7",
            (make_docx(original, split_at=10),),
        )
        connection.commit()
        connection.close()
        with self.client() as client:
            draft = client.post("/api/jobs/1/draft").json()
            suggestion = draft["suggestions"][0]
            accepted = client.patch(
                f"/api/jobs/1/draft/suggestions/{suggestion['id']}",
                json={"action_state": "accepted", "edited_text": None},
            ).json()
            download = client.get("/api/jobs/1/draft/download")
        self.assertEqual(accepted["suggestions"][0]["export_state"], "unsupported")
        self.assertFalse(accepted["download_available"])
        self.assertEqual(download.status_code, 409)

    def test_reject_and_reopen_change_only_the_proposal_state(self) -> None:
        build_database(self.database)
        with self.client() as client:
            draft = client.post("/api/jobs/1/draft").json()
            suggestion = next(item for item in draft["suggestions"] if item["support_state"] == "supported")
            rejected = client.patch(
                f"/api/jobs/1/draft/suggestions/{suggestion['id']}",
                json={"action_state": "rejected", "edited_text": None},
            )
            reopened = client.patch(
                f"/api/jobs/1/draft/suggestions/{suggestion['id']}",
                json={"action_state": "pending", "edited_text": suggestion["current_text"]},
            )
        self.assertEqual(rejected.status_code, 200)
        self.assertEqual(rejected.json()["suggestions"][0]["action_state"], "rejected")
        self.assertEqual(reopened.status_code, 200)
        self.assertEqual(reopened.json()["suggestions"][0]["action_state"], "pending")

    def test_unsafe_user_edit_is_rejected_and_does_not_modify_preview(self) -> None:
        build_database(self.database)
        with self.client() as client:
            draft = client.post("/api/jobs/1/draft").json()
            suggestion = draft["suggestions"][0]
            response = client.patch(
                f"/api/jobs/1/draft/suggestions/{suggestion['id']}",
                json={
                    "action_state": "accepted",
                    "edited_text": "Led enterprise Microsoft 365 migrations for 10,000 users.",
                },
            )
            current = client.get("/api/jobs/1/draft").json()
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["code"], "UNSAFE_EDIT")
        self.assertEqual(current["suggestions"][0]["action_state"], "pending")

    def test_ambiguous_source_target_is_visible_but_cannot_be_accepted(self) -> None:
        build_database(self.database)
        connection = sqlite3.connect(self.database)
        connection.execute(
            "UPDATE resume_profiles SET resume_text = resume_text || "
            "'\nProductivity support: Microsoft 365 administration and user support.' WHERE id = 7"
        )
        connection.commit()
        connection.close()
        with self.client() as client:
            draft = client.post("/api/jobs/1/draft").json()
            suggestion = draft["suggestions"][0]
            response = client.patch(
                f"/api/jobs/1/draft/suggestions/{suggestion['id']}",
                json={"action_state": "accepted", "edited_text": None},
            )
        self.assertEqual(suggestion["support_state"], "ambiguous")
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.json()["code"], "UNSAFE_EDIT")

    def test_changed_source_text_gets_a_separate_draft_identity(self) -> None:
        build_database(self.database)
        with self.client() as client:
            first = client.post("/api/jobs/1/draft").json()
            connection = sqlite3.connect(self.database)
            connection.execute(
                "UPDATE resume_profiles SET resume_text = resume_text || '\nAdditional source line.' WHERE id = 7"
            )
            connection.commit()
            connection.close()
            second = client.post("/api/jobs/1/draft").json()
        self.assertNotEqual(first["id"], second["id"])
        self.assertNotEqual(first["source_text_sha256"], second["source_text_sha256"])

    def test_discard_removes_only_current_job_specific_draft(self) -> None:
        build_database(self.database)
        with self.client() as client:
            client.post("/api/jobs/1/draft")
            response = client.delete("/api/jobs/1/draft")
            missing = client.get("/api/jobs/1/draft")
            profile_count = sqlite3.connect(self.database).execute(
                "SELECT COUNT(*) FROM resume_profiles"
            ).fetchone()[0]
        self.assertEqual(response.status_code, 204)
        self.assertEqual(missing.status_code, 404)
        self.assertEqual(profile_count, 1)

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
