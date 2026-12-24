from contextlib import closing
import logging
import re
import subprocess
import sys
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from app.categories import BUILTIN_CATEGORIES, CategoryError, CategoryRepository, validate_name, rebuild_category_check
from app.config import Settings
from app.main import create_app
from app.migrations import ensure_v2_schema, schema_status
from app.cv_library import CvLibraryRepository
from app.job_details import detect_field
from tests.test_cv_library import synthetic_docx


class CategoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.path = self.root / 'test.db'
        with closing(sqlite3.connect(self.path)) as con, con:
            con.executescript('''CREATE TABLE jobs(id INTEGER PRIMARY KEY,job_title TEXT,company TEXT,location TEXT,created_at TEXT,analyzed_at TEXT,raw_description TEXT);
            CREATE TABLE resume_profiles(id INTEGER PRIMARY KEY,profile_name TEXT,resume_text TEXT,skills_json TEXT,target_domain TEXT,source_filename TEXT,source_type TEXT,updated_at TEXT,source_file BLOB);
            CREATE TABLE job_skills(job_id INTEGER,raw_skill TEXT,specific_skill TEXT);
            INSERT INTO jobs VALUES(1,'Support','Acme','City','2026-01-01',NULL,'Synthetic');''')
        ensure_v2_schema(self.path)
        # Isolate category rebuild tests from the initial research migration backup.
        (self.root / "backups").rename(self.root / "initial_backups")
        self.repo = CategoryRepository(self.path)
        self.storage = patch('app.cv_library._storage_root', return_value=self.root / 'files')
        self.storage.start()

    def tearDown(self):
        self.storage.stop(); self.temp.cleanup()

    def cv(self, category='Cloud', text='Synthetic'):
        return CvLibraryRepository(self.path).create('Base', category, synthetic_docx(text), 'test.docx')

    def legacy(self):
        with closing(sqlite3.connect(self.path)) as con, con:
            sql = con.execute("SELECT sql FROM sqlite_master WHERE name='v2_cv_pool'").fetchone()[0]
            sql = sql.replace('v2_cv_pool', 'old_pool', 1).replace("CHECK(status IN", "CHECK(category IS NULL OR category IN ('Networking','Cloud','Cybersecurity','IT Support','Infrastructure and Systems','Other')), CHECK(status IN", 1)
            con.execute(sql)
            con.execute('INSERT INTO old_pool SELECT * FROM v2_cv_pool')
            con.execute('DROP TABLE v2_cv_pool')
            con.execute('ALTER TABLE old_pool RENAME TO v2_cv_pool')
            con.execute("CREATE UNIQUE INDEX ux_v2_cv_primary_category ON v2_cv_pool(category) WHERE is_primary=1 AND status='active' AND category IS NOT NULL")

    def snapshot(self):
        with closing(sqlite3.connect(self.path)) as con, con:
            return {t: con.execute(f'SELECT * FROM {t} ORDER BY 1').fetchall() for t in ('jobs','resume_profiles','v2_cv_pool','v2_cv_versions','v2_cv_recommendations')}

    def test_seed_is_ordered_and_idempotent(self):
        ensure_v2_schema(self.path)
        self.assertEqual([r['name'] for r in self.repo.list()], list(BUILTIN_CATEGORIES))

    def test_create_normalizes_name(self):
        self.assertEqual(self.repo.create('  Data   Ops & Support ')['name'], 'Data Ops & Support')

    def test_rejects_empty_name(self):
        with self.assertRaises(CategoryError): validate_name(' ')

    def test_rejects_long_name(self):
        with self.assertRaises(CategoryError): validate_name('x' * 41)

    def test_rejects_invalid_characters(self):
        for name in ('<script>', '___', '&&'):
            with self.assertRaises(CategoryError): validate_name(name)

    def test_rejects_reserved_names(self):
        for name in ('Not set','NONE','unknown','All'):
            with self.assertRaises(CategoryError): validate_name(name)

    def test_duplicate_including_archived_is_conflict(self):
        row = self.repo.create('Data Ops'); self.repo.update(row['id'], {'status':'archived'})
        with self.assertRaises(CategoryError) as error: self.repo.create('data ops')
        self.assertEqual(error.exception.status, 409)

    def test_rename_cascades_jobs_and_cvs(self):
        row = self.repo.create('Data Ops'); cv = self.cv('Data Ops')
        with closing(sqlite3.connect(self.path)) as con, con: con.execute("UPDATE jobs SET field='Data Ops'")
        self.repo.update(row['id'], {'name':'Platform'})
        self.assertEqual(CvLibraryRepository(self.path).detail(cv['id'])['category'], 'Platform')
        with closing(sqlite3.connect(self.path)) as con, con: self.assertEqual(con.execute('SELECT field FROM jobs').fetchone()[0], 'Platform')

    def test_rename_failure_rolls_back_all_tables(self):
        row = self.repo.create('Data Ops'); self.cv('Data Ops')
        with closing(sqlite3.connect(self.path)) as con, con:
            con.execute("UPDATE jobs SET field='Data Ops'")
            con.execute("CREATE TRIGGER fail_category BEFORE UPDATE ON v2_cv_pool BEGIN SELECT RAISE(ABORT,'forced'); END")
        before = self.snapshot()
        with self.assertRaises(sqlite3.IntegrityError): self.repo.update(row['id'], {'name':'Platform'})
        self.assertEqual(self.snapshot(), before)

    def test_builtin_rename_is_refused(self):
        with self.assertRaisesRegex(CategoryError, 'Built in categories keep their name'): self.repo.update(self.repo.list()[0]['id'], {'name':'Changed'})

    def test_archive_restore_and_unchanged_assignment(self):
        row = self.repo.create('Data Ops'); cv = self.cv('Data Ops')
        self.repo.update(row['id'], {'status':'archived'})
        with self.assertRaises(CategoryError): self.cv('Data Ops', 'Other source')
        self.assertEqual(CvLibraryRepository(self.path).update(cv['id'], {'category':'Data Ops'})['category'], 'Data Ops')
        self.assertEqual(self.repo.update(row['id'], {'status':'active'})['status'], 'active')

    def test_delete_unused_and_protect_used_and_builtin(self):
        unused = self.repo.create('Unused'); self.repo.delete(unused['id'])
        row = self.repo.create('Data Ops'); cv = self.cv('Data Ops')
        for status in ('active','archived'):
            CvLibraryRepository(self.path).update(cv['id'], {'status':status})
            with self.assertRaises(CategoryError): self.repo.delete(row['id'])
        with self.assertRaises(CategoryError): self.repo.delete(self.repo.list()[0]['id'])
        with closing(sqlite3.connect(self.path)) as con, con: con.execute("UPDATE jobs SET field='Data Ops'")
        CvLibraryRepository(self.path).delete(cv['id'])
        with self.assertRaises(CategoryError): self.repo.delete(row['id'])

    def test_http_custom_category_job_pool_and_summary(self):
        with TestClient(create_app(Settings(self.path, self.root / 'other.db'))) as client:
            row = client.post('/api/categories', json={'name':'Platform'}).json()
            self.assertEqual(client.patch('/api/jobs/1', json={'field':'Platform'}).status_code, 200)
            self.assertEqual(client.patch('/api/jobs/1', json={'field':'Missing'}).status_code, 422)
            cv = self.cv('Platform')
            groups = client.get('/api/categories').json()
            self.assertEqual((groups[-1]['job_count'], groups[-1]['cv_count']), (1,1))
            self.assertIn('Platform', [r['category'] for r in client.get('/api/cvs/pool').json()])
            self.assertEqual(client.get('/api/dashboard/summary').json()['by_field']['Platform'], 1)
            self.assertEqual(client.patch(f"/api/categories/{row['id']}", json={'extra':1}).status_code, 422)
            self.assertTrue(client.get('/api/health').json()['schema_ok'])

    def test_detection_never_returns_custom_category(self):
        self.repo.create('Platform')
        self.assertNotEqual(detect_field('Platform', '', model_requester=lambda *_: None).value, 'Platform')

    def test_category_logs_only_ids(self):
        with self.assertLogs('app.categories', level=logging.INFO) as logs:
            row = self.repo.create('Private Label'); self.repo.update(row['id'], {'status':'archived'}); self.repo.delete(row['id'])
        self.assertTrue(all('Private Label' not in r.getMessage() for r in logs.records))

    def test_rebuild_preserves_rows_versions_and_references(self):
        cv = self.cv(); self.repo.create('Platform')
        CvLibraryRepository(self.path).replace(cv['id'], synthetic_docx('Version two'), 'v.docx')
        with closing(sqlite3.connect(self.path)) as con, con:
            con.execute("INSERT INTO v2_cv_recommendations(job_id,selected_profile_id,source_hash,result_json,created_at,updated_at) VALUES(1,?,'x','{}','x','x')", (cv['profile_id'],))
        self.legacy(); before = self.snapshot(); ensure_v2_schema(self.path)
        self.assertEqual(self.snapshot(), before)
        backups = list((self.root/'backups').glob('premigration_categories_*.db')); self.assertEqual(len(backups), 1)
        with closing(sqlite3.connect(backups[0])) as con: self.assertEqual(con.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
        self.assertRegex(backups[0].name, r'^premigration_categories_\d{8}_\d{6}\.db$')
        with closing(sqlite3.connect(backups[0])) as con:
            for table, rows in before.items():
                self.assertEqual(con.execute(f'SELECT * FROM {table} ORDER BY 1').fetchall(), rows)
        ensure_v2_schema(self.path); self.assertEqual(len(list((self.root/'backups').iterdir())), 1)
        with closing(sqlite3.connect(self.path)) as con, con:
            self.assertEqual(con.execute('PRAGMA foreign_key_check').fetchall(), [])
            self.assertEqual(con.execute('PRAGMA integrity_check').fetchone()[0], 'ok')

    def test_rebuild_keeps_primary_index_and_status_check(self):
        cv = self.cv(); self.legacy(); ensure_v2_schema(self.path)
        with closing(sqlite3.connect(self.path)) as con, con:
            with self.assertRaises(sqlite3.IntegrityError): con.execute("UPDATE v2_cv_pool SET status='invalid'")
            self.assertIsNotNone(con.execute("SELECT 1 FROM sqlite_master WHERE name='ux_v2_cv_primary_category'").fetchone())

    def test_failure_after_copy_rolls_back(self):
        self.cv(); self.legacy(); before = self.snapshot()
        with self.assertRaises(RuntimeError): rebuild_category_check(self.path, after_copy=lambda: (_ for _ in ()).throw(RuntimeError()))
        self.assertEqual(self.snapshot(), before)
        with closing(sqlite3.connect(self.path)) as con, con: self.assertIsNone(con.execute("SELECT 1 FROM sqlite_master WHERE name='new_v2_cv_pool'").fetchone())

    def test_backup_failure_aborts_before_migration(self):
        self.legacy(); before = self.snapshot()
        with patch('app.categories._backup_database', side_effect=OSError()), self.assertRaises(OSError): ensure_v2_schema(self.path)
        self.assertEqual(self.snapshot(), before)

    def test_fresh_schema_has_no_category_name_check(self):
        with closing(sqlite3.connect(self.path)) as con, con:
            sql = con.execute("SELECT sql FROM sqlite_master WHERE name='v2_cv_pool'").fetchone()[0]
            self.assertNotIn("category IN", sql)
            self.assertTrue(schema_status(self.path)['schema_ok'])

    def test_rebuild_preserves_triggers_and_rejects_second_primary(self):
        cv = self.cv(); self.legacy()
        with closing(sqlite3.connect(self.path)) as con, con:
            con.execute('CREATE TABLE audit_count(n INTEGER)')
            con.execute('CREATE TRIGGER audit_pool AFTER UPDATE ON v2_cv_pool BEGIN INSERT INTO audit_count VALUES(1); END')
        ensure_v2_schema(self.path)
        other = CvLibraryRepository(self.path).create('Second', 'Cloud', synthetic_docx('Different'), 'second.docx')
        with closing(sqlite3.connect(self.path)) as con, con:
            with self.assertRaises(sqlite3.IntegrityError):
                con.execute('UPDATE v2_cv_pool SET is_primary=1 WHERE id=?', (other['id'],))
            con.execute('UPDATE v2_cv_pool SET is_primary=0 WHERE id=?', (cv['id'],))
            self.assertGreater(con.execute('SELECT count(*) FROM audit_count').fetchone()[0], 0)

    def test_rebuild_allows_custom_category_after_migration(self):
        self.legacy(); ensure_v2_schema(self.path)
        self.repo.create('Platform'); self.assertEqual(self.cv('Platform')['category'], 'Platform')

    def test_unexpected_category_check_stops_before_backup(self):
        with closing(sqlite3.connect(self.path)) as con, con:
            names = ','.join(repr(name) for name in BUILTIN_CATEGORIES)
            con.execute(f'CREATE TABLE unexpected(category TEXT CHECK(category IN ({names})))')
        with self.assertRaises(RuntimeError): ensure_v2_schema(self.path)
        self.assertFalse((self.root / 'backups').exists())

    def test_legacy_startup_failure_exits_nonzero(self):
        self.legacy()
        script = "from pathlib import Path; from app.migrations import ensure_v2_schema; import sys; ensure_v2_schema(Path(sys.argv[1]))"
        # A file in place of the backup directory forces the backup safeguard to fail.
        (self.root / 'backups').write_text('blocked')
        result = subprocess.run([sys.executable, '-c', script, str(self.path)], stdin=subprocess.DEVNULL, capture_output=True, timeout=30)
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue(any('v2_cv_pool' == name for name, _ in self._checks()))

    def _checks(self):
        from app.categories import category_check_tables
        with closing(sqlite3.connect(self.path)) as con: return category_check_tables(con)

    def test_legacy_before_pool_migrates_to_healthy_schema(self):
        path = self.root / 'before_pool.db'
        with closing(sqlite3.connect(path)) as con, con:
            con.executescript('CREATE TABLE jobs(id INTEGER PRIMARY KEY,job_title TEXT,company TEXT,location TEXT,raw_description TEXT); CREATE TABLE resume_profiles(id INTEGER PRIMARY KEY,profile_name TEXT,resume_text TEXT,skills_json TEXT,target_domain TEXT,source_filename TEXT,source_type TEXT,updated_at TEXT,source_file BLOB);')
        ensure_v2_schema(path); ensure_v2_schema(path)
        with TestClient(create_app(Settings(path, self.root / 'unused.db'))) as client:
            self.assertTrue(client.get('/api/health').json()['schema_ok'])
