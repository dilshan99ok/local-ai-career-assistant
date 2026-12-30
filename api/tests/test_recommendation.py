from __future__ import annotations

from contextlib import closing
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from app.migrations import ensure_v2_schema
from app.recommendation import RecommendationRepository


class RecommendationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "recommendation.db"
        connection = sqlite3.connect(self.path)
        connection.executescript(
            """
            CREATE TABLE jobs (
                id INTEGER PRIMARY KEY, job_title TEXT, company TEXT, location TEXT,
                created_at TEXT, analyzed_at TEXT, raw_description TEXT
            );
            CREATE TABLE resume_profiles (
                id INTEGER PRIMARY KEY, profile_name TEXT, resume_text TEXT, skills_json TEXT,
                target_domain TEXT, source_filename TEXT, source_type TEXT, updated_at TEXT
            );
            CREATE TABLE job_skills (job_id INTEGER, raw_skill TEXT, specific_skill TEXT);
            INSERT INTO jobs VALUES (1, 'Network Support Officer', 'Example Co', 'Sydney, NSW',
                '2026-12-01', '2026-12-01', 'Must support network operations and troubleshoot Cisco IOS.');
            INSERT INTO resume_profiles VALUES
                (1, 'General CV', '# Profile\nCustomer support experience.', '[]', 'Support', 'general.docx', 'DOCX', '2026-12-01'),
                (2, 'Network CV', '# Profile\nNetwork operations and Cisco IOS troubleshooting experience.',
                 '[{"skill":"Cisco IOS"}]', 'Networking', 'network.docx', 'DOCX', '2026-12-01');
            INSERT INTO job_skills VALUES (1, 'Cisco IOS', 'Cisco IOS');
            """
        )
        connection.commit()
        connection.close()
        ensure_v2_schema(self.path)
        self.repository = RecommendationRepository(self.path)

    def tearDown(self):
        self.temp.cleanup()

    def test_ranks_source_cvs_and_persists_selected_profile(self):
        result = self.repository.recommend(1)
        self.assertEqual(result["selected_profile_id"], 2)
        self.assertEqual(result["state"], "ready")
        self.assertEqual(self.repository.ensure_for_job(1)["selected_profile_id"], 2)
        connection = sqlite3.connect(self.path)
        self.assertEqual(connection.execute("SELECT COUNT(*) FROM v2_cv_recommendations").fetchone()[0], 1)
        connection.close()

    def test_job_choice_preserves_ranking_and_history(self):
        self.repository.recommend(1)
        self.repository.recommend(1, choice=1)
        self.assertEqual(self.repository.recommend(1, preview=True)["suggested"], 2)
        with self.assertRaises(ValueError):
            self.repository.recommend(1, choice=99)
        self.assertEqual(self.repository.ensure_for_job(1)["selected_profile_id"], 1)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM v2_recommendation_history").fetchone()[0], 1)

    def test_partial_overlap_never_awards_evidence(self):
        from app.job_analysis import JobAnalysisRepository
        JobAnalysisRepository(self.path).analyse(1)
        result = self.repository.recommend(1)
        self.assertTrue(result["checklist_version"])
        self.assertTrue(any(c["ranking_overlap"] for c in result["candidates"]))
        self.assertTrue(all(c["evidence"]["value"] is None for c in result["candidates"]))

    def test_rerun_replaces_only_v2_recommendation_record(self):
        self.repository.recommend(1)
        result = self.repository.rerun(1)
        self.assertEqual(result["selected_profile_id"], 2)
        connection = sqlite3.connect(self.path)
        self.assertEqual(connection.execute("SELECT COUNT(*) FROM resume_profiles").fetchone()[0], 2)
        connection.close()

    def test_primary_for_job_field_wins_and_saved_selection_is_stable(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE jobs SET field='Cloud'")
            db.execute("UPDATE v2_cv_pool SET category='Cloud', is_primary=1 WHERE profile_id=1")
        self.assertEqual(self.repository.ensure_for_job(1)["selected_profile_id"], 1)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE v2_cv_pool SET status='archived', is_primary=0 WHERE profile_id=1")
        self.assertEqual(self.repository.ensure_for_job(1)["selected_profile_id"], 1)
        self.assertEqual(self.repository.rerun(1)["selected_profile_id"], 2)

    def test_studio_matches_new_upload_without_skill_metadata_or_job_skill_rows(self):
        from app.repository import V1SnapshotRepository
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS applications(id INTEGER PRIMARY KEY, job_id INTEGER, current_status TEXT)")
            db.execute("DELETE FROM job_skills")
            db.execute("UPDATE resume_profiles SET skills_json='[]'")
            db.execute("UPDATE jobs SET raw_description='Cisco IOS, DNS and DNS'")
        result = self.repository.recommend(1)
        self.assertEqual(result["selected_profile_id"], 2)
        studio = V1SnapshotRepository(self.path).load_studio_snapshot(1)
        self.assertEqual(studio.keyword_measure.value, 50)
        self.assertEqual({t.label: t.state for t in studio.keyword_terms}, {"Cisco IOS": "matched", "DNS": "missing"})
        self.assertFalse(studio.evidence_measure.available)

    def test_aliases_and_boundaries_do_not_award_related_skills(self):
        from app.studio_terms import compare_terms, requested_terms
        terms = requested_terms([], "Active Directory, Entra ID, Office 365, SQL")
        _, score = compare_terms(terms, "Azure Active Directory M365 MySQL", "[]")
        self.assertEqual(score, {"value": 50, "numerator": 2, "denominator": 4})

    def test_unknown_terms_leave_score_unavailable(self):
        from app.studio_terms import compare_terms, requested_terms
        self.assertIsNone(compare_terms(requested_terms([], "General duties"), "", "[]")[1]["value"])
