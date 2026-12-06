import os
import sqlite3
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


class OpsServingTests(unittest.TestCase):
    def make_client(self, dist: Path):
        database = dist.parent / "development.db"
        connection = sqlite3.connect(database)
        connection.execute("CREATE TABLE jobs (id INTEGER PRIMARY KEY, job_title TEXT, company TEXT, location TEXT, state_territory TEXT, work_mode TEXT, raw_description TEXT, source_url TEXT, created_at TEXT, analyzed_at TEXT, source_file TEXT, content_hash TEXT, extraction_model TEXT, extraction_version TEXT)")
        connection.commit()
        connection.close()
        old = os.environ.get("AIJA_FRONTEND_DIST")
        os.environ["AIJA_FRONTEND_DIST"] = str(dist)
        app = create_app(Settings(database, dist.parent / "other.db"))
        client = TestClient(app)
        self.addCleanup(lambda: os.environ.__setitem__("AIJA_FRONTEND_DIST", old) if old is not None else os.environ.pop("AIJA_FRONTEND_DIST", None))
        return client

    def test_health_and_client_routes_are_not_shadowed(self):
        with tempfile.TemporaryDirectory() as directory:
            dist = Path(directory) / "dist"
            dist.mkdir()
            (dist / "index.html").write_text("<main>built</main>", encoding="utf-8")
            with self.make_client(dist) as client:
                self.assertEqual(client.get("/api/health").status_code, 200)
                self.assertEqual(client.get("/api/health").json()["status"], "ok")
                self.assertIn("built", client.get("/overview").text)

    def test_missing_build_is_clear(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.make_client(Path(directory) / "missing") as client:
                response = client.get("/")
                self.assertEqual(response.status_code, 503)
                self.assertEqual(response.json()["status"], "frontend_build_missing")


if __name__ == "__main__":
    unittest.main()
