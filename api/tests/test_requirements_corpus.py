import json
import re
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

from app.job_analysis import analyse_job_description
from app import checklist_provider


ROOT = Path(__file__).parents[2]


class RequirementsCorpusTests(unittest.TestCase):
    def test_parser_has_no_fixture_specific_strings(self):
        source = "\n".join((ROOT / name).read_text(encoding="utf-8") for name in ("api/app/job_analysis.py", "api/app/checklist_provider.py"))
        for forbidden in ("ASSA ABLOY", "Data3", "Systems Engineer", "Microsoft 365", "IT Infrastructure Specialist"):
            self.assertNotIn(forbidden, source)

    def test_corpus_properties(self):
        data = json.loads((ROOT / "tests/corpus/labels.json").read_text(encoding="utf-8"))
        for entry in data["postings"]:
            text = (ROOT / "tests/corpus" / entry["path"]).resolve().read_text(encoding="utf-8")
            result = analyse_job_description(text)
            for item in result.criteria:
                self.assertIn(item.source_quote, text)
                if len(item.source_quote) > 240:
                    self.assertNotIn(item.strength, {"required", "preferred"})
            for item in result.criteria:
                if item.requirement_type == "company":
                    self.assertEqual(item.strength, "unclear")
                    self.assertNotIn(item.requirement_type, {"responsibility", "requirement", "preference"})

    @patch.dict("os.environ", {"OPENAI_API_KEY": "fixture", "AIJA_V2_CHECKLIST_MODEL":"gpt-6-luna"})
    @patch("app.checklist_provider.httpx.post")
    def test_model_contract_reconstructs_source_and_rejects_skips(self, post):
        import tempfile
        from app import ai_usage
        from app.ai_settings import StudioSettings
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        token = ai_usage.current.set(StudioSettings(Path(tmp.name) / "studio.dpapi"))
        self.addCleanup(ai_usage.current.reset, token)
        post.return_value = Mock(json=lambda: {"status": "completed", "model": "fixture", "id": "r1", "output": [{"content": [{"type": "output_text", "text": json.dumps({"items": [{"block_id": "block-1", "type": "requirement", "strength": "required", "summary": "Operate systems"}, {"block_id": "block-2", "type": "company", "strength": "unclear", "summary": "Employer context"}]})}]}]})
        result, provenance = checklist_provider.extract("Must operate systems\nAbout the employer", "gpt-6-luna")
        self.assertEqual([item.source_quote for item in result], ["Must operate systems", "About the employer"])
        self.assertEqual(provenance["method"], "model")
        post.return_value = Mock(json=lambda: {"status": "completed", "model": "fixture", "id": "r2", "output": [{"content": [{"type": "output_text", "text": '{"items": []}'}]}]})
        with self.assertRaises(ValueError):
            checklist_provider.extract("Must operate systems", "gpt-6-luna")


if __name__ == "__main__":
    unittest.main()
