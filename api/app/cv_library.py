from __future__ import annotations

from contextlib import closing
import hashlib
import io
import json
import logging
import os
import re
import sqlite3
import zipfile
import html
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .job_details import JOB_FIELDS
from .categories import category_value
from .v1_compat import parse_sections

logger = logging.getLogger(__name__)
MAX_COMPRESSED = 5 * 1024 * 1024
MAX_UNCOMPRESSED = 25 * 1024 * 1024
MAX_ENTRIES = 2000


class CvValidationError(ValueError):
    def __init__(self, code: str, message: str, status_code: int = 422):
        super().__init__(message); self.code = code; self.status_code = status_code


def sanitize_display_name(name: str) -> str:
    name = os.path.basename(str(name or "")).replace("\x00", "")
    name = "".join(char for char in name if ord(char) >= 32)
    return name[:120]


def validate_docx(data: bytes, filename: str = "") -> dict[str, Any]:
    if not data or len(data) > MAX_COMPRESSED:
        raise CvValidationError("CV_TOO_LARGE", "The CV must be no larger than 5 MB.")
    if not zipfile.is_zipfile(io.BytesIO(data)):
        raise CvValidationError("INVALID_DOCX", "Upload a valid DOCX file.")
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as package:
            if any(item.flag_bits & 1 for item in package.infolist()):
                raise CvValidationError("ENCRYPTED_DOCUMENT", "Encrypted documents are not allowed.")
            names = package.namelist()
            if len(names) > MAX_ENTRIES:
                raise CvValidationError("TOO_MANY_ENTRIES", "The DOCX contains too many files.")
            if "word/document.xml" not in names or "[Content_Types].xml" not in names:
                raise CvValidationError("INVALID_DOCX", "Upload a valid DOCX file.")
            if any(name.casefold().endswith("vbaproject.bin") for name in names):
                raise CvValidationError("MACRO_NOT_ALLOWED", "Macro-enabled documents are not allowed.")
            content_types = package.read("[Content_Types].xml").decode("utf-8", "ignore").casefold()
            if "macroenabled" in content_types or ".docm" in content_types:
                raise CvValidationError("MACRO_NOT_ALLOWED", "Macro-enabled documents are not allowed.")
            total = sum(max(0, item.file_size) for item in package.infolist())
            if total > MAX_UNCOMPRESSED:
                raise CvValidationError("CV_TOO_LARGE", "The uncompressed CV must be no larger than 25 MB.")
            if not package.read("word/document.xml").strip():
                raise CvValidationError("EMPTY_DOCUMENT", "The DOCX document is empty.")
    except zipfile.BadZipFile as error:
        raise CvValidationError("INVALID_DOCX", "Upload a valid DOCX file.") from error
    return {"original_file_name": sanitize_display_name(filename), "size_bytes": len(data), "content_hash": hashlib.sha256(data).hexdigest()}


def extract_docx_text(data: bytes) -> str:
    """Extract paragraph text from a validated DOCX without exposing its XML."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as package:
            xml = package.read("word/document.xml").decode("utf-8", "ignore")
    except (KeyError, zipfile.BadZipFile) as error:
        raise CvValidationError("INVALID_DOCX", "Upload a valid DOCX file.") from error
    xml = re.sub(r"<w:(?:br|cr)[^>]*/>", "\n", xml)
    xml = re.sub(r"</w:p>", "\n", xml)
    xml = re.sub(r"<w:tab[^>]*/>", "\t", xml)
    return re.sub(r"\n{3,}", "\n\n", html.unescape(re.sub(r"<[^>]+>", "", xml))).strip()


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _storage_root() -> Path:
    return Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local")) / "AI Job Assistant v2" / "cv-files"


class CvLibraryRepository:
    def __init__(self, database_path: Path):
        self.database_path = database_path.expanduser().resolve(strict=True)

    def _connect(self):
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        return connection

    def _log(self, action: str, cv_id: int | None, size: int, result: str):
        logger.info("cv action=%s cv_id=%s size=%s result=%s", action, cv_id, size, result)

    def _metadata(self, connection, cv_id: int):
        return connection.execute("SELECT * FROM v2_cv_pool WHERE id=?", (cv_id,)).fetchone()

    def list(self, include_archived=False, category: str | None = None):
        with closing(self._connect()) as connection, connection:
            query = "SELECT c.*, (SELECT COUNT(*) FROM v2_cv_recommendations r WHERE r.selected_profile_id=c.profile_id) AS best_match_job_count FROM v2_cv_pool c WHERE (? OR c.status='active')"
            args: list[Any] = [include_archived]
            if category: query += " AND c.category=?"; args.append(category)
            rows = connection.execute(query + " ORDER BY CASE WHEN c.is_primary=1 THEN 0 ELSE 1 END, c.category, c.label", args).fetchall()
        items = []
        for row in rows:
            item = dict(row)
            item.pop("file_path", None)
            item["name"] = item["label"]
            item["target_domain"] = item["category"]
            item["source_type"] = "DOCX"
            item["source_filename"] = item["original_file_name"]
            item["updated_at"] = item["updated_at"]
            item["has_source_document"] = True
            items.append(item)
        return items

    def pool(self):
        with closing(self._connect()) as connection, connection:
            jobs = {row[0]: row[1] for row in connection.execute("SELECT field, COUNT(*) FROM jobs GROUP BY field")}
            rows = []
            for (category,) in connection.execute("SELECT name FROM v2_categories WHERE status='active' ORDER BY is_builtin DESC,sort_order,id"):
                primary = connection.execute("SELECT id, label FROM v2_cv_pool WHERE category=? AND status='active' AND is_primary=1", (category,)).fetchone()
                rows.append({"category": category, "primary_cv": dict(primary) if primary else None, "active_cv_count": connection.execute("SELECT COUNT(*) FROM v2_cv_pool WHERE category=? AND status='active'", (category,)).fetchone()[0], "job_count": jobs.get(category, 0)})
            rows.append({"category": "Not set", "primary_cv": None, "active_cv_count": connection.execute("SELECT COUNT(*) FROM v2_cv_pool WHERE category IS NULL AND status='active'").fetchone()[0], "job_count": 0})
            return rows

    def _primary(self, connection, category: str, exclude: int | None = None):
        query = "SELECT id FROM v2_cv_pool WHERE category=? AND status='active' AND is_primary=1" + (" AND id!=?" if exclude else "")
        return connection.execute(query, (category, exclude) if exclude else (category,)).fetchone()

    def create(self, label: str, category: str, data: bytes, filename: str, make_primary=False):
        label = " ".join(label.split()).strip()
        if not 1 <= len(label) <= 80: raise CvValidationError("INVALID_LABEL", "Label must be between 1 and 80 characters.")
        with closing(self._connect()) as con:
            category = category_value(con, category)
        if not category: raise CvValidationError("INVALID_CATEGORY", "Choose a valid CV category.")
        info = validate_docx(data, filename)
        text = extract_docx_text(data)
        sections = parse_sections(text)
        counts = {section["name"]: len(section["items"]) for section in sections}
        root = _storage_root(); root.mkdir(parents=True, exist_ok=True)
        with closing(self._connect()) as connection, connection:
            if connection.execute("SELECT 1 FROM v2_cv_pool WHERE label=? AND status='active'", (label,)).fetchone(): raise CvValidationError("DUPLICATE_LABEL", "An active CV already uses that label.", 409)
            duplicate = connection.execute("SELECT label, category FROM v2_cv_pool WHERE content_hash=? AND status='active'", (info["content_hash"],)).fetchone()
            if duplicate: raise CvValidationError("DUPLICATE_HASH", f"This file matches active CV '{duplicate['label']}'.", 409)
            now = _now()
            # Some legacy profile tables require created_at and others omit it.
            has_created_at = any(
                column["name"] == "created_at"
                for column in connection.execute("PRAGMA table_info(resume_profiles)")
            )
            columns = "profile_name, resume_text, skills_json, target_domain, source_filename, source_type, updated_at, source_file"
            values = [label, text, "[]", category, info["original_file_name"], "DOCX", now, data]
            if has_created_at:
                columns += ", created_at"
                values.append(now)
            placeholders = ", ".join("?" for _ in values)
            profile = connection.execute(
                f"INSERT INTO resume_profiles ({columns}) VALUES ({placeholders})", values
            )
            profile_id = profile.lastrowid
            primary = not self._primary(connection, category) or bool(make_primary)
            if primary: connection.execute("UPDATE v2_cv_pool SET is_primary=0 WHERE category=?", (category,))
            path = root / f"{profile_id}-{info['content_hash']}.docx"; path.write_bytes(data)
            connection.execute("INSERT INTO v2_cv_pool(id, profile_id, label, category, is_primary, status, version, parent_cv_id, content_hash, size_bytes, original_file_name, file_path, created_at, updated_at, parse_status, section_counts) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (profile_id, profile_id, label, category, primary, "active", 1, None, info["content_hash"], len(data), info["original_file_name"], str(path), now, now, "ready" if text else "needs_attention", json.dumps(counts)))
            connection.execute("INSERT INTO v2_cv_versions(cv_id, version, content_hash, size_bytes, file_path, created_at) VALUES(?,?,?,?,?,?)", (profile_id, 1, info["content_hash"], len(data), str(path), now)); connection.commit()
        self._log("upload", int(profile_id), len(data), "stored")
        return self.detail(int(profile_id))

    def update(self, cv_id: int, values: dict[str, Any]):
        allowed = {"label", "category", "is_primary", "status"}
        if set(values) - allowed: raise CvValidationError("UNEXPECTED_FIELD", "Only label, category, is_primary and status are allowed.")
        with closing(self._connect()) as connection, connection:
            row = self._metadata(connection, cv_id)
            if not row: raise CvValidationError("CV_NOT_FOUND", "The CV was not found.", 404)
            category = values.get("category", row["category"])
            category = category_value(connection, category, row['category'])
            if "label" in values and (not 1 <= len(str(values["label"]).strip()) <= 80): raise CvValidationError("INVALID_LABEL", "Label must be between 1 and 80 characters.")
            if values.get("is_primary") is False:
                raise CvValidationError("INVALID_PRIMARY", "Only true is accepted for is_primary.")
            status = values.get("status", row["status"]); primary = bool(values.get("is_primary", row["is_primary"]))
            if status == "archived": primary = False
            if category != row["category"]:
                primary = bool(not self._primary(connection, category)) if category else False
            if primary:
                connection.execute("UPDATE v2_cv_pool SET is_primary=0 WHERE category=?", (category,))
            connection.execute("UPDATE v2_cv_pool SET label=?, category=?, is_primary=?, status=?, updated_at=? WHERE id=?", (values.get("label", row["label"]), category, primary, status, _now(), cv_id))
            connection.execute("UPDATE resume_profiles SET profile_name=?, target_domain=?, updated_at=? WHERE id=?", (values.get("label", row["label"]), category, _now(), row["profile_id"])); connection.commit()
        self._log("update", cv_id, 0, "stored"); return self.detail(cv_id)

    def replace(self, cv_id: int, data: bytes, filename: str):
        info = validate_docx(data, filename)
        text = extract_docx_text(data)
        sections = parse_sections(text)
        with closing(self._connect()) as connection, connection:
            row = self._metadata(connection, cv_id)
            if not row: raise CvValidationError("CV_NOT_FOUND", "The CV was not found.", 404)
            duplicate = connection.execute("SELECT 1 FROM v2_cv_pool WHERE content_hash=? AND id!=? AND status='active'", (info["content_hash"], cv_id)).fetchone()
            if duplicate: raise CvValidationError("DUPLICATE_HASH", "This file matches another active CV.", 409)
            version = int(row["version"]) + 1
            path = _storage_root(); path.mkdir(parents=True, exist_ok=True)
            file_path = path / f"{row['profile_id']}-{info['content_hash']}.docx"; file_path.write_bytes(data)
            now = _now()
            connection.execute("UPDATE resume_profiles SET resume_text=?, source_filename=?, source_file=?, updated_at=? WHERE id=?", (text, info["original_file_name"], data, now, row["profile_id"]))
            connection.execute("UPDATE v2_cv_pool SET version=?, content_hash=?, size_bytes=?, original_file_name=?, file_path=?, updated_at=?, parse_status=?, section_counts=? WHERE id=?", (version, info["content_hash"], len(data), info["original_file_name"], str(file_path), now, "ready" if text else "needs_attention", json.dumps({section["name"]: len(section["items"]) for section in sections}), cv_id))
            connection.execute("INSERT INTO v2_cv_versions(cv_id, version, content_hash, size_bytes, file_path, created_at) VALUES(?,?,?,?,?,?)", (cv_id, version, info["content_hash"], len(data), str(file_path), now))
            old = connection.execute("SELECT id, file_path FROM v2_cv_versions WHERE cv_id=? ORDER BY version DESC", (cv_id,)).fetchall()
            for item in old[5:]:
                version_hash = connection.execute("SELECT content_hash FROM v2_cv_versions WHERE id=?", (item[0],)).fetchone()[0]
                referenced = connection.execute("SELECT 1 FROM v2_cv_recommendations WHERE selected_content_hash=? LIMIT 1", (version_hash,)).fetchone()
                if not referenced:
                    connection.execute("DELETE FROM v2_cv_versions WHERE id=?", (item[0],))
                    try: Path(item[1]).unlink(missing_ok=True)
                    except OSError: logger.warning("cv file cleanup failed cv_id=%s", cv_id)
            connection.commit()
        self._log("replace", cv_id, len(data), "stored")
        return self.detail(cv_id)

    def detail(self, cv_id: int):
        with closing(self._connect()) as connection, connection:
            row = self._metadata(connection, cv_id)
            if not row: raise CvValidationError("CV_NOT_FOUND", "The CV was not found.", 404)
            versions = [dict(item) for item in connection.execute("SELECT version, created_at, size_bytes FROM v2_cv_versions WHERE cv_id=? ORDER BY version DESC", (cv_id,)).fetchall()]
            jobs = [dict(item) for item in connection.execute("SELECT j.id, j.job_title AS title, j.company FROM jobs j JOIN v2_cv_recommendations r ON r.job_id=j.id WHERE r.selected_profile_id=? ORDER BY j.id DESC LIMIT 5", (row["profile_id"],)).fetchall()]
        result = dict(row); result.pop("file_path", None); result["versions"] = versions; result["jobs"] = jobs; return result

    def preview(self, cv_id: int, hide_contact=True):
        with closing(self._connect()) as connection, connection:
            row = self._metadata(connection, cv_id); profile = connection.execute("SELECT resume_text FROM resume_profiles WHERE id=?", (row["profile_id"],)).fetchone() if row else None
            if not row: raise CvValidationError("CV_NOT_FOUND", "The CV was not found.", 404)
            text = str(profile[0] or "")
        if hide_contact:
            text = re.sub(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", "[email hidden]", text)
            text = re.sub(r"(?i)https?://(?:www\.)?(?:linkedin\.com/in|github\.com)/[^\s]+", "[profile link hidden]", text)
            text = re.sub(r"(?<!\d)(?:\+?61\s*\(?0?\)?\s*4\d{2}[ .-]?\d{3}[ .-]?\d{3}|\(?0[2-9]\)?[ .-]?\d{4}[ .-]?\d{4}|\+?1\s*\(\d{3}\)\s*\d{3}-\d{4}|04(?:\d{2}|x{2})[ .-]?\d{3}[ .-]?\d{3})(?!\d)", "[phone hidden]", text, flags=re.IGNORECASE)
            text = re.sub(r"(?im)^\s*(?:unit\s+\d+\s*/\s*)?\d{1,5}\s+[A-Za-z][A-Za-z ]+\s+(?:street|st|road|rd|avenue|ave|drive|dr|court|ct|lane|ln|place|pl|boulevard|blvd|highway|hwy)\b.*$", "[address hidden]", text)
            text = re.sub(r"(?im)^\s*PO Box\s+\d+.*$", "[address hidden]", text)
        self._log("preview", cv_id, 0, "served"); return {"sections": parse_sections(text), "hide_contact": hide_contact}

    def download(self, cv_id: int, version: int | None = None):
        with closing(self._connect()) as connection, connection:
            row = self._metadata(connection, cv_id)
            if not row:
                raise CvValidationError("CV_NOT_FOUND", "The CV was not found.", 404)
            if version is not None:
                version_row = connection.execute("SELECT file_path FROM v2_cv_versions WHERE cv_id=? AND version=?", (cv_id, version)).fetchone()
                if not version_row: raise CvValidationError("VERSION_NOT_FOUND", "The requested CV version was not found.", 404)
                path = Path(version_row[0])
            else:
                path = Path(row["file_path"] or "")
            if not path.is_file():
                profile = connection.execute("SELECT source_file FROM resume_profiles WHERE id=?", (row["profile_id"],)).fetchone()
                if not profile or not profile[0]:
                    raise CvValidationError("CV_FILE_MISSING", "The CV file is not available.", 404)
                return bytes(profile[0]), sanitize_display_name(row["original_file_name"] or "cv.docx")
            data = path.read_bytes()
        self._log("download", cv_id, len(data), "served")
        return data, sanitize_display_name(row["original_file_name"] or "cv.docx")

    def delete(self, cv_id: int):
        with closing(self._connect()) as connection, connection:
            row = self._metadata(connection, cv_id)
            if not row:
                raise CvValidationError("CV_NOT_FOUND", "The CV was not found.", 404)
            profile_id = row["profile_id"]
            if connection.execute("SELECT 1 FROM v2_cv_recommendations WHERE selected_profile_id=? LIMIT 1", (profile_id,)).fetchone():
                raise CvValidationError("CV_IN_USE", "This CV is used by a job recommendation.", 409)
            paths = [item[0] for item in connection.execute("SELECT file_path FROM v2_cv_versions WHERE cv_id=?", (cv_id,)).fetchall()]
            connection.execute("DELETE FROM v2_cv_pool WHERE id=?", (cv_id,))
            connection.execute("DELETE FROM resume_profiles WHERE id=?", (profile_id,))
            connection.commit()
        for name in paths:
            try:
                Path(name).unlink(missing_ok=True)
            except OSError:
                logger.warning("cv file cleanup failed cv_id=%s", cv_id)
        self._log("delete", cv_id, 0, "deleted")
