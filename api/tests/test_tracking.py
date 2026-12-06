import sqlite3
import tempfile
import unittest
from datetime import date
from pathlib import Path

from app.migrations import ensure_v2_schema
from app.tracking import TrackingRepository, add_business_days


class TrackingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "tracking.db"
        connection = sqlite3.connect(self.path)
        connection.executescript("""
            CREATE TABLE jobs (id INTEGER PRIMARY KEY, job_title TEXT, company TEXT);
            CREATE TABLE applications (
                id INTEGER PRIMARY KEY, job_id INTEGER, company TEXT, job_title TEXT,
                current_status TEXT, date_applied TEXT, follow_up_date TEXT,
                contact_name TEXT, contact_role TEXT, contact_email TEXT,
                contact_number TEXT, notes TEXT, created_at TEXT
            );
            INSERT INTO jobs VALUES (1, 'Network Engineer', 'Example Co');
            INSERT INTO applications VALUES
              (7, 1, 'Example Co', 'Network Engineer', 'Applied', '2026-12-01', '2026-12-03', '', '', '', '', '', '2026-12-01T00:00:00Z');
        """)
        connection.commit(); connection.close()
        ensure_v2_schema(self.path)
        self.repository = TrackingRepository(self.path)

    def tearDown(self):
        self.temp.cleanup()

    def test_default_reminder_adds_five_business_days(self):
        self.assertEqual(add_business_days(date(2026, 12, 7), 5), date(2026, 12, 14))
        self.assertEqual(add_business_days(date(2026, 12, 5), 5), date(2026, 12, 11))
        self.assertEqual(add_business_days(date(2026, 12, 6), 5), date(2026, 12, 11))

    def test_mirror_and_follow_up_is_seven_days_and_idempotent(self):
        application = self.repository.list_applications()[0]
        self.assertEqual(application.source_application_id, 7)
        updated = self.repository.mark_followed_up(application.id, "2026-12-03")
        self.assertEqual(updated.follow_up_date, "2026-12-10")
        repeated = self.repository.mark_followed_up(application.id, "2026-12-03")
        self.assertEqual(repeated.follow_up_date, "2026-12-10")
        events = self.repository.follow_up_history(application.id)
        self.assertEqual([event.event_type for event in events].count("followed_up"), 1)

    def test_remove_reminder_does_not_change_status(self):
        application = self.repository.list_applications()[0]
        updated = self.repository.clear_follow_up(application.id, "2026-12-03")
        self.assertIsNone(updated.follow_up_date)
        self.assertEqual(updated.current_status, "Applied")
        self.assertEqual(self.repository.follow_up_history(application.id)[0].event_type, "cleared")

    def test_delete_is_scoped_to_tracking_row(self):
        application = self.repository.list_applications()[0]
        self.repository.delete(application.id)
        self.assertEqual(self.repository.list_applications(), [])
        connection = sqlite3.connect(self.path)
        self.assertEqual(connection.execute("SELECT COUNT(*) FROM jobs").fetchone()[0], 1)
        self.assertEqual(connection.execute("SELECT COUNT(*) FROM applications").fetchone()[0], 1)
        connection.close()

