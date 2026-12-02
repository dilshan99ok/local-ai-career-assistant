from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import Any

from .models import CvSection, JobSummary, KeywordTerm, Measure, RecommendedCv, StudioSnapshot
from .v1_compat import parse_sections, term_coverage, term_details


class SnapshotError(RuntimeError):
    code = "SNAPSHOT_UNAVAILABLE"


class JobNotFound(SnapshotError):
    code = "JOB_NOT_FOUND"


class RecommendationMissing(SnapshotError):
    code = "RECOMMENDATION_MISSING"


class RecommendedCvUnavailable(SnapshotError):
    code = "RECOMMENDED_CV_UNAVAILABLE"


def _timestamp(value: object) -> datetime | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        return None


class V1SnapshotRepository:
    """Read the copied v1 schema without importing its UI or write layer."""

    def __init__(self, database_path: Path):
        self.database_path = database_path.expanduser().resolve(strict=True)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(
            f"{self.database_path.as_uri()}?mode=ro", uri=True
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA query_only=ON")
        connection.execute("PRAGMA foreign_keys=ON")
        return connection

    @staticmethod
    def _columns(connection: sqlite3.Connection, table: str) -> set[str]:
        return {row[1] for row in connection.execute(f"PRAGMA table_info({table})")}

    @staticmethod
    def _selected_review(result: dict[str, Any], profile_id: int) -> dict[str, Any] | None:
        return next(
            (
                review
                for review in result.get("cv_reviews") or []
                if int(review.get("profile_id") or -1) == profile_id
            ),
            None,
        )

    def load_studio_snapshot(self, job_id: int) -> StudioSnapshot:
        with closing(self._connect()) as connection:
            job = connection.execute(
                "SELECT id, job_title, company, location, created_at, analyzed_at "
                "FROM jobs WHERE id = ?",
                (job_id,),
            ).fetchone()
            if job is None:
                raise JobNotFound(f"Job {job_id} was not found in the v2 development database.")

            application_columns = self._columns(connection, "applications")
            app_location = "location" if "location" in application_columns else "NULL"
            application = connection.execute(
                f"SELECT current_status, {app_location} AS location "
                "FROM applications WHERE job_id = ? ORDER BY id DESC LIMIT 1",
                (job_id,),
            ).fetchone()

            recommendation = connection.execute(
                "SELECT profile_id, context_hash, result_json, created_at "
                "FROM job_resume_recommendations WHERE job_id = ?",
                (job_id,),
            ).fetchone()
            if recommendation is None:
                raise RecommendationMissing(
                    "No saved CV recommendation exists for this job. Run the v1 review first."
                )

            try:
                result = json.loads(recommendation["result_json"])
            except (TypeError, json.JSONDecodeError) as error:
                raise RecommendationMissing("The saved recommendation cannot be read.") from error

            selected_profile_id = result.get("selected_profile_id")
            if selected_profile_id is None:
                raise RecommendedCvUnavailable(
                    "The saved review does not identify a recommended CV."
                )
            selected_profile_id = int(selected_profile_id)
            profile = connection.execute(
                "SELECT id, profile_name, resume_text, skills_json, target_domain, "
                "source_filename, source_type, updated_at "
                "FROM resume_profiles WHERE id = ?",
                (selected_profile_id,),
            ).fetchone()
            if profile is None:
                raise RecommendedCvUnavailable(
                    f"The saved recommended CV record {selected_profile_id} is unavailable."
                )

            skills = [
                dict(row)
                for row in connection.execute(
                    "SELECT raw_skill, specific_skill FROM job_skills WHERE job_id = ?",
                    (job_id,),
                ).fetchall()
            ]
            matched_terms, requested_terms = term_coverage(skills, profile["skills_json"])
            keyword_terms = [
                KeywordTerm.model_validate(item) for item in term_details(skills, profile["skills_json"])
            ]

            selected_review = self._selected_review(result, selected_profile_id)
            criteria = result.get("criteria_snapshot") or []
            required_ids = {
                str(item.get("id"))
                for item in criteria
                if item.get("kind") == "Required" and item.get("id") is not None
            }
            assessment_statuses = {
                str(item.get("criterion_id")): item.get("status")
                for item in (selected_review or {}).get("assessments") or []
            }
            demonstrated = sum(
                assessment_statuses.get(criterion_id) == "Demonstrated"
                for criterion_id in required_ids
            )
            evidence_available = bool(selected_review) and bool(required_ids)

            warnings: list[str] = []
            stale = False
            if int(recommendation["profile_id"]) != selected_profile_id:
                stale = True
                warnings.append(
                    "The recommendation record and saved review identify different CVs. "
                    "The explicitly selected CV from the saved review is shown."
                )
            if selected_review is None:
                stale = True
                warnings.append(
                    "The saved recommendation has no criterion review for its selected CV."
                )
            if selected_review and not selected_review.get("complete", False):
                stale = True
                warnings.append("The saved CV evidence review is incomplete.")

            checklist = connection.execute(
                "SELECT version, updated_at FROM job_cv_checklists WHERE job_id = ?",
                (job_id,),
            ).fetchone()
            if checklist and result.get("checklist_version") != checklist["version"]:
                stale = True
                warnings.append("The saved recommendation uses an older checklist version.")

            saved_at = _timestamp(recommendation["created_at"])
            source_updates = [
                _timestamp(job["analyzed_at"]),
                _timestamp(job["created_at"]),
                _timestamp(profile["updated_at"]),
                _timestamp(checklist["updated_at"]) if checklist else None,
            ]
            if saved_at and any(value and value > saved_at for value in source_updates):
                stale = True
                warnings.append("The job, checklist, or CV changed after this review was saved.")

            location = str(job["location"] or "").strip() or (
                str(application["location"] or "").strip() if application else ""
            )
            sections = [CvSection.model_validate(section) for section in parse_sections(profile["resume_text"])]

            return StudioSnapshot(
                state="stale" if stale else "ready",
                job=JobSummary(
                    id=int(job["id"]),
                    title=str(job["job_title"] or "Untitled role"),
                    company=str(job["company"] or "Unknown company"),
                    location=location or None,
                    application_status=(
                        str(application["current_status"] or "").strip() or None
                        if application
                        else None
                    ),
                ),
                recommended_cv=RecommendedCv(
                    id=selected_profile_id,
                    name=str(profile["profile_name"] or "Unnamed CV"),
                    target_domain=str(profile["target_domain"] or "").strip() or None,
                    source_type=str(profile["source_type"] or "").strip() or None,
                    source_filename=str(profile["source_filename"] or "").strip() or None,
                    explanation=str(result.get("reason") or "").strip()
                    or "The saved review did not include a recommendation explanation.",
                ),
                evidence_measure=Measure(
                    label="Required criteria demonstrated",
                    value=(round(demonstrated / len(required_ids) * 100) if evidence_available else None),
                    numerator=demonstrated if evidence_available else None,
                    denominator=len(required_ids) if evidence_available else None,
                    available=evidence_available,
                    note=(
                        "Saved criterion evidence; this is not a hiring prediction."
                        if evidence_available
                        else "Criterion evidence is unavailable in the saved review."
                    ),
                ),
                keyword_measure=Measure(
                    label="Skill coverage · term detection",
                    value=(round(matched_terms / requested_terms * 100) if requested_terms else None),
                    numerator=matched_terms if requested_terms else None,
                    denominator=requested_terms if requested_terms else None,
                    available=bool(requested_terms),
                    note="Deterministic term coverage; it does not demonstrate experience.",
                ),
                keyword_terms=keyword_terms,
                sections=sections,
                warnings=warnings,
                review_saved_at=str(recommendation["created_at"] or "").strip() or None,
            )
