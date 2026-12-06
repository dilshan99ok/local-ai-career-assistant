import sqlite3
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.job_intake import state_conflict
from app.tracking import _today_in_configured_timezone
from app.main import create_app


def make_database(path: Path) -> None:
    connection = sqlite3.connect(path)
    connection.execute("CREATE TABLE jobs (id INTEGER PRIMARY KEY, job_title TEXT, company TEXT, location TEXT, state_territory TEXT, work_mode TEXT, raw_description TEXT, source_url TEXT, created_at TEXT)")
    for index in range(1, 4):
        connection.execute("INSERT INTO jobs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", (index, f"Role {index}", "Employer", "Caulfield East, Victoria, Australia" if index == 1 else "Sydney, NSW", "NSW" if index == 1 else "NSW", "Hybrid", "Requirements", "https://example.test", f"2026-01-0{index}"))
    connection.commit(); connection.close()


class Stage2BackendTests(unittest.TestCase):
    def test_state_conflict_helper(self):
        self.assertEqual(state_conflict("Caulfield East, Victoria, Australia", "NSW"), (True, "VIC"))
        self.assertEqual(state_conflict("Sydney, NSW", "New South Wales"), (False, "NSW"))
        self.assertEqual(state_conflict("Remote", "Unknown"), (False, None))

    def test_pagination_field_and_contact_contracts(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
            db = Path(temp) / "v2.db"
            make_database(db)
            settings = Settings(db, Path(temp) / "live.db", ("http://localhost:5173",))
            with TestClient(create_app(settings)) as client:
                first = client.get("/api/jobs", params={"page": 1, "page_size": 2})
                self.assertEqual(first.status_code, 200)
                self.assertEqual(first.json()["total"], 3)
                self.assertEqual(len(first.json()["items"]), 2)
                second = client.get("/api/jobs", params={"page": 2, "page_size": 2}).json()
                self.assertTrue(any(item["state_conflict"] for item in second["items"]))
                self.assertEqual(client.patch("/api/jobs/1", json={"field": "IT Support"}).status_code, 200)
                filtered = client.get("/api/jobs", params={"field": "IT Support"}).json()
                self.assertEqual([item["id"] for item in filtered["items"]], [1])
                application = client.app.state.tracking.ensure_for_job(1)
                saved = client.patch(f"/api/applications/{application.id}", json={"contact_name": "Recruiter", "contact_email": "r@example.test", "contact_phone": "0400"})
                self.assertEqual(saved.status_code, 200)
                detail = client.get("/api/jobs/1").json()
                self.assertEqual(detail["contact_name"], "Recruiter")
                self.assertEqual(detail["contact_email"], "r@example.test")
                self.assertEqual(detail["contact_phone"], "0400")

    def test_jobs_order_defaults_and_explicit_directions(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
            db = Path(temp) / "v2.db"
            make_database(db)
            settings = Settings(db, Path(temp) / "live.db", ("http://localhost:5173",))
            with TestClient(create_app(settings)) as client:
                default = client.get("/api/jobs", params={"sort": "title"})
                self.assertEqual(default.status_code, 200)
                self.assertEqual([item["title"] for item in default.json()["items"]], ["Role 1", "Role 2", "Role 3"])
                descending = client.get("/api/jobs", params={"sort": "title", "order": "desc"})
                self.assertEqual([item["title"] for item in descending.json()["items"]], ["Role 3", "Role 2", "Role 1"])
                ascending = client.get("/api/jobs", params={"sort": "title", "order": "asc"})
                self.assertEqual([item["title"] for item in ascending.json()["items"]], ["Role 1", "Role 2", "Role 3"])
                invalid = client.get("/api/jobs", params={"order": "sideways"})
                self.assertEqual(invalid.status_code, 400)

    def test_dashboard_summary_is_unpaginated_and_orders_attention(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
            db = Path(temp) / "v2.db"
            make_database(db)
            settings = Settings(db, Path(temp) / "live.db", ("http://localhost:5173",))
            with TestClient(create_app(settings)) as client:
                connection = sqlite3.connect(db)
                for index in range(4, 36):
                    connection.execute("INSERT INTO jobs (id, job_title, company, location, state_territory, work_mode, raw_description, source_url, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", (index, f"Role {index}", "Employer", "Melbourne, VIC", "VIC", "Remote", "Requirements", "https://example.test", "2026-01-01"))
                connection.commit(); connection.close()
                for index in (1, 2, 3):
                    client.app.state.tracking.ensure_for_job(index)
                today = _today_in_configured_timezone()
                connection = sqlite3.connect(db)
                connection.execute("UPDATE v2_applications SET current_status='Applied', follow_up_date=?, contact_name=NULL, contact_email=NULL, contact_phone=NULL WHERE job_id=1", ((today - timedelta(days=2)).isoformat(),))
                connection.execute("UPDATE v2_applications SET current_status='Interview', follow_up_date=? WHERE job_id=2", (today.isoformat(),))
                connection.execute("UPDATE v2_applications SET current_status='Saved', follow_up_date=? WHERE job_id=3", ((today + timedelta(days=2)).isoformat(),))
                connection.commit(); connection.close()
                summary = client.get("/api/dashboard/summary")
                self.assertEqual(summary.status_code, 200)
                payload = summary.json()
                self.assertEqual(payload["counts"]["saved_jobs"], 35)
                self.assertEqual(payload["counts"]["followups_due"], 2)
                self.assertEqual(payload["counts"]["interviews"], 1)
                self.assertEqual(payload["pipeline"]["Saved"], 1)
                self.assertEqual([row["job_id"] for row in payload["needs_attention"]], [1, 2, 3])
                self.assertEqual(payload["needs_attention"][0]["due_state"], "overdue")
                self.assertIsNone(payload["needs_attention"][0]["contact_name"])

    def test_dashboard_summary_empty_account(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
            db = Path(temp) / "v2.db"
            make_database(db)
            connection = sqlite3.connect(db)
            connection.execute("DELETE FROM jobs")
            connection.commit(); connection.close()
            settings = Settings(db, Path(temp) / "live.db", ("http://localhost:5173",))
            with TestClient(create_app(settings)) as client:
                payload = client.get("/api/dashboard/summary").json()
                self.assertEqual(payload["counts"], {"saved_jobs": 0, "active_applications": 0, "interviews": 0, "followups_due": 0})
                self.assertEqual(payload["needs_attention"], [])
                self.assertEqual(payload["needs_attention_total"], 0)


if __name__ == "__main__":
    unittest.main()
