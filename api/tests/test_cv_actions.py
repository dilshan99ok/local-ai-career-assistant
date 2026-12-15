from __future__ import annotations

import io
import logging
import sqlite3
import struct
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from app.cv_library import CvLibraryRepository, CvValidationError
from app.migrations import ensure_v2_schema
from app.recommendation import RecommendationRepository
from tests.test_cv_library import synthetic_docx


class CvActionBackendTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.path = self.root / 'test.db'
        self.storage = patch('app.cv_library._storage_root', return_value=self.root / 'files')
        self.storage.start()
        con = sqlite3.connect(self.path)
        con.executescript("""
            CREATE TABLE jobs (id INTEGER PRIMARY KEY, job_title TEXT, company TEXT, location TEXT, created_at TEXT, analyzed_at TEXT, raw_description TEXT);
            CREATE TABLE resume_profiles (id INTEGER PRIMARY KEY, profile_name TEXT, resume_text TEXT, skills_json TEXT, target_domain TEXT, source_filename TEXT, source_type TEXT, updated_at TEXT, source_file BLOB);
            CREATE TABLE job_skills (job_id INTEGER, raw_skill TEXT, specific_skill TEXT);
            INSERT INTO jobs VALUES (1,'Network Support','Acme','Sydney','2026-01-01',NULL,'Network Cisco IOS troubleshooting');
            INSERT INTO job_skills VALUES (1,'Cisco IOS','Cisco IOS');
        """)
        con.commit(); con.close()
        ensure_v2_schema(self.path)
        self.repo = CvLibraryRepository(self.path)

    def tearDown(self):
        self.storage.stop()
        self.temp.cleanup()

    def create(self, label, text, category='Networking'):
        return self.repo.create(label, category, synthetic_docx(text), 'synthetic.docx')

    def test_archived_best_cv_is_never_selected_for_new_review(self):
        general = self.create('General', 'Customer service')
        best = self.create('Network', 'Network Cisco IOS troubleshooting')
        recommendation = RecommendationRepository(self.path)
        self.assertEqual(recommendation.recommend(1)['selected_profile_id'], best['profile_id'])
        self.repo.update(best['id'], {'status': 'archived'})
        self.assertEqual(recommendation.rerun(1)['selected_profile_id'], general['profile_id'])

    def test_primary_swap_rolls_back_when_update_fails(self):
        first = self.create('First', 'First source')
        second = self.create('Second', 'Second source')
        with sqlite3.connect(self.path) as con:
            con.execute(f"CREATE TRIGGER fail_swap BEFORE UPDATE ON v2_cv_pool WHEN NEW.id={second['id']} AND NEW.is_primary=1 BEGIN SELECT RAISE(ABORT, 'forced failure'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            self.repo.update(second['id'], {'is_primary': True})
        with sqlite3.connect(self.path) as con:
            self.assertEqual(con.execute('SELECT id FROM v2_cv_pool WHERE is_primary=1').fetchall(), [(first['id'],)])

    def test_actions_and_failed_upload_do_not_log_cv_data(self):
        label, filename, original, text = 'Synthetic Label', 'initial.docx', 'replacement.docx', 'Private synthetic content'
        with self.assertLogs(level=logging.INFO) as captured:
            item = self.repo.create(label, 'Networking', synthetic_docx(text), filename)
            self.repo.replace(item['id'], synthetic_docx('Updated synthetic content'), original)
            self.repo.update(item['id'], {'category': 'Cloud'})
            self.repo.update(item['id'], {'status': 'archived'})
            self.repo.update(item['id'], {'status': 'active'})
            self.repo.delete(item['id'])
            try:
                self.repo.create(label, 'Cloud', b'invalid', filename)
            except CvValidationError:
                logging.getLogger(__name__).info('Upload rejected', exc_info=True)
        for record in captured.records:
            rendered = logging.Formatter().format(record)
            for secret in (label, filename, original, text, 'Updated synthetic content'):
                self.assertNotIn(secret, rendered)

    def assert_empty_storage(self):
        self.assertEqual(self.repo.list(include_archived=True), [])
        self.assertFalse((self.root / 'files').exists())

    def test_encrypted_zip_rejected_without_storage(self):
        data = bytearray(synthetic_docx('Encrypted'))
        for signature, offset in ((b'PK\x03\x04', 6), (b'PK\x01\x02', 8)):
            pos = 0
            while (pos := data.find(signature, pos)) >= 0:
                flags = struct.unpack_from('<H', data, pos + offset)[0]
                struct.pack_into('<H', data, pos + offset, flags | 1)
                pos += 4
        with self.assertRaises(CvValidationError) as error:
            self.repo.create('Encrypted', 'Cloud', bytes(data), 'encrypted.docx')
        self.assertEqual(error.exception.status_code, 422)
        self.assert_empty_storage()

    def test_zip_bomb_rejected_before_parser_without_storage(self):
        output = io.BytesIO()
        with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as package:
            package.writestr('[Content_Types].xml', '<Types/>')
            package.writestr('word/document.xml', b'x' * (26 * 1024 * 1024))
        self.assertLess(len(output.getvalue()), 5 * 1024 * 1024)
        with patch('app.cv_library.extract_docx_text') as parser:
            with self.assertRaises(CvValidationError) as error:
                self.repo.create('Bomb', 'Cloud', output.getvalue(), 'bomb.docx')
            parser.assert_not_called()
        self.assertEqual(error.exception.code, 'CV_TOO_LARGE')
        self.assert_empty_storage()
