import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from app.company import Companies, ResearchError
from app.migrations import ensure_v2_schema, schema_status
from tests.test_api import build_database

SITE = "https://example.org"
FACT = dict(category="Services", summary="Runs regional networks.", url=SITE + "/about",
            passage="We operate regional networks for local schools and libraries.")


class CompanyStorage(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "test.db"
        build_database(self.path)
        self.repo = Companies(self.path)
        with closing(self.repo.connect()) as db, db:
            db.execute("INSERT INTO jobs(id,company) VALUES(912,'Another listing')")
            db.execute("CREATE TABLE v2_schema_migrations(version INTEGER PRIMARY KEY,applied_at TEXT NOT NULL)")
            db.execute("INSERT INTO v2_schema_migrations VALUES(15,CURRENT_TIMESTAMP)")

    def test_backup_precedes_schema_and_second_start_is_idle(self):
        ensure_v2_schema(self.path)
        ensure_v2_schema(self.path)
        backup, = list((self.path.parent/"backups").glob("premigration_research_*.db"))
        with closing(sqlite3.connect(backup)) as db:
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0],"ok")
            self.assertEqual(db.execute("SELECT max(version) FROM v2_schema_migrations").fetchone()[0],15)
            self.assertFalse(db.execute("PRAGMA table_info(v2_employers)").fetchall())
            self.assertTrue(db.execute("SELECT 1 FROM jobs WHERE id=912").fetchone())
        self.assertTrue(schema_status(self.path)["schema_ok"])
        with closing(self.repo.connect()) as db:
            self.assertEqual(db.execute("SELECT max(version) FROM v2_schema_migrations").fetchone()[0],16)

    def test_backup_failure_leaves_database_unchanged(self):
        before = self.path.read_bytes()
        with patch("app.migrations._backup_database",side_effect=OSError),self.assertRaises(OSError):
            ensure_v2_schema(self.path)
        self.assertTrue(before == self.path.read_bytes())

    def test_reuse_confirmed_company_but_not_letter_choices(self):
        ensure_v2_schema(self.path)
        self.repo.identify(1,"direct","Example",SITE)
        self.repo.identify(912,"agency"," example ","https://www.example.org/")
        employer = self.repo.read(1)["company"]["id"]
        self.repo.save(1,employer,[FACT],refresh=True)
        fact = self.repo.read(912)["facts"][0]
        self.repo.change(912,employer,fact["id"],selected=True)
        self.assertFalse(self.repo.read(1)["facts"][0]["selected"])
        self.assertTrue(self.repo.read(912)["facts"][0]["selected"])
        self.repo.identify(912,"agency","Example","https://second.org")
        self.assertFalse(self.repo.read(912)["facts"])
        with self.assertRaises(ResearchError):
            self.repo.change(912,employer,fact["id"],selected=True)

    def test_unknown_client_and_changed_listing_do_not_reuse_employer(self):
        ensure_v2_schema(self.path)
        self.repo.identify(1,"unknown","","")
        self.assertIsNone(self.repo.read(1)["company"]["id"])
        self.repo.identify(1,"agency","Example",SITE)
        with closing(self.repo.connect()) as db, db:
            db.execute("UPDATE jobs SET company='Changed' WHERE id=1")
        self.assertIsNone(self.repo.read(1)["company"])
