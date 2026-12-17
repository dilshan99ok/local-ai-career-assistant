from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import Any

from .models import CvLibraryItem, CvSection, JobSummary, KeywordTerm, Measure, RecommendedCv, ResearchFinding, ResearchWorkspace, StudioSnapshot
from .studio_terms import compare_terms, requested_terms, sparse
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

    def list_cv_library(self) -> list[CvLibraryItem]:
        with closing(self._connect()) as connection:
            rows = connection.execute(
                "SELECT id, profile_name, target_domain, source_type, source_filename, updated_at, "
                "CASE WHEN source_file IS NOT NULL AND length(source_file) > 0 THEN 1 ELSE 0 END AS has_source_document "
                "FROM resume_profiles ORDER BY updated_at DESC, id DESC"
            ).fetchall()
        return [CvLibraryItem(
            id=int(row["id"]), name=str(row["profile_name"] or "Unnamed CV"),
            target_domain=str(row["target_domain"] or "").strip() or None,
            source_type=str(row["source_type"] or "").strip() or None,
            source_filename=str(row["source_filename"] or "").strip() or None,
            updated_at=str(row["updated_at"] or "").strip() or None,
            has_source_document=bool(row["has_source_document"]),
        ) for row in rows]

    def load_research(self, job_id: int) -> ResearchWorkspace:
        with closing(self._connect()) as connection:
            tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if "company_research" not in tables or "company_research_findings" not in tables:
                return ResearchWorkspace(job_id=job_id, findings=[])
            research_columns = {row[1] for row in connection.execute("PRAGMA table_info(company_research)")}
            findings_columns = {row[1] for row in connection.execute("PRAGMA table_info(company_research_findings)")}
            job_column = "job_id" if "job_id" in research_columns else "application_id"
            workspace = connection.execute(
                f"SELECT official_url, confirmed_at FROM company_research WHERE {job_column}=? ORDER BY updated_at DESC LIMIT 1",
                (job_id,),
            ).fetchone()
            rows = connection.execute(
                "SELECT id, category, status, proposed_use, approved_use, source_url, page_title, source_passage, retrieved_at "
                "FROM company_research_findings WHERE job_id=? ORDER BY id",
                (job_id,),
            ).fetchall()
        return ResearchWorkspace(
            job_id=job_id,
            official_url=(str(workspace["official_url"] or "").strip() or None) if workspace else None,
            confirmed_at=(str(workspace["confirmed_at"] or "").strip() or None) if workspace else None,
            findings=[ResearchFinding(
                id=int(row["id"]), category=str(row["category"] or "company"), status=str(row["status"] or "candidate"),
                proposed_use=str(row["proposed_use"] or ""), approved_use=str(row["approved_use"] or "").strip() or None,
                source_url=str(row["source_url"] or "").strip() or None, page_title=str(row["page_title"] or "").strip() or None,
                source_passage=str(row["source_passage"] or ""), retrieved_at=str(row["retrieved_at"] or "").strip() or None,
            ) for row in rows],
        )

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

    def _load_v2_recommendation_snapshot(
        self, connection: sqlite3.Connection, job: sqlite3.Row,
        application: sqlite3.Row | None, recommendation: sqlite3.Row,
    ) -> StudioSnapshot:
        result = json.loads(recommendation["result_json"])
        selected_id = result.get("selected_profile_id")
        if selected_id is None:
            raise RecommendationMissing("The V2 recommendation did not identify a CV.")
        profile = connection.execute(
            "SELECT id, profile_name, target_domain, source_filename, source_type, resume_text, skills_json "
            "FROM resume_profiles WHERE id=?", (int(selected_id),)
        ).fetchone()
        if profile is None:
            raise RecommendedCvUnavailable("The recommended source CV is unavailable.")
        candidates = result.get("candidates") or []
        selected = next((item for item in candidates if int(item.get("profile_id", -1)) == int(selected_id)), None)
        if selected is None:
            raise RecommendationMissing("The saved V2 recommendation is incomplete.")
        skills = [dict(row) for row in connection.execute(
            "SELECT raw_skill, specific_skill FROM job_skills WHERE job_id=?", (int(job["id"]),)
        ).fetchall()]
        description = connection.execute("SELECT raw_description FROM jobs WHERE id=?", (job["id"],)).fetchone()[0]
        terms, keywords = compare_terms(requested_terms(skills, description or ""), profile["resume_text"], profile["skills_json"])
        if sparse(len(terms), description or ""):
            keywords["value"] = None
        keyword_terms = [KeywordTerm.model_validate(item) for item in terms]
        from .job_analysis import JobAnalysisRepository
        checklist = JobAnalysisRepository(self.database_path).get(int(job["id"]))
        stale = bool(checklist.checklist_version and checklist.checklist_version != result.get("checklist_version"))
        evidence = selected["evidence"]
        return StudioSnapshot(
            state="stale" if stale else "ready",
            job=JobSummary(id=int(job["id"]), title=str(job["job_title"] or "Untitled role"), company=str(job["company"] or "Unknown company"), location=str(job["location"] or "").strip() or None, application_status=(str(application["current_status"] or "").strip() or None) if application else None),
            recommended_cv=RecommendedCv(id=int(profile["id"]), name=str(profile["profile_name"] or "Unnamed CV"), target_domain=str(profile["target_domain"] or "").strip() or None, source_type=str(profile["source_type"] or "").strip() or None, source_filename=str(profile["source_filename"] or "").strip() or None, explanation=str(result.get("reason") or "")),
            evidence_measure=Measure(label="Required criteria with CV evidence", value=evidence.get("value"), numerator=evidence.get("numerator"), denominator=evidence.get("denominator"), available=evidence.get("value") is not None and not stale, note="A criterion evidence review is needed for the current checklist."),
            keyword_measure=Measure(label="Skill coverage · term detection", value=keywords.get("value"), numerator=keywords.get("numerator"), denominator=keywords.get("denominator"), available=bool(keywords.get("denominator")), note="Deterministic term coverage; it does not demonstrate experience."),
            keyword_terms=keyword_terms,
            sections=[CvSection.model_validate(section) for section in parse_sections(profile["resume_text"] or "")],
            warnings=["Check the recommended CV against the current job requirements before applying edits."],
            review_saved_at=str(recommendation["updated_at"] or "").strip() or None,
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

            v2_recommendation = connection.execute(
                "SELECT result_json, updated_at FROM v2_cv_recommendations WHERE job_id=?",
                (job_id,),
            ).fetchone()
            if v2_recommendation is not None:
                return self._load_v2_recommendation_snapshot(connection, job, application, v2_recommendation)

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
