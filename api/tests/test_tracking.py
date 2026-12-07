import sqlite3
import os
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from unittest.mock import patch
from pathlib import Path

from app.migrations import ensure_v2_schema
from app.tracking import TrackingRepository, _today_in_configured_timezone, add_business_days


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
        self.repository = TrackingRepository(self.path, today_provider=lambda: date(2026, 12, 7))

    def tearDown(self):
        self.temp.cleanup()

    def test_default_reminder_adds_five_business_days(self):
        self.assertEqual(add_business_days(date(2026, 12, 7), 5), date(2026, 12, 14))
        self.assertEqual(add_business_days(date(2026, 12, 5), 5), date(2026, 12, 11))
        self.assertEqual(add_business_days(date(2026, 12, 6), 5), date(2026, 12, 11))

    def test_mark_followed_up_uses_five_business_days_and_is_idempotent(self):
        application = self.repository.list_applications()[0]
        self.assertEqual(application.source_application_id, 7)
        updated = self.repository.mark_followed_up(application.id, "2026-12-03")
        self.assertEqual(updated.follow_up_date, "2026-12-14")
        repeated = self.repository.mark_followed_up(application.id, "2026-12-03")
        self.assertEqual(repeated.follow_up_date, "2026-12-14")
        events = self.repository.follow_up_history(application.id)
        self.assertEqual([event.event_type for event in events].count("followed_up"), 1)

    def test_business_day_boundaries_and_optional_holidays(self):
        cases = [("2026-12-05", "2026-12-11"), ("2026-12-06", "2026-12-11"), ("2026-12-07", "2026-12-14"), ("2026-12-09", "2026-12-16"), ("2026-12-11", "2026-12-18")]
        for start, expected in cases:
            self.assertEqual(add_business_days(date.fromisoformat(start), 5).isoformat(), expected)
        self.assertEqual(add_business_days(date(2026, 12, 7), 0), date(2026, 12, 7))
        self.assertEqual(add_business_days(date(2026, 1, 30), 1), date(2026, 2, 2))
        self.assertEqual(add_business_days(date(2026, 12, 31), 1), date(2027, 1, 1))
        self.assertEqual(add_business_days(date(2026, 12, 23), 2, {date(2026, 12, 25)}), date(2026, 12, 28))

    def test_mark_followed_up_uses_injected_today_not_existing_due_date(self):
        repository = TrackingRepository(self.path, today_provider=lambda: date(2026, 12, 11))
        updated = repository.mark_followed_up(self.repository.list_applications()[0].id, "2026-12-03")
        self.assertEqual(updated.follow_up_date, "2026-12-18")

    def test_status_outcomes_stop_and_saved_clears_reminder(self):
        application_id = self.repository.list_applications()[0].id
        self.assertEqual(self.repository.update(application_id, {"current_status": "Interview"}).reminder_state, None)
        offer = self.repository.update(application_id, {"current_status": "Offer"})
        self.assertIsNone(offer.follow_up_date)
        self.assertEqual(offer.reminder_state, "stopped")
        saved = self.repository.update(application_id, {"current_status": "Saved"})
        self.assertIsNone(saved.follow_up_date)
        self.assertIsNone(saved.reminder_state)

    def test_remove_then_set_reminder_is_reversible(self):
        application_id = self.repository.list_applications()[0].id
        removed = self.repository.clear_follow_up(application_id, "2026-12-03")
        self.assertEqual(removed.reminder_state, "removed")
        active = TrackingRepository(self.path, today_provider=lambda: date(2026, 12, 7)).set_reminder(application_id)
        self.assertEqual(active.follow_up_date, "2026-12-14")
        self.assertEqual(active.reminder_state, "active")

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

    def test_additive_migration_preserves_existing_reminder_data(self):
        connection = sqlite3.connect(self.path)
        row = connection.execute("SELECT follow_up_date, reminder_state FROM v2_applications ORDER BY id LIMIT 1").fetchone()
        self.assertEqual(row, ("2026-12-03", None))
        connection.close()

    def test_default_today_timezone_is_melbourne(self):
        previous = os.environ.pop("AIJA_APP_TIMEZONE", None)
        try:
            fixed_now = datetime(2026, 12, 7, 12, tzinfo=timezone(timedelta(hours=11)))
            with patch("app.tracking.datetime") as clock:
                clock.now.return_value = fixed_now
                self.assertEqual(_today_in_configured_timezone(), date(2026, 12, 7))
        finally:
            if previous is not None:
                os.environ["AIJA_APP_TIMEZONE"] = previous

