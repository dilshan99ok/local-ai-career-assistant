from __future__ import annotations

import sqlite3
from pathlib import Path


MIGRATION_VERSION = 3


def ensure_v2_schema(database_path: Path) -> None:
    """Create only v2-owned tables inside the disposable v2 database."""
    connection = sqlite3.connect(database_path)
    try:
        connection.execute("PRAGMA foreign_keys=ON")
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS v2_schema_migrations (
                version INTEGER PRIMARY KEY,
                applied_at TEXT NOT NULL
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
            """
        )
        columns = {
            row[1] for row in connection.execute("PRAGMA table_info(v2_tailoring_suggestions)")
        }
        if "review_required" not in columns:
            connection.execute(
                "ALTER TABLE v2_tailoring_suggestions "
                "ADD COLUMN review_required INTEGER NOT NULL DEFAULT 0"
            )
        if "review_note" not in columns:
            connection.execute(
                "ALTER TABLE v2_tailoring_suggestions ADD COLUMN review_note TEXT"
            )
        connection.execute(
            "INSERT OR IGNORE INTO v2_schema_migrations(version, applied_at) "
            "VALUES (?, CURRENT_TIMESTAMP)",
            (MIGRATION_VERSION,),
        )
        connection.commit()
    finally:
        connection.close()
