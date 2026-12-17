import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from fastapi.testclient import TestClient
from app.main import create_app
from app.config import Settings
from app.studio_terms import alignment, job_terms, focused_profile
from app.docx_export import inspect_target, apply_targets
from tests.test_api import build_database, make_docx


class StudioFlow(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "sandbox.db"
        build_database(self.path)
        self.client = TestClient(create_app(Settings(self.path, self.path.parent / "excluded.db")))
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)

    def start(self, section, line):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE jobs SET raw_description='Microsoft 365 and DNS required' WHERE id=1")
            db.execute("UPDATE resume_profiles SET resume_text=?, source_file=?, skills_json='[]' WHERE id=7",
                       (section + "\n" + line, make_docx(line)))
            db.execute("DELETE FROM job_skills")
        self.assertEqual(self.client.post("/api/jobs/1/recommendation").status_code, 200)
        return self.client.post("/api/jobs/1/draft").json()

    def accept(self, row):
        return self.client.patch("/api/jobs/1/draft/suggestions/" + row["id"],
                                 json={"action_state": "accepted", "edited_text": row["current_text"]}).json()

    def test_profile_accept_rescores_and_retains_export_after_discard(self):
        draft = self.start("Profile", "I support M365 users.")
        self.assertEqual(draft["optimisation"]["before"], draft["optimisation"]["after"])
        approved = self.accept(draft["suggestions"][0])
        self.assertEqual(approved["optimisation"]["after"]["score"], 50)
        self.assertEqual(approved["optimisation"]["before"]["score"], 25)
        response = self.client.get("/api/jobs/1/draft/download")
        self.assertEqual(response.status_code, 200)
        self.client.get("/api/jobs/1/draft/download")
        self.client.delete("/api/jobs/1/draft")
        versions = self.client.get("/api/jobs/1").json()["tailored_versions"]
        self.assertEqual(len(versions), 1)
        path = "/documents/" + str(versions[0]["id"])
        self.assertTrue(self.client.get("/api/jobs/1" + path).content == response.content)
        self.assertGreaterEqual(self.client.get("/api/jobs/2" + path).status_code, 400)

    def test_confirmed_lab_stays_lab_and_requires_approval(self):
        self.start("Skills", "Networking: TCP/IP.")
        url = "/api/jobs/1/draft/experience"
        draft = self.client.put(url, json={"term":"DNS", "context":"lab"}).json()
        self.assertFalse(draft["download_available"])
        row = draft["suggestions"][0]
        self.assertTrue("lab practice" in row["current_text"])
        self.assertTrue(self.accept(row)["download_available"])
        self.assertEqual(self.client.get("/api/jobs/1/draft").json()["optimisation"]["answers"]["DNS"], "lab")

    def test_skip_forget_and_reject_unknown_term(self):
        self.start("Skills", "Linux")
        url = "/api/jobs/1/draft/experience"
        for choice in ["skip", "forget"]:
            draft = self.client.put(url, json={"term":"DNS", "context":choice}).json()
            self.assertFalse(draft["suggestions"])
        self.assertFalse(draft["optimisation"]["answers"])
        self.assertGreaterEqual(self.client.put(url, json={"term":"Other", "context":"work"}).status_code, 400)

    def test_no_unrelated_skill_insertion(self):
        self.start("Skills", "Identity: MFA.")
        draft = self.client.put("/api/jobs/1/draft/experience", json={"term":"DNS", "context":"work"}).json()
        self.assertFalse(draft["suggestions"])

    def test_trainee_core_terms(self):
        text = ("Maintain servers and network equipment. Exposure to IT hardware or technical support. "
                "Coordinate with AWS teams. Visit https://example.aws. You will learn SQL and Azure.")
        self.assertEqual(job_terms(text, ["AWS", "SQL"]), {"Servers", "Networking", "Hardware", "Technical Support"})

    def test_specific_fault_finding_counts_once(self):
        self.assertEqual(job_terms("Troubleshooting and network troubleshooting using AWS.", []),
                         {"Network Troubleshooting", "AWS"})

    def test_sparse_posting_has_counts_without_percentage(self):
        result = alignment({"DNS"}, "DNS", "General information " * 40 + "DNS")
        self.assertEqual(result["matched"], 1)
        self.assertIsNone(result["score"])

    def test_skill_noise_and_repeated_terms(self):
        self.assertEqual(job_terms("SQL required. No AWS needed. DNS not required. SQL. Equal opportunity Python", []), {"SQL"})
        self.assertEqual(alignment({"SQL"}, "SQL SQL SQL")["score"], 100)
        self.assertEqual(alignment({"SQL"}, "No SQL experience")["score"], 0)

    def test_profile_priority_preserves_every_sentence(self):
        original = "I enjoy design. Skilled in DNS."
        self.assertEqual(focused_profile(original, {"DNS"})[0], "Skilled in DNS. I enjoy design.")
        self.assertIsNone(focused_profile(original, {"SQL"}))

    def test_literal_bullet_is_preserved(self):
        original = "Support M365"
        source = make_docx("• " + original)
        change = inspect_target(source, original, original + " users")
        self.assertEqual(change.state, "ready")
        output, _ = apply_targets(source, [change.target])
        self.assertEqual(inspect_target(output, "• Support M365 users", "Test").state, "ready")

    def test_professional_profile_uses_only_the_scoped_source(self):
        from app.studio_terms import profile_evidence
        from app.v1_compat import parse_sections
        for heading, expected in [("Experience", "Work experience"), ("Projects & Labs", "Project work")]:
            section = parse_sections(heading + "\nConfigured DNS records.")
            self.assertEqual(profile_evidence(section, {"DNS"})[0], expected)
        for line in ["Configured DNS in a lab.", "Studied DNS.", "Managed simulated DNS."]:
            self.assertIsNone(profile_evidence(parse_sections("Experience\n" + line), {"DNS"}))

    def test_filtered_requirements_ignore_equal_opportunity_statement(self):
        from app.job_analysis import _criteria
        result = _criteria("Requirements\n- Must administer DNS records.\n- Must read our equal employment opportunity statement.")
        self.assertTrue(result)
        self.assertFalse(any("opportunity" in str(row).lower() for row in result))

    def test_newly_confirmed_terms_cannot_be_replaced_with_arbitrary_claims(self):
        row = self.start("Profile", "I support M365 users.")["suggestions"][0]
        response = self.client.patch("/api/jobs/1/draft/suggestions/" + row["id"],
                                     json={"action_state":"accepted", "edited_text":"Unverified expertise"})
        self.assertEqual(response.status_code, 409)
        self.assertFalse(self.client.get("/api/jobs/1/draft").json()["download_available"])

    def test_no_cross_product_match(self):
        self.assertEqual(alignment({"Azure"}, "Azure Active Directory")["score"], 0)
        self.assertEqual(alignment({"Azure"}, "Azure AD")["score"], 0)
