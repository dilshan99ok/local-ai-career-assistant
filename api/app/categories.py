from __future__ import annotations

import logging
from contextlib import closing
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

BUILTIN_CATEGORIES = ('Networking', 'Cloud', 'Cybersecurity', 'IT Support', 'Infrastructure and Systems', 'Other')
logger = logging.getLogger(__name__)


class CategoryError(ValueError):
    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.status = status


def validate_name(value: str) -> str:
    name = ' '.join(value.split())
    if not 1 <= len(name) <= 40 or not re.fullmatch(r"[\w &,/\-'()]+", name, re.UNICODE) or '_' in name or not any(c.isalnum() for c in name):
        raise CategoryError('Use 1–40 letters, digits, spaces or & , / - \' ( ).')
    if name.casefold() in {'not set', 'none', 'unknown', 'all'}:
        raise CategoryError('This category name is reserved.')
    return name


def category_value(connection, value, previous=None):
    if value is None or value == '':
        return None
    row = connection.execute('SELECT name,status FROM v2_categories WHERE name=? COLLATE NOCASE', (value,)).fetchone()
    if not row:
        raise CategoryError('Choose an existing field or category.')
    if row[1] == 'archived' and row[0] != previous:
        raise CategoryError('Archived categories cannot be assigned to new items.')
    return row[0]


def seed_categories(connection):
    for order, name in enumerate(BUILTIN_CATEGORIES):
        connection.execute("INSERT OR IGNORE INTO v2_categories(name,sort_order,is_builtin,status,created_at,updated_at) VALUES(?,?,1,'active',CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)", (name, order))


class CategoryRepository:
    def __init__(self, path):
        self.path = path

    def list(self, include_archived=False):
        with closing(sqlite3.connect(self.path)) as con, con:
            con.row_factory = sqlite3.Row
            rows = con.execute("""SELECT c.id,c.name,c.is_builtin,c.status,c.sort_order,
              (SELECT count(*) FROM jobs WHERE field=c.name) job_count,
              (SELECT count(*) FROM v2_cv_pool WHERE category=c.name AND status='active') cv_count
              FROM v2_categories c WHERE ? OR c.status='active' ORDER BY c.is_builtin DESC,c.sort_order,c.id""", (include_archived,)).fetchall()
            return [dict(row) for row in rows]

    def create(self, value):
        name = validate_name(value)
        with closing(sqlite3.connect(self.path)) as con, con:
            con.execute('BEGIN IMMEDIATE')
            self._unique(con, name)
            order = con.execute('SELECT coalesce(max(sort_order),-1)+1 FROM v2_categories').fetchone()[0]
            cursor = con.execute("INSERT INTO v2_categories(name,sort_order,is_builtin,status,created_at,updated_at) VALUES(?,?,0,'active',CURRENT_TIMESTAMP,CURRENT_TIMESTAMP)", (name, order))
            id = cursor.lastrowid
        logger.info('category created id=%s', id)
        return next(row for row in self.list(True) if row['id'] == id)

    @staticmethod
    def _unique(con, name, id=None):
        row = con.execute('SELECT id,name FROM v2_categories WHERE name=? COLLATE NOCASE', (name,)).fetchone()
        if row and row[0] != id:
            raise CategoryError(f'Category already exists: {row[1]}', 409)

    def update(self, id, values):
        with closing(sqlite3.connect(self.path)) as con, con:
            con.execute('BEGIN IMMEDIATE')
            row = con.execute('SELECT name,is_builtin,status FROM v2_categories WHERE id=?', (id,)).fetchone()
            if not row: raise CategoryError('Category not found.', 404)
            name, builtin, status = row
            new = validate_name(values['name']) if values.get('name') is not None else name
            if new != name and builtin: raise CategoryError('Built in categories keep their name', 409)
            self._unique(con, new, id)
            status = values.get('status') or status
            if status not in ('active', 'archived'): raise CategoryError('Invalid status.')
            if new != name:
                for table, column in (('jobs','field'), ('v2_cv_pool','category'), ('resume_profiles','target_domain')):
                    con.execute(f'UPDATE {table} SET {column}=? WHERE {column}=?', (new, name))
            con.execute('UPDATE v2_categories SET name=?,status=?,updated_at=CURRENT_TIMESTAMP WHERE id=?', (new, status, id))
        logger.info('category updated id=%s', id)
        return next(row for row in self.list(True) if row['id'] == id)

    def delete(self, id):
        with closing(sqlite3.connect(self.path)) as con, con:
            con.execute('BEGIN IMMEDIATE')
            row = con.execute('SELECT name,is_builtin FROM v2_categories WHERE id=?', (id,)).fetchone()
            if not row: raise CategoryError('Category not found.', 404)
            if row[1]: raise CategoryError('Built in categories cannot be deleted.', 409)
            if any(con.execute(f'SELECT 1 FROM {table} WHERE {column}=? LIMIT 1', (row[0],)).fetchone() for table, column in (('jobs','field'),('v2_cv_pool','category'),('resume_profiles','target_domain'))):
                raise CategoryError('Category is in use. Archive it instead.', 409)
            con.execute('DELETE FROM v2_categories WHERE id=?', (id,))
        logger.info('category deleted id=%s', id)


def category_check_tables(connection):
    rows = connection.execute("SELECT name,sql FROM sqlite_master WHERE type='table' AND sql IS NOT NULL").fetchall()
    return [(name, sql) for name, sql in rows if any(all("'" + field.casefold() + "'" in check.casefold() for field in BUILTIN_CATEGORIES) for check in re.findall(r'\bCHECK\s*\([^;]*?(?=,\s*CHECK|\)\s*$)', sql, re.I | re.S))]


def _backup_database(path: Path, prefix="premigration_categories_"):
    path = path.resolve(strict=True)
    folder = path.parent / 'backups'
    if folder.is_symlink() or folder.resolve() != path.parent / 'backups':
        raise RuntimeError('Invalid backup folder')
    folder.mkdir(exist_ok=True)
    if folder.resolve(strict=True).parent != path.parent:
        raise RuntimeError('Invalid backup folder')
    target = folder / (prefix + datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S') + '.db')
    if target.exists() or target.is_symlink():
        raise RuntimeError('Backup already exists')
    target.touch(exist_ok=False)
    source = sqlite3.connect(path.as_uri() + '?mode=ro', uri=True)
    try:
        with closing(sqlite3.connect(target)) as destination:
            source.backup(destination)
            if destination.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                raise RuntimeError('Backup integrity check failed')
    finally:
        source.close()


def rebuild_category_check(path: Path, after_copy=None):
    # Inspect read-only before creating a backup or opening a writable connection.
    if not path.exists():
        return
    with closing(sqlite3.connect(path.resolve(strict=True).as_uri() + '?mode=ro', uri=True)) as reader:
        tables = category_check_tables(reader)
    if not tables:
        return
    if any(name != 'v2_cv_pool' for name, _ in tables):
        raise RuntimeError('Unexpected category CHECK table; migration stopped')
    _backup_database(path)
    connection = sqlite3.connect(path)
    try:
        connection.execute('PRAGMA foreign_keys=OFF')
        connection.execute('BEGIN IMMEDIATE')
        sql = connection.execute("SELECT sql FROM sqlite_master WHERE name='v2_cv_pool' AND type='table'").fetchone()[0]
        pattern = r"CHECK\s*\(\s*category\s+IS\s+NULL\s+OR\s+category\s+IN\s*\([^)]*\)\s*\)\s*,?"
        replacement = "CHECK(category IS NULL OR length(trim(category)) BETWEEN 1 AND 40),"
        new_sql, count = re.subn(pattern, replacement, sql, flags=re.I)
        if count != 1:
            raise RuntimeError('Unsupported category CHECK definition')
        new_sql = re.sub(r'(?i)(CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?)(?:"v2_cv_pool"|v2_cv_pool\b)', r'\1new_v2_cv_pool', new_sql, count=1)
        objects = connection.execute("SELECT sql FROM sqlite_master WHERE tbl_name='v2_cv_pool' AND type IN ('index','trigger') AND sql IS NOT NULL").fetchall()
        columns = [row[1] for row in connection.execute('PRAGMA table_info(v2_cv_pool)')]
        quoted = ','.join('"' + c.replace('"', '""') + '"' for c in columns)
        connection.execute(new_sql)
        connection.execute(f'INSERT INTO new_v2_cv_pool ({quoted}) SELECT {quoted} FROM v2_cv_pool')
        if after_copy:
            after_copy()
        old_count = connection.execute('SELECT count(*) FROM v2_cv_pool').fetchone()[0]
        new_count = connection.execute('SELECT count(*) FROM new_v2_cv_pool').fetchone()[0]
        differences = connection.execute(f'SELECT {quoted} FROM v2_cv_pool EXCEPT SELECT {quoted} FROM new_v2_cv_pool').fetchone()
        reverse = connection.execute(f'SELECT {quoted} FROM new_v2_cv_pool EXCEPT SELECT {quoted} FROM v2_cv_pool').fetchone()
        if old_count != new_count or differences or reverse:
            raise RuntimeError('CV pool copy verification failed')
        connection.execute('DROP TABLE v2_cv_pool')
        connection.execute('ALTER TABLE new_v2_cv_pool RENAME TO v2_cv_pool')
        for (statement,) in objects:
            connection.execute(statement)
        if connection.execute('PRAGMA foreign_key_check').fetchall() or connection.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
            raise RuntimeError('CV pool integrity verification failed')
        connection.commit()
        logger.info('category migration table=v2_cv_pool count=%s', old_count)
    except Exception:
        connection.rollback()
        logger.error('category migration failed table=v2_cv_pool')
        raise RuntimeError('Category migration failed for v2_cv_pool') from None
    finally:
        connection.execute('PRAGMA foreign_keys=ON')
        connection.close()
