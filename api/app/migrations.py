from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path
from .categories import BUILTIN_CATEGORIES, rebuild_category_check, seed_categories, _backup_database


MIGRATION_VERSION = 18

EXPECTED_COLUMNS = {
    "v2_letters": ("id", "job_id", "context", "body", "created_at"),
    "v2_letter_notes": ("job_id", "interest", "contribution"),
    "v2_employers": ("id", "name", "identity", "site", "refreshed"),
    "v2_research_jobs": ("job_id", "employer_id", "listed_company", "kind", "confirmed"),
    "v2_facts": ("id", "employer_id", "category", "summary", "url", "passage", "published", "retrieved", "origin", "active"),
    "v2_fact_choices": ("job_id", "fact_id", "selected"),
    "v2_job_documents": ("id", "job_id", "digest", "document", "created_at"),
    "v2_experience": ("profile_id", "term", "context"),
    "v2_categories": ("id", "name", "sort_order", "is_builtin", "status", "created_at", "updated_at"),
    "jobs": ("state_territory", "field", "arrangement_source", "field_source", "state_source"),
    "v2_applications": ("follow_up_source", "reminder_state"),
}


def ensure_v2_schema(database_path: Path) -> None:
    """Create only v2-owned tables inside the disposable v2 database."""
    if database_path.is_file() and database_path.stat().st_size:
        with closing(sqlite3.connect(database_path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            current = "v2_schema_migrations" in tables and db.execute(
                "SELECT 1 FROM v2_schema_migrations WHERE version=?", (MIGRATION_VERSION,)).fetchone()
        if tables and not current:
            _backup_database(database_path, "premigration_research_")
    rebuild_category_check(database_path)
    connection = sqlite3.connect(database_path)
    try:
        connection.execute("PRAGMA foreign_keys=ON")
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS v2_schema_migrations (
                version INTEGER PRIMARY KEY,
                applied_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS v2_categories (
                id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
                sort_order INTEGER NOT NULL, is_builtin INTEGER NOT NULL CHECK(is_builtin IN (0,1)),
                status TEXT NOT NULL CHECK(status IN ('active','archived')),
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL
            );
            CREATE UNIQUE INDEX IF NOT EXISTS ux_v2_categories_name ON v2_categories(name COLLATE NOCASE);

            CREATE TABLE IF NOT EXISTS v2_job_documents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id INTEGER NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
                digest TEXT NOT NULL, document BLOB NOT NULL, created_at TEXT NOT NULL,
                UNIQUE(job_id, digest)
            );
            CREATE TABLE IF NOT EXISTS v2_experience (
                profile_id INTEGER NOT NULL REFERENCES resume_profiles(id) ON DELETE CASCADE,
                term TEXT NOT NULL, context TEXT NOT NULL CHECK(context IN ('work','lab','skip')),
                PRIMARY KEY(profile_id, term)
            );
            CREATE TABLE IF NOT EXISTS v2_tailoring_drafts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                job_id INTEGER NOT NULL,
                source_profile_id INTEGER NOT NULL,
                source_text_sha256 TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE(job_id, source_profile_id, source_text_sha256)
            );

            CREATE TABLE IF NOT EXISTS v2_tailoring_suggestions (
                id TEXT PRIMARY KEY,
                draft_id INTEGER NOT NULL REFERENCES v2_tailoring_drafts(id) ON DELETE CASCADE,
                criterion_id TEXT,
                section_name TEXT NOT NULL,
                item_index INTEGER NOT NULL,
                original_text TEXT NOT NULL,
                original_sha256 TEXT NOT NULL,
                proposed_text TEXT NOT NULL,
                edited_text TEXT,
                job_target TEXT NOT NULL,
                reason TEXT NOT NULL,
                evidence_text TEXT NOT NULL,
                evidence_location TEXT NOT NULL,
                clarification TEXT,
                support_state TEXT NOT NULL CHECK(support_state IN ('supported', 'needs_input', 'ambiguous')),
                action_state TEXT NOT NULL CHECK(action_state IN ('pending', 'accepted', 'rejected')),
                export_state TEXT NOT NULL DEFAULT 'unavailable',
                review_required INTEGER NOT NULL DEFAULT 0,
                review_note TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE(draft_id, criterion_id, section_name, item_index)
            );

            CREATE TABLE IF NOT EXISTS v2_tailoring_exports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                draft_id INTEGER NOT NULL REFERENCES v2_tailoring_drafts(id) ON DELETE CASCADE,
                source_blob_sha256 TEXT NOT NULL,
                output_blob_sha256 TEXT NOT NULL,
                manifest_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS v2_tailoring_suggestion_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                suggestion_id TEXT NOT NULL REFERENCES v2_tailoring_suggestions(id) ON DELETE CASCADE,
                event_type TEXT NOT NULL,
                snapshot_sha256 TEXT NOT NULL,
                snapshot_json TEXT NOT NULL,
                explanation TEXT NOT NULL,
                created_at TEXT NOT NULL,
                UNIQUE(suggestion_id, event_type, snapshot_sha256)
            );

            CREATE TABLE IF NOT EXISTS v2_job_intakes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                input_method TEXT NOT NULL CHECK(input_method IN ('url', 'text')),
                source_url TEXT,
                source_text TEXT,
                fetch_state TEXT NOT NULL CHECK(fetch_state IN ('pending', 'succeeded', 'failed', 'not_needed', 'fallback')),
                analysis_state TEXT NOT NULL CHECK(analysis_state IN ('pending', 'ready', 'failed')),
                failure_code TEXT,
                failure_message TEXT,
                extracted_json TEXT,
                confirmed_job_id INTEGER,
                idempotency_key TEXT UNIQUE,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS v2_job_analysis (
                job_id INTEGER PRIMARY KEY,
                source_hash TEXT NOT NULL,
                analysis_json TEXT NOT NULL,
                detail_overrides_json TEXT NOT NULL DEFAULT '{}',
                analysis_overrides_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS v2_job_description_corrections (
                job_id INTEGER PRIMARY KEY,
                original_text TEXT NOT NULL,
                candidate_text TEXT NOT NULL,
                accepted INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS v2_applications (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_application_id INTEGER UNIQUE,
                job_id INTEGER NOT NULL,
                company TEXT NOT NULL,
                job_title TEXT NOT NULL,
                current_status TEXT NOT NULL DEFAULT 'Applied',
                date_applied TEXT,
                follow_up_date TEXT,
                follow_up_source TEXT,
                contact_name TEXT,
                contact_role TEXT,
                contact_email TEXT,
                contact_phone TEXT,
                notes TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS v2_application_status_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                application_id INTEGER NOT NULL REFERENCES v2_applications(id) ON DELETE CASCADE,
                status TEXT NOT NULL,
                note TEXT NOT NULL DEFAULT '',
                changed_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS v2_follow_up_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                application_id INTEGER NOT NULL REFERENCES v2_applications(id) ON DELETE CASCADE,
                event_type TEXT NOT NULL CHECK(event_type IN ('scheduled','followed_up','cleared')),
                expected_date TEXT,
                scheduled_for TEXT,
                created_at TEXT NOT NULL,
                UNIQUE(application_id, event_type, expected_date)
            );

            CREATE TABLE IF NOT EXISTS v2_recommendation_history (
                id INTEGER PRIMARY KEY, job_id INTEGER NOT NULL, result_json TEXT NOT NULL,
                archived_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS v2_job_analysis_history (
                id INTEGER PRIMARY KEY, job_id INTEGER NOT NULL,
                source_hash TEXT NOT NULL, analysis_json TEXT NOT NULL, overrides_json TEXT NOT NULL,
                archived_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(job_id, source_hash, analysis_json, overrides_json)
            );

            CREATE TABLE IF NOT EXISTS v2_cv_recommendations (
                job_id INTEGER PRIMARY KEY,
                selected_profile_id INTEGER,
                selected_content_hash TEXT,
                source_hash TEXT NOT NULL,
                result_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_v2_applications_job ON v2_applications(job_id);
            CREATE INDEX IF NOT EXISTS idx_v2_applications_followup ON v2_applications(follow_up_date);
            CREATE INDEX IF NOT EXISTS idx_v2_cv_recommendations_profile ON v2_cv_recommendations(selected_profile_id);
            CREATE TABLE IF NOT EXISTS v2_cv_pool (
                id INTEGER PRIMARY KEY, profile_id INTEGER NOT NULL UNIQUE, label TEXT NOT NULL,
                category TEXT, is_primary INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT 'active',
                version INTEGER NOT NULL DEFAULT 1, parent_cv_id INTEGER, content_hash TEXT NOT NULL,
                size_bytes INTEGER NOT NULL DEFAULT 0, original_file_name TEXT NOT NULL, file_path TEXT,
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL, parse_status TEXT NOT NULL DEFAULT 'ready',
                section_counts TEXT NOT NULL DEFAULT '{}',
                CHECK(status IN ('active','archived')), CHECK(parse_status IN ('ready','needs_attention'))
            );
            CREATE TABLE IF NOT EXISTS v2_cv_versions (
                id INTEGER PRIMARY KEY AUTOINCREMENT, cv_id INTEGER NOT NULL REFERENCES v2_cv_pool(id) ON DELETE CASCADE,
                version INTEGER NOT NULL, content_hash TEXT NOT NULL, size_bytes INTEGER NOT NULL,
                file_path TEXT NOT NULL, created_at TEXT NOT NULL, UNIQUE(cv_id, version)
            );
            """
        )
        connection.execute("BEGIN IMMEDIATE")
        connection.execute("""CREATE TABLE IF NOT EXISTS v2_letters (
            id INTEGER PRIMARY KEY, job_id INTEGER NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
            context TEXT NOT NULL, body TEXT NOT NULL, created_at TEXT NOT NULL)""")
        connection.execute("CREATE INDEX IF NOT EXISTS v2_letters_job ON v2_letters(job_id,id)")
        connection.execute("""CREATE TABLE IF NOT EXISTS v2_letter_notes (
            job_id INTEGER PRIMARY KEY REFERENCES jobs(id) ON DELETE CASCADE,
            interest TEXT NOT NULL, contribution TEXT NOT NULL)""")
        connection.execute("""CREATE TABLE IF NOT EXISTS v2_employers (
            id INTEGER PRIMARY KEY, name TEXT NOT NULL, identity TEXT NOT NULL UNIQUE,
            site TEXT NOT NULL, refreshed TEXT)""")
        connection.execute("""CREATE TABLE IF NOT EXISTS v2_research_jobs (
            job_id INTEGER PRIMARY KEY REFERENCES jobs(id) ON DELETE CASCADE,
            employer_id INTEGER REFERENCES v2_employers(id), listed_company TEXT NOT NULL,
            kind TEXT NOT NULL CHECK(kind IN ('direct','agency','unknown')))""")
        if "confirmed" not in {r[1] for r in connection.execute("PRAGMA table_info(v2_research_jobs)")}:
            connection.execute("ALTER TABLE v2_research_jobs ADD COLUMN confirmed INTEGER NOT NULL DEFAULT 0")
            connection.execute("UPDATE v2_research_jobs SET confirmed=1 WHERE kind!='direct'")
        connection.execute("""CREATE TABLE IF NOT EXISTS v2_facts (
            id INTEGER PRIMARY KEY, employer_id INTEGER NOT NULL REFERENCES v2_employers(id),
            category TEXT NOT NULL, summary TEXT NOT NULL, url TEXT NOT NULL, passage TEXT NOT NULL,
            published TEXT, retrieved TEXT NOT NULL, origin TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1)""")
        connection.execute("CREATE INDEX IF NOT EXISTS v2_facts_by_employer ON v2_facts(employer_id,active)")
        connection.execute("""CREATE TABLE IF NOT EXISTS v2_fact_choices (
            job_id INTEGER NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
            fact_id INTEGER NOT NULL REFERENCES v2_facts(id), selected INTEGER NOT NULL,
            PRIMARY KEY(job_id,fact_id))""")
        seed_categories(connection)
        columns = {
            row[1] for row in connection.execute("PRAGMA table_info(v2_tailoring_suggestions)")
        }
        recommendation_columns = {row[1] for row in connection.execute("PRAGMA table_info(v2_cv_recommendations)")}
        if "selected_content_hash" not in recommendation_columns:
            connection.execute("ALTER TABLE v2_cv_recommendations ADD COLUMN selected_content_hash TEXT")
        if "review_required" not in columns:
            connection.execute(
                "ALTER TABLE v2_tailoring_suggestions "
                "ADD COLUMN review_required INTEGER NOT NULL DEFAULT 0"
            )
        if "review_note" not in columns:
            connection.execute(
                "ALTER TABLE v2_tailoring_suggestions ADD COLUMN review_note TEXT"
            )
        job_columns = {row[1] for row in connection.execute("PRAGMA table_info(jobs)")}
        # Existing copied profiles become active, uncategorised pool entries.
        if "resume_profiles" in {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}:
            profile_columns = {row[1] for row in connection.execute("PRAGMA table_info(resume_profiles)")}
            source_file = "source_file" if "source_file" in profile_columns else "NULL AS source_file"
            source_filename = "source_filename" if "source_filename" in profile_columns else "'' AS source_filename"
            updated_at = "updated_at" if "updated_at" in profile_columns else "CURRENT_TIMESTAMP AS updated_at"
            for row in connection.execute(f"SELECT id, profile_name, {source_filename}, {source_file}, {updated_at} FROM resume_profiles"):
                connection.execute("INSERT OR IGNORE INTO v2_cv_pool(id, profile_id, label, category, is_primary, status, version, content_hash, size_bytes, original_file_name, created_at, updated_at, parse_status, section_counts) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (row[0], row[0], row[1] or "Unnamed CV", None, 0, "active", 1, "legacy-" + str(row[0]), len(row[3] or b""), row[2] or "", row[4] or "", row[4] or "", "ready", "{}"))
        # Keep the newest primary if an older database already contains duplicates.
        duplicate_categories = connection.execute("SELECT category FROM v2_cv_pool WHERE category IS NOT NULL AND is_primary=1 AND status='active' GROUP BY category HAVING COUNT(*)>1").fetchall()
        for (category,) in duplicate_categories:
            rows = connection.execute("SELECT id FROM v2_cv_pool WHERE category=? AND is_primary=1 AND status='active' ORDER BY updated_at DESC, id DESC", (category,)).fetchall()
            for (cv_id,) in rows[1:]:
                connection.execute("UPDATE v2_cv_pool SET is_primary=0 WHERE id=?", (cv_id,))
        connection.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_v2_cv_primary_category ON v2_cv_pool(category) WHERE is_primary=1 AND status='active' AND category IS NOT NULL")
        if "field" not in job_columns:
            connection.execute("ALTER TABLE jobs ADD COLUMN field TEXT")
        if "state_territory" not in job_columns:
            connection.execute("ALTER TABLE jobs ADD COLUMN state_territory TEXT")
            job_columns.add("state_territory")
        for name in ("arrangement_source", "field_source", "state_source"):
            if name not in job_columns:
                connection.execute(f"ALTER TABLE jobs ADD COLUMN {name} TEXT CHECK({name} IN ('auto','user'))")
        # Legacy copied-V1 schemas sometimes used `state` for the same value.
        # Copy only into an empty canonical column; never overwrite user data.
        legacy_state = next((name for name in ("state", "state_name", "state_region") if name in job_columns), None)
        if legacy_state:
            state_map = {"new south wales": "NSW", "victoria": "VIC", "queensland": "QLD", "western australia": "WA", "south australia": "SA", "tasmania": "TAS", "northern territory": "NT", "australian capital territory": "ACT", "nsw": "NSW", "vic": "VIC", "qld": "QLD", "wa": "WA", "sa": "SA", "tas": "TAS", "nt": "NT", "act": "ACT"}
            for row_id, legacy in connection.execute(f"SELECT id, {legacy_state} FROM jobs WHERE state_territory IS NULL OR TRIM(state_territory) = ''"):
                normalized = state_map.get(str(legacy or '').strip().casefold())
                if normalized:
                    connection.execute("UPDATE jobs SET state_territory=? WHERE id=? AND (state_territory IS NULL OR TRIM(state_territory)='')", (normalized, row_id))
        connection.execute(
            "INSERT OR IGNORE INTO v2_schema_migrations(version, applied_at) "
            "VALUES (?, CURRENT_TIMESTAMP)",
            (MIGRATION_VERSION,),
        )
        application_columns = {row[1] for row in connection.execute("PRAGMA table_info(v2_applications)")}
        if "follow_up_source" not in application_columns:
            connection.execute("ALTER TABLE v2_applications ADD COLUMN follow_up_source TEXT")
        if "reminder_state" not in application_columns:
            connection.execute("ALTER TABLE v2_applications ADD COLUMN reminder_state TEXT CHECK(reminder_state IN ('active','removed','stopped'))")
        # Mirror existing V1 application metadata into V2-owned tracking rows.
        # This reads the copied database only; later V2 writes never update V1 tables.
        tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if "applications" in tables:
            columns = {row[1] for row in connection.execute("PRAGMA table_info(applications)")}
            def col(name: str) -> str:
                return name if name in columns else "NULL"
            rows = connection.execute(
                f"SELECT id, {col('job_id')}, {col('company')}, {col('job_title')}, {col('current_status')}, "
                f"{col('date_applied')}, {col('follow_up_date')}, {col('contact_name')}, {col('contact_role')}, "
                f"{col('contact_email')}, {col('contact_number')}, {col('notes')}, {col('created_at')}, {col('updated_at')} "
                f"FROM applications WHERE {col('job_id')} IS NOT NULL"
            ).fetchall()
            now = "CURRENT_TIMESTAMP"
            for row in rows:
                connection.execute(
                    """INSERT OR IGNORE INTO v2_applications
                    (source_application_id, job_id, company, job_title, current_status, date_applied,
                     follow_up_date, contact_name, contact_role, contact_email, contact_phone, notes,
                     created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, COALESCE(?, CURRENT_TIMESTAMP), COALESCE(?, CURRENT_TIMESTAMP))""",
                    tuple(row),
                )
            for row in connection.execute("SELECT id, current_status, created_at FROM v2_applications").fetchall():
                connection.execute(
                    "INSERT OR IGNORE INTO v2_application_status_events(application_id,status,changed_at) VALUES (?,?,?)",
                    (row[0], row[1], row[2]),
                )
            for row in connection.execute("SELECT id, follow_up_date, created_at FROM v2_applications WHERE follow_up_date IS NOT NULL AND follow_up_date != ''").fetchall():
                connection.execute(
                    "INSERT OR IGNORE INTO v2_follow_up_events(application_id,event_type,expected_date,scheduled_for,created_at) VALUES (?,?,?,?,?)",
                    (row[0], "scheduled", row[1], row[1], row[2]),
                )
        connection.commit()
    finally:
        connection.close()


def schema_status(database_path: Path) -> dict:
    connection = sqlite3.connect(database_path)
    try:
        missing = []
        for table, columns in EXPECTED_COLUMNS.items():
            actual = {row[1] for row in connection.execute(f"PRAGMA table_info({table})")}
            missing.extend(f"{table}.{column}" for column in columns if column not in actual)
        return {"schema_ok": not missing, "missing_columns": missing}
    finally:
        connection.close()
