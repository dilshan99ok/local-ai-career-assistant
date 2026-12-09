import os
import sqlite3
import tempfile
import unittest
import subprocess
import re
import time
from unittest.mock import patch
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


class OpsServingTests(unittest.TestCase):
    ROOT = Path(__file__).parents[2]

    def run_backup(self, database: Path, folder: Path | str):
        return subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(self.ROOT / "scripts" / "backup_database.ps1"), "-DatabasePath", str(database), "-BackupDirectory", str(folder)], capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=30)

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

    def test_cleanup_only_deletes_exact_backup_files_and_sidecars(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); database = root / "development.db"; database.write_text("db", encoding="utf-8"); folder = root / "backups"; folder.mkdir()
            for index in range(12):
                path = folder / f"development_20260101_{index:04d}.db"; path.write_text(str(index), encoding="utf-8"); os.utime(path, (1_700_000_000 + index, 1_700_000_000 + index))
            (folder / "development_20260101_0000.db-wal").write_text("wal", encoding="utf-8")
            (folder / "development_20260101_0000.db-shm").write_text("shm", encoding="utf-8")
            unrelated = [folder / "manual_before_stage2.db", folder / "notes.txt", folder / "development_2026_manual.db"]
            for path in unrelated: path.write_text("keep", encoding="utf-8")
            nested = folder / "development_20260101_9999.db"; nested.mkdir(); (nested / "inside.txt").write_text("keep", encoding="utf-8")
            result = self.run_backup(database, folder)
            self.assertEqual(result.returncode, 0, result.stderr)
            for path in unrelated: self.assertTrue(path.exists())
            self.assertTrue((nested / "inside.txt").exists())
            matching = [path for path in folder.iterdir() if path.is_file() and re.match(r"^development_\d{8}_\d{4}\.db$", path.name)]
            self.assertEqual(len(matching), 10)

    def test_cleanup_never_deletes_newest_by_file_time_not_filename(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); database = root / "development.db"; database.write_text("db", encoding="utf-8"); folder = root / "backups"; folder.mkdir()
            for index in range(11):
                path = folder / f"development_20260101_{index:04d}.db"; path.write_text(str(index), encoding="utf-8"); os.utime(path, (1_700_000_000 + index, 1_700_000_000 + index))
            newest = folder / "development_20250101_0000.db"; newest.write_text("newest", encoding="utf-8"); os.utime(newest, (1_800_000_000, 1_800_000_000))
            result = self.run_backup(database, folder)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(newest.exists(), "newest is selected by file time, not the timestamp in its filename")

    def test_invalid_backup_folder_warns_and_deletes_nothing(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); database = root / "development.db"; database.write_text("db", encoding="utf-8"); sibling = root / "outside"; sibling.mkdir(); existing = sibling / "manual_before_stage2.db"; existing.write_text("keep", encoding="utf-8")
            missing = root / "missing" / "backups"
            for folder in ("", missing, sibling):
                result = self.run_backup(database, folder)
                self.assertTrue(result.stderr or result.returncode != 0)
            self.assertTrue(existing.exists())

    def test_sibling_backup_folder_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); database_dir = root / "database"; database_dir.mkdir(); database = database_dir / "development.db"; database.write_text("db", encoding="utf-8"); sibling = root / "backups"; sibling.mkdir(); existing = sibling / "manual.db"; existing.write_text("keep", encoding="utf-8")
            result = self.run_backup(database, sibling)
            self.assertNotEqual(result.returncode, 0)
            self.assertTrue(existing.exists())
            self.assertIn("Rejected backup folder", result.stderr)

    def test_parent_segments_in_backup_folder_are_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); database_dir = root / "database"; database_dir.mkdir(); database = database_dir / "development.db"; database.write_text("db", encoding="utf-8"); sibling = root / "backups"; sibling.mkdir(); existing = sibling / "manual.db"; existing.write_text("keep", encoding="utf-8")
            result = self.run_backup(database, str(database_dir / "backups" / ".." / "backups"))
            self.assertNotEqual(result.returncode, 0)
            self.assertTrue(existing.exists())

    def test_valid_backups_folder_works_end_to_end(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); database = root / "development.db"; database.write_text("db", encoding="utf-8"); (root / "development.db-wal").write_text("wal", encoding="utf-8"); (root / "development.db-shm").write_text("shm", encoding="utf-8")
            result = self.run_backup(database, root / "backups")
            self.assertEqual(result.returncode, 0, result.stderr)
            created = list((root / "backups").glob("development_*.db")); self.assertEqual(len(created), 1)
            self.assertEqual((created[0].with_name(created[0].name + "-wal")).read_text(encoding="utf-8"), "wal")
            self.assertEqual((created[0].with_name(created[0].name + "-shm")).read_text(encoding="utf-8"), "shm")

    def test_skip_rule_uses_file_time_and_creates_when_older(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); database = root / "development.db"; database.write_text("db", encoding="utf-8"); folder = root / "backups"; folder.mkdir(); recent = folder / "development_20261207_1200.db"; recent.write_text("recent", encoding="utf-8")
            now = time.time(); os.utime(recent, (now, now))
            result = self.run_backup(database, folder)
            self.assertIn("Skipped backup", result.stdout)
            old = folder / "development_20261206_1200.db"; old.write_text("old", encoding="utf-8"); os.utime(old, (now - 13 * 60 * 60, now - 13 * 60 * 60))
            os.utime(recent, (now - 14 * 60 * 60, now - 14 * 60 * 60))
            result = self.run_backup(database, folder)
            self.assertIn("Backup created:", result.stdout)

    def test_copy_failure_does_not_cleanup_existing_backups(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); folder = root / "backups"; folder.mkdir()
            for index in range(12):
                path = folder / f"development_20260101_{index:04d}.db"; path.write_text(str(index), encoding="utf-8"); os.utime(path, (1_700_000_000 + index, 1_700_000_000 + index))
            result = self.run_backup(root / "missing.db", folder)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(len([path for path in folder.glob("development_*.db") if path.is_file()]), 12)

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
            connection = sqlite3.connect(Path(directory) / "db.sqlite")
            connection.execute("CREATE TABLE jobs (id INTEGER PRIMARY KEY, job_title TEXT, company TEXT, location TEXT, raw_description TEXT, source_file TEXT)")
            connection.commit(); connection.close()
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

    def test_cache_headers_distinguish_api_html_and_assets(self):
        with tempfile.TemporaryDirectory() as directory:
            dist = Path(directory) / "dist"
            dist.mkdir()
            (dist / "index.html").write_text("<html></html>", encoding="utf-8")
            (dist / "assets").mkdir()
            (dist / "assets" / "app.js").write_text("x", encoding="utf-8")
            connection = sqlite3.connect(Path(directory) / "db.sqlite")
            connection.execute("CREATE TABLE jobs (id INTEGER PRIMARY KEY, job_title TEXT, company TEXT, location TEXT, raw_description TEXT, source_file TEXT)")
            connection.commit(); connection.close()
            with patch.dict(os.environ, {"AIJA_FRONTEND_DIST": str(dist)}):
                with TestClient(create_app(Settings(Path(directory) / "db.sqlite", Path(directory) / "live.db"))) as client:
                    self.assertEqual(client.get("/api/health").headers["cache-control"], "no-store")
                    self.assertEqual(client.get("/").headers["cache-control"], "no-cache")
                    self.assertIn("immutable", client.get("/assets/app.js").headers["cache-control"])


if __name__ == "__main__":
    unittest.main()
