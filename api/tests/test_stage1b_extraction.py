from pathlib import Path
import unittest

from app.job_analysis import analyse_job_description


ROOT = Path(__file__).parents[2]
FLAT = (ROOT / "tests" / "fixtures" / "assa_abloy_flattened.txt").read_text(encoding="utf-8")
STRUCTURED = (ROOT / "tests" / "fixtures" / "assa_abloy_structured.txt").read_text(encoding="utf-8")


class Stage1bExtractionTests(unittest.TestCase):
    def assert_shape(self, description: str) -> None:
        result = analyse_job_description(description)
        responsibilities = [item for item in result.criteria if item.requirement_type == "responsibility"]
        required = [item for item in result.criteria if item.strength == "required"]
        preferred = [item for item in result.criteria if item.strength == "preferred"]
        company = [item for item in result.criteria if item.requirement_type == "company"]
        self.assertEqual(len(responsibilities), 9)
        self.assertEqual(len(required), 4)
        self.assertEqual(len(preferred), 3)
        self.assertEqual(len(company), 1)
        self.assertTrue(any("1st/2nd line support" in item.text for item in responsibilities))
        self.assertTrue(any("Australia, New Zealand" in item.text for item in responsibilities))
        self.assertTrue(any("Windows Server 2012/2016" in item.text for item in required))
        self.assertTrue(any("MS Office 365" in item.text and "Active Directory" in item.text for item in required))
        self.assertTrue(any("analysing" in item.text or "analyzing" in item.text for item in required))
        self.assertTrue(any("VMware" in item.text for item in preferred))
        self.assertTrue(any("central infrastructure" in item.text for item in preferred))
        self.assertTrue(any("63,000 colleagues" in item.text for item in company))

    def test_structured_fixture_has_expected_shape(self) -> None:
        self.assert_shape(STRUCTURED)
        self.assertFalse(any(item.source_match == "review" for item in analyse_job_description(STRUCTURED).criteria))

    def test_flattened_fixture_never_becomes_one_labelled_block(self) -> None:
        result = analyse_job_description(FLAT)
        labelled = [item for item in result.criteria if item.strength in {"required", "preferred"}]
        self.assertTrue(
            len(result.criteria) > 1
            or any(item.strength == "unclear" and item.confidence == "low" and item.source_match == "review" for item in result.criteria)
        )
        self.assertFalse(any(len(item.text) > 240 for item in labelled))

    def test_required_wording_and_preference_signals_are_scoped(self) -> None:
        result = analyse_job_description("What You'll Do\n- Participating in projects as required.\nWhat You'll Bring\n- VMware knowledge is an advantage.")
        participating = next(item for item in result.criteria if "Participating" in item.text)
        vmware = next(item for item in result.criteria if "VMware" in item.text)
        self.assertNotEqual(participating.strength, "required")
        self.assertEqual(vmware.strength, "preferred")

    def test_long_or_multi_heading_passage_is_gated(self) -> None:
        result = analyse_job_description("This is a very long passage " + ("with supported words " * 45) + " What You'll Do What You'll Bring")
        self.assertTrue(any(item.strength == "unclear" and item.confidence == "low" and item.source_match == "review" for item in result.criteria))


if __name__ == "__main__":
    unittest.main()
