import sqlite3
import tempfile
import unittest
from pathlib import Path

from app.job_details import detect_arrangement, detect_field, detect_state
from app.migrations import ensure_v2_schema


class JobDetailDetectionTests(unittest.TestCase):
    def test_state_detection_handles_city_name_postcode_and_conflict(self):
        self.assertEqual(detect_state("Gold Coast, Queensland").value, "QLD")
        self.assertEqual(detect_state("3000").value, "VIC")
        self.assertIsNone(detect_state("Richmond").value)
        self.assertIsNone(detect_state("Caulfield East, Victoria", "Based in NSW").value)

    def test_arrangement_detection_is_conservative(self):
        self.assertEqual(detect_arrangement("This is a hybrid role with two office days").value, "Hybrid")
        self.assertEqual(detect_arrangement("Work from home; remote-first").value, "Remote")
        self.assertEqual(detect_arrangement("This is not a remote role and is office based").value, "On-site")
        self.assertEqual(detect_arrangement("Flexible workplace").value, "Unknown")

    def test_field_detection_is_role_independent(self):
        self.assertEqual(detect_field("Network Engineer", "routing and switching").value, "Networking")
        self.assertEqual(detect_field("Cloud Administrator", "Azure platform operations").value, "Cloud")
        self.assertEqual(detect_field("Security Analyst", "incident response").value, "Cybersecurity")
        self.assertIsNone(detect_field("Office Manager", "calendar coordination").value)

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
            row = connection.execute("SELECT job_title, work_mode, field, arrangement_source, field_source, state_source FROM jobs WHERE id=1").fetchone()
            connection.close()
            self.assertEqual(row, ("Role", "Legacy wording", None, None, None, None))


if __name__ == "__main__":
    unittest.main()
