import os
import sqlite3
import tempfile
import unittest
import subprocess
import re
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


class OpsServingTests(unittest.TestCase):
    ROOT = Path(__file__).parents[2]

    def run_backup(self, database: Path, folder: Path):
        return subprocess.run(["powershell.exe", "-NoProfile", "-File", str(self.ROOT / "scripts" / "backup_database.ps1"), "-DatabasePath", str(database), "-BackupDirectory", str(folder)], capture_output=True, text=True)

    def test_backup_keeps_newest_ten_and_ignores_unrelated_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); database = root / "development.db"; database.write_text("db", encoding="utf-8"); folder = root / "backups"; folder.mkdir()
            for index in range(12):
                path = folder / f"development_20260101_{index:04d}.db"; path.write_text(str(index), encoding="utf-8"); os.utime(path, (1_700_000_000 + index, 1_700_000_000 + index))
            unrelated = folder / "manual-notes.txt"; unrelated.write_text("keep", encoding="utf-8")
            result = self.run_backup(database, folder)
            self.assertEqual(result.returncode, 0, result.stderr)
            names = [path.name for path in folder.glob("*.db") if re.match(r"^development_\d{8}_\d{4}\.db$", path.name)]
            self.assertEqual(len(names), 10)
            self.assertTrue(unrelated.exists())
            self.assertFalse((folder / "development_20260101_0000.db").exists())

    def test_backup_skips_recent_and_reports_copy_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); database = root / "development.db"; database.write_text("db", encoding="utf-8"); folder = root / "backups"; folder.mkdir()
            recent = folder / "development_20261207_1200.db"; recent.write_text("recent", encoding="utf-8")
            result = self.run_backup(database, folder)
            self.assertEqual(result.returncode, 0)
            self.assertIn("Skipped backup", result.stdout)
            failure = self.run_backup(root / "missing.db", folder)
            self.assertNotEqual(failure.returncode, 0)

    def test_bind_and_cors_are_local_only(self):
        script = (self.ROOT / "scripts" / "start_app.ps1").read_text(encoding="utf-8")
        main = (self.ROOT / "api" / "app" / "main.py").read_text(encoding="utf-8")
        self.assertIn("--host 127.0.0.1", script)
        self.assertNotIn("0.0.0.0", script + main)
        self.assertNotIn('allow_origins=["*"]', main)
        self.assertNotIn("AIJA_V2_CORS_ORIGINS", "*")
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
