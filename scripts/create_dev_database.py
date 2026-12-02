from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


def resolved(path: Path) -> Path:
    return path.expanduser().resolve(strict=False)


def same_path(left: Path, right: Path) -> bool:
    if os.path.normcase(str(resolved(left))) == os.path.normcase(str(resolved(right))):
        return True
    if resolved(left).exists() and resolved(right).exists():
        return os.path.samefile(resolved(left), resolved(right))
    return False


def digest(path: Path) -> str:
    value = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Create an isolated v2 development database from a verified v1 backup."
    )
    parser.add_argument("--source-backup", required=True, type=Path)
    parser.add_argument("--target", required=True, type=Path)
    parser.add_argument("--live-v1", required=True, type=Path)
    parser.add_argument("--replace", action="store_true")
    args = parser.parse_args()

    source = resolved(args.source_backup)
    target = resolved(args.target)
    live = resolved(args.live_v1)
    if not source.is_file():
        parser.error(f"Backup does not exist: {source}")
    if same_path(source, live):
        parser.error("The source must be a verified backup, not the live v1 database.")
    if same_path(target, live):
        parser.error("The v2 target must not resolve to the live v1 database.")
    if target.exists() and not args.replace:
        parser.error(f"Target already exists; pass --replace to recreate it: {target}")

    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(target.suffix + ".creating")
    temporary.unlink(missing_ok=True)
    source_connection = sqlite3.connect(f"{source.as_uri()}?mode=ro", uri=True)
    source_connection.execute("PRAGMA query_only=ON")
    if source_connection.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
        source_connection.close()
        parser.error("The source backup failed SQLite integrity checking.")
    target_connection = sqlite3.connect(temporary)
    try:
        source_connection.backup(target_connection)
        target_connection.commit()
        integrity = target_connection.execute("PRAGMA integrity_check").fetchone()[0]
        foreign_key_issues = len(target_connection.execute("PRAGMA foreign_key_check").fetchall())
    finally:
        target_connection.close()
        source_connection.close()
    if integrity != "ok" or foreign_key_issues:
        temporary.unlink(missing_ok=True)
        parser.error(
            f"The copy failed validation: integrity={integrity}, foreign_key_issues={foreign_key_issues}"
        )
    if target.exists():
        target.unlink()
    temporary.replace(target)

    manifest = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "source_backup": str(source),
        "source_sha256": digest(source),
        "target": str(target),
        "target_sha256": digest(target),
        "integrity_check": integrity,
        "foreign_key_issues": foreign_key_issues,
    }
    manifest_path = target.with_suffix(target.suffix + ".manifest.json")
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Created isolated development database: {target}")
    print(f"Manifest: {manifest_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
