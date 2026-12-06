import json
import sqlite3
import tempfile
import unittest
import gc
from pathlib import Path

from app.job_analysis import JobAnalysisRepository, _remap_corrections, analyse_job_description
from app.migrations import ensure_v2_schema
from app.models import Criterion


class Stage1bStep34Tests(unittest.TestCase):
    def criterion(self, text, block):
        return Criterion(id="id-" + block, text=text, summary=text, summary_state="ready", strength="expected", source_quote=text, source_block_id=block, section_type="requirements", requirement_type="requirement", confidence="high", source_match="matched")

    def test_corrections_remap_by_block_text_and_preserve_unresolved(self):
        old = [self.criterion("Experience with networks", "block-a"), self.criterion("Document incidents", "block-b")]
        new = [self.criterion("Document incidents clearly", "block-new"), self.criterion("Experience with networks", "block-a")]
        applied, overrides = _remap_corrections(old, new, {"criteria_overrides": {"block-a": {"summary": "Network experience"}, "block-b": {"summary": "Keep evidence"}}})
        self.assertEqual(next(x for x in applied if x.source_block_id == "block-a").summary, "Network experience")
        self.assertEqual(next(x for x in applied if x.source_block_id == "block-new").summary, "Keep evidence")
        gone, data = _remap_corrections(old, [new[1]], {"criteria_overrides": {"block-b": {"summary": "Keep"}}})
        self.assertEqual(data["unresolved_corrections"][0]["status"], "needs a decision")

    def test_gated_actions_write_history_and_only_split_saves_on_confirm(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
            db = Path(temp) / "v2.db"
            connection = sqlite3.connect(db)
            connection.execute("CREATE TABLE jobs (id INTEGER PRIMARY KEY, raw_description TEXT)")
            connection.execute("INSERT INTO jobs VALUES (1, 'Requirements:\\n- Experience with networks')")
            connection.commit(); connection.close()
            ensure_v2_schema(db)
            repo = JobAnalysisRepository(db)
            repo.analyse(1)
            passage = repo.get(1).criteria[0].source_quote
            proposal = repo.split_by_headings(1, passage)
            self.assertFalse(proposal["saved"])
            before = len(repo.get(1).criteria)
            repo.ignore_passage(1, passage)
            self.assertTrue(repo.get(1).criteria[0].ignored)
            repo.confirm_split(1, passage, proposal["items"])
            self.assertGreaterEqual(len(repo.get(1).criteria), before)
            repo.edit_manually(1, passage, [self.criterion("Manual criterion", "manual-1")])
            with sqlite3.connect(db) as check:
                self.assertGreater(check.execute("SELECT COUNT(*) FROM v2_job_analysis_history").fetchone()[0], 0)
            repo = None
            gc.collect()


if __name__ == "__main__":
    unittest.main()
