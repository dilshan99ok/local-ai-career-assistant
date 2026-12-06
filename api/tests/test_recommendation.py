from __future__ import annotations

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
