from __future__ import annotations

import sqlite3
import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Callable
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .models import Application, ApplicationStatusEvent, DashboardAttention, DashboardSummary, FollowUpEvent


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _today_in_configured_timezone() -> date:
    zone = os.getenv("AIJA_APP_TIMEZONE", "Australia/Melbourne")
    try:
        return datetime.now(ZoneInfo(zone)).date()
    except ZoneInfoNotFoundError:
        # Windows may not ship the IANA zone database. In that case use the
        # machine's configured local timezone instead of failing application creation.
        return datetime.now().astimezone().date()


FOLLOW_UP_BUSINESS_DAYS = 5


def add_business_days(start: date, days: int, holidays: set[date] | None = None) -> date:
    current = start
    remaining = days
    holidays = holidays or set()
    while remaining:
        current += timedelta(days=1)
        if current.weekday() < 5 and current not in holidays:
            remaining -= 1
    return current


class TrackingError(RuntimeError):
    code = "TRACKING_ERROR"


class ApplicationNotFound(TrackingError):
    code = "APPLICATION_NOT_FOUND"


class TrackingRepository:
    def __init__(self, database_path: Path, today_provider: Callable[[], date] | None = None):
        self.database_path = database_path
        self.today_provider = today_provider or _today_in_configured_timezone

    def _today(self) -> date:
        return self.today_provider()

    def _connect(self):
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        return connection

    @staticmethod
    def _application(row) -> Application:
        if row is None:
            raise ApplicationNotFound("The application was not found.")
        return Application(**dict(row))

    def list_applications(self, search: str = "", status: str = "", sort: str = "date") -> list[Application]:
        query = "SELECT * FROM v2_applications WHERE 1=1"
        params: list[object] = []
        if search.strip():
            query += " AND (LOWER(company) LIKE ? OR LOWER(job_title) LIKE ?)"
            value = f"%{search.strip().lower()}%"
            params.extend([value, value])
        if status.strip():
            query += " AND current_status = ?"
            params.append(status.strip())
        order = {"title": "job_title COLLATE NOCASE ASC", "company": "company COLLATE NOCASE ASC", "location": "company COLLATE NOCASE ASC", "date": "COALESCE(date_applied, created_at) DESC", "follow_up": "follow_up_date ASC"}.get(sort, "COALESCE(date_applied, created_at) DESC")
        connection = self._connect()
        try:
            rows = connection.execute(query + " ORDER BY " + order + ", id DESC", params).fetchall()
        finally:
            connection.close()
        return [self._application(row) for row in rows]

    def dashboard_summary(self) -> DashboardSummary:
        today = _today_in_configured_timezone().isoformat()
        connection = self._connect()
        try:
            saved_jobs = int(connection.execute("SELECT COUNT(*) FROM jobs").fetchone()[0])
            active_applications = int(connection.execute("SELECT COUNT(*) FROM v2_applications WHERE current_status NOT IN ('Rejected', 'Withdrawn', 'Archived')").fetchone()[0])
            interviews = int(connection.execute("SELECT COUNT(*) FROM v2_applications WHERE current_status = 'Interview'").fetchone()[0])
            followups_due = int(connection.execute("SELECT COUNT(*) FROM v2_applications WHERE follow_up_date IS NOT NULL AND follow_up_date <= ?", (today,)).fetchone()[0])
            statuses = ("Saved", "Applied", "Interview", "Offer", "Rejected")
            pipeline = {status: int(connection.execute("SELECT COUNT(*) FROM v2_applications WHERE current_status = ?", (status,)).fetchone()[0]) for status in statuses}
            fields = connection.execute("SELECT COALESCE(NULLIF(TRIM(field), ''), 'Not set') AS field_name, COUNT(*) AS total FROM jobs GROUP BY field_name ORDER BY field_name").fetchall()
            by_field = {str(row["field_name"]): int(row["total"]) for row in fields}
            attention_total = int(connection.execute("SELECT COUNT(*) FROM v2_applications WHERE follow_up_date IS NOT NULL").fetchone()[0])
            rows = connection.execute("""
                SELECT a.id AS application_id, a.job_id, COALESCE(j.job_title, a.job_title) AS job_title,
                       COALESCE(j.company, a.company) AS company, a.current_status AS status, a.follow_up_date,
                       a.contact_name, a.contact_email, a.contact_phone
                FROM v2_applications a JOIN jobs j ON j.id = a.job_id
                WHERE a.follow_up_date IS NOT NULL
                ORDER BY CASE WHEN a.follow_up_date < ? THEN 0 WHEN a.follow_up_date = ? THEN 1 ELSE 2 END,
                         CASE WHEN a.follow_up_date >= ? THEN a.follow_up_date END ASC,
                         CASE WHEN a.follow_up_date < ? THEN a.follow_up_date END DESC, a.id DESC
                LIMIT 5
            """, (today, today, today, today)).fetchall()
        finally:
            connection.close()
        attention = [DashboardAttention(**dict(row, due_state="overdue" if row["follow_up_date"] < today else "today" if row["follow_up_date"] == today else "upcoming")) for row in rows]
        return DashboardSummary(
            counts={"saved_jobs": saved_jobs, "active_applications": active_applications, "interviews": interviews, "followups_due": followups_due},
            pipeline=pipeline,
            by_field=by_field,
            needs_attention=attention,
            needs_attention_total=attention_total,
        )

    def ensure_for_job(self, job_id: int, *, status: str = "Applied") -> Application:
        """Create the V2 tracking row for a newly confirmed job once."""
        connection = self._connect()
        try:
            existing = connection.execute(
                "SELECT id FROM v2_applications WHERE job_id=? ORDER BY id DESC LIMIT 1",
                (job_id,),
            ).fetchone()
            if existing:
                return self.get(int(existing["id"]))
            columns = {row[1] for row in connection.execute("PRAGMA table_info(jobs)")}
            title_column = "job_title" if "job_title" in columns else "title"
            row = connection.execute(
                f"SELECT {title_column} AS title, company FROM jobs WHERE id=?",
                (job_id,),
            ).fetchone()
            if not row:
                raise TrackingError("The saved job was not found.")
            now = _now()
            submitted = self._today()
            follow_up = add_business_days(submitted, FOLLOW_UP_BUSINESS_DAYS).isoformat() if status == "Applied" else None
            with connection:
                cursor = connection.execute(
                    "INSERT INTO v2_applications "
                    "(job_id, company, job_title, current_status, date_applied, follow_up_date, reminder_state, follow_up_source, created_at, updated_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (job_id, row["company"] or "", row["title"] or "", status, submitted.isoformat() if status == "Applied" else None, follow_up, "active" if follow_up else None, "generated_default" if follow_up else None, now, now),
                )
                application_id = int(cursor.lastrowid)
                connection.execute(
                    "INSERT INTO v2_application_status_events(application_id,status,changed_at) VALUES (?,?,?)",
                    (application_id, status, now),
                )
            return self.get(application_id)
        finally:
            connection.close()

    def get(self, application_id: int) -> Application:
        connection = self._connect()
        row = connection.execute("SELECT * FROM v2_applications WHERE id=?", (application_id,)).fetchone()
        connection.close()
        return self._application(row)

    def update(self, application_id: int, payload: dict) -> Application:
        current = self.get(application_id)
        fields = {key: payload[key] for key in ("current_status", "follow_up_date", "date_applied", "reminder_state", "contact_name", "contact_role", "contact_email", "contact_phone", "notes") if key in payload}
        requested_status = fields.get("current_status", current.current_status)
        if requested_status == "Applied" and current.current_status != "Applied" and not current.date_applied:
            fields["date_applied"] = self._today().isoformat()
        applied_date = date.fromisoformat(fields.get("date_applied", current.date_applied)) if fields.get("date_applied", current.date_applied) else self._today()
        if requested_status == "Applied" and current.current_status != "Applied" and not current.follow_up_date:
            fields["follow_up_date"] = add_business_days(applied_date, FOLLOW_UP_BUSINESS_DAYS).isoformat()
            fields["reminder_state"] = "active"
        elif requested_status in {"Offer", "Rejected"}:
            fields["follow_up_date"] = None
            fields["reminder_state"] = "stopped"
        elif requested_status == "Saved":
            fields["follow_up_date"] = None
            fields["reminder_state"] = None
        elif "follow_up_date" in fields and fields["follow_up_date"]:
            fields["reminder_state"] = "active"
        if not fields:
            return current
        connection = self._connect()
        with connection:
            values = list(fields.values()) + [_now(), application_id]
            connection.execute(f"UPDATE v2_applications SET {', '.join(f'{key}=?' for key in fields)}, updated_at=? WHERE id=?", values)
            if "current_status" in fields and fields["current_status"] != current.current_status:
                connection.execute("INSERT INTO v2_application_status_events(application_id,status,changed_at) VALUES (?,?,?)", (application_id, fields["current_status"], _now()))
                if fields["current_status"] in {"Offer", "Rejected"} and current.follow_up_date:
                    connection.execute("INSERT OR IGNORE INTO v2_follow_up_events(application_id,event_type,expected_date,created_at) VALUES (?,?,?,?)", (application_id, "cleared", current.follow_up_date, _now()))
        connection.close()
        return self.get(application_id)

    def mark_followed_up(self, application_id: int, expected_date: str) -> Application:
        current = self.get(application_id)
        connection = self._connect()
        with connection:
            fresh = connection.execute("SELECT follow_up_date FROM v2_applications WHERE id=?", (application_id,)).fetchone()
            if not fresh or (fresh[0] or "") != (expected_date or ""):
                return self.get(application_id)
            try:
                followed = date.fromisoformat(expected_date)
            except ValueError:
                followed = date.today()
            next_date = add_business_days(self._today(), FOLLOW_UP_BUSINESS_DAYS).isoformat()
            inserted = connection.execute("INSERT OR IGNORE INTO v2_follow_up_events(application_id,event_type,expected_date,scheduled_for,created_at) VALUES (?,?,?,?,?)", (application_id, "followed_up", expected_date, next_date, _now())).rowcount
            if inserted:
                connection.execute("UPDATE v2_applications SET follow_up_date=?, reminder_state='active', updated_at=? WHERE id=? AND follow_up_date=?", (next_date, _now(), application_id, expected_date))
        connection.close()
        return self.get(application_id)

    def clear_follow_up(self, application_id: int, expected_date: str) -> Application:
        self.get(application_id)
        connection = self._connect()
        with connection:
            row = connection.execute("SELECT follow_up_date FROM v2_applications WHERE id=?", (application_id,)).fetchone()
            if row and (row[0] or "") == (expected_date or ""):
                connection.execute("INSERT OR IGNORE INTO v2_follow_up_events(application_id,event_type,expected_date,created_at) VALUES (?,?,?,?)", (application_id, "cleared", expected_date, _now()))
                connection.execute("UPDATE v2_applications SET follow_up_date=NULL, reminder_state='removed', updated_at=? WHERE id=? AND follow_up_date=?", (_now(), application_id, expected_date))
        connection.close()
        return self.get(application_id)

    def set_reminder(self, application_id: int) -> Application:
        self.get(application_id)
        next_date = add_business_days(self._today(), FOLLOW_UP_BUSINESS_DAYS).isoformat()
        connection = self._connect()
        with connection:
            connection.execute("UPDATE v2_applications SET follow_up_date=?, reminder_state='active', updated_at=? WHERE id=?", (next_date, _now(), application_id))
            connection.execute("INSERT OR IGNORE INTO v2_follow_up_events(application_id,event_type,expected_date,scheduled_for,created_at) VALUES (?,?,?,?,?)", (application_id, "scheduled", next_date, next_date, _now()))
        connection.close()
        return self.get(application_id)

    def delete(self, application_id: int) -> None:
        self.get(application_id)
        connection = self._connect()
        with connection:
            connection.execute("DELETE FROM v2_applications WHERE id=?", (application_id,))
        connection.close()

    def status_history(self, application_id: int) -> list[ApplicationStatusEvent]:
        self.get(application_id)
        connection = self._connect()
        rows = connection.execute("SELECT id, application_id, status, note, changed_at FROM v2_application_status_events WHERE application_id=? ORDER BY changed_at DESC, id DESC", (application_id,)).fetchall()
        connection.close()
        return [ApplicationStatusEvent(**dict(row)) for row in rows]

    def follow_up_history(self, application_id: int) -> list[FollowUpEvent]:
        self.get(application_id)
        connection = self._connect()
        rows = connection.execute("SELECT id, application_id, event_type, expected_date, scheduled_for, created_at FROM v2_follow_up_events WHERE application_id=? ORDER BY created_at DESC, id DESC", (application_id,)).fetchall()
        connection.close()
        return [FollowUpEvent(**dict(row)) for row in rows]
