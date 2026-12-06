"""Export one saved V2 job description without opening the database for writing."""
from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path


def read_only_connection(database: Path) -> sqlite3.Connection:
    if not database.is_file():
        raise FileNotFoundError(f"Database file does not exist: {database}")
    uri = f"{database.resolve().as_uri()}?mode=ro"
    connection = sqlite3.connect(uri, uri=True)
    connection.row_factory = sqlite3.Row
    return connection


def main() -> int:
    parser = argparse.ArgumentParser(description="Export a saved V2 job description read-only.")
    parser.add_argument("database", type=Path, help="Explicit path to the V2 SQLite database")
    selector = parser.add_mutually_exclusive_group(required=True)
    selector.add_argument("--title", help="Case-insensitive title search")
    selector.add_argument("--company", help="Case-insensitive company search")
    selector.add_argument("--id", type=int, help="Exact job ID, used after a multi-match listing")
    parser.add_argument("--output", required=True, type=Path, help="Text file to write the selected raw_description to")
    args = parser.parse_args()

    try:
        connection = read_only_connection(args.database)
    except (FileNotFoundError, sqlite3.Error) as error:
        print(f"Cannot open database read-only: {error}", file=sys.stderr)
        return 2

    try:
        columns = {row[1] for row in connection.execute("PRAGMA table_info(jobs)")}
        title_column = "job_title" if "job_title" in columns else "title" if "title" in columns else None
        if not title_column or "company" not in columns or "raw_description" not in columns:
            print("The database does not contain the expected jobs title, company and raw_description fields.", file=sys.stderr)
            return 2
        value = args.title or args.company
        if args.id is not None:
            rows = connection.execute(
                f"SELECT id, {title_column} AS title, company, raw_description FROM jobs WHERE id=?",
                (args.id,),
            ).fetchall()
            column = "id"
        else:
            column = title_column if args.title else "company"
            rows = connection.execute(
                f"SELECT id, {title_column} AS title, company, raw_description FROM jobs "
                f"WHERE LOWER(COALESCE({column}, '')) LIKE LOWER(?) ORDER BY id",
                (f"%{value}%",),
            ).fetchall()
    except sqlite3.Error as error:
        print(f"Could not read jobs from the database: {error}", file=sys.stderr)
        return 2
    finally:
        connection.close()

    if not rows:
        print(f"No job matched {column}={args.id if args.id is not None else value!r}.", file=sys.stderr)
        return 1
    if len(rows) > 1:
        print("Several jobs matched. Re-run with a unique search or select one by id:")
        for row in rows:
            print(f"  id={row['id']} | {row['title']} | {row['company']}")
        print("This command does not write an export when multiple jobs match.", file=sys.stderr)
        return 3

    row = rows[0]
    try:
        args.output.write_text(str(row["raw_description"] or ""), encoding="utf-8")
    except OSError as error:
        print(f"Could not write export file: {error}", file=sys.stderr)
        return 2
    print(f"Matched id={row['id']} | {row['title']} | {row['company']}")
    print(f"Exported raw_description to {args.output.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
