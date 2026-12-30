from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

from .job_analysis import JobAnalysisRepository
from .studio_terms import compare_terms, requested_terms


_STOP_WORDS = {
    "about", "ability", "and", "are", "being", "for", "from", "have", "into",
    "must", "our", "that", "the", "their", "this", "with", "will", "work",
}


def _tokens(value: object) -> set[str]:
    return {
        token for token in re.findall(r"[a-z0-9][a-z0-9+#.-]{2,}", str(value or "").casefold())
        if token not in _STOP_WORDS
    }


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class RecommendationRepository:
    """V2-owned, deterministic CV ranking over the copied source records."""

    def __init__(self, database_path: Path):
        self.database_path = database_path.expanduser().resolve(strict=True)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        return connection

    def recommend(self, job_id: int, *, force: bool = False, preview=False, choice=None) -> dict:
        with closing(self._connect()) as connection:
            if choice is not None:
                connection.execute("BEGIN IMMEDIATE")
            job = connection.execute(
                "SELECT id, job_title, company, location, raw_description, analyzed_at, field FROM jobs WHERE id=?",
                (job_id,),
            ).fetchone()
            if job is None:
                raise ValueError("The saved job is unavailable.")
            analysis = connection.execute(
                "SELECT analysis_json FROM v2_job_analysis WHERE job_id=?", (job_id,)
            ).fetchone()
            analysis_data = json.loads(analysis["analysis_json"]) if analysis else {}
            skills = [dict(row) for row in connection.execute(
                "SELECT raw_skill, specific_skill FROM job_skills WHERE job_id=?", (job_id,)
            ).fetchall()]
            profiles = connection.execute(
                "SELECT p.id, p.profile_name, p.target_domain, p.resume_text, p.skills_json, p.updated_at, pool.category, pool.is_primary, pool.label, pool.id AS cv_id, pool.parse_status "
                "FROM resume_profiles p LEFT JOIN v2_cv_pool pool ON pool.profile_id=p.id "
                "WHERE COALESCE(pool.status, 'active')='active' ORDER BY p.profile_name, p.id"
            ).fetchall()
            if not profiles:
                return {"state": "unavailable", "reason": "No source CVs are available in the CV pool."}

            job_text = str(job["raw_description"] or "")
            source_hash = hashlib.sha256(job_text.encode("utf-8")).hexdigest()
            effective = JobAnalysisRepository(self.database_path).get(job_id) if analysis else None
            if effective:
                analysis_data = effective.model_dump()
            criteria = analysis_data.get("criteria") or []
            required = [item for item in criteria if item.get("strength") == "required"]
            requested = requested_terms(skills, job_text)
            rows = []
            for profile in profiles:
                resume_text = str(profile["resume_text"] or "")
                resume_tokens = _tokens(resume_text)
                terms, keywords = compare_terms(requested, resume_text, profile["skills_json"])
                demonstrated = 0
                for criterion in required:
                    criterion_tokens = _tokens(criterion.get("text") or criterion.get("summary"))
                    overlap = criterion_tokens & resume_tokens
                    if len(overlap) >= 2 or (len(criterion_tokens) == 1 and overlap):
                        demonstrated += 1
                evidence_denominator = len(required)
                # Lexical overlap can rank candidates, but cannot certify any criterion.
                domain = str(profile["target_domain"] or "").strip()
                rows.append({
                    "profile_id": int(profile["id"]),
                    "cv_id": profile["cv_id"], "label": profile["label"],
                    "available": bool(resume_text.strip()) and profile["parse_status"] != "needs_attention",
                    "missing": [t["label"] for t in terms if t["state"] == "missing"],
                    "name": str(profile["profile_name"] or "Unnamed CV"),
                    "target_domain": domain or None,
                    "ranking_overlap": demonstrated,
                    "evidence": {"value": None, "numerator": None, "denominator": evidence_denominator},
                    "keywords": keywords,
                    "category_primary": bool(job["field"] and profile["category"] == job["field"] and profile["is_primary"]),
                    "domain_match": bool(domain and domain.casefold() in job_text.casefold()),
                })
            rows.sort(key=lambda item: (
                item["category_primary"], item["ranking_overlap"], item["keywords"]["numerator"], int(item["domain_match"]),
                item["name"].casefold(), item["profile_id"],
            ), reverse=True)
            if preview:
                return {"candidates": rows, "suggested": next((r["profile_id"] for r in rows if r["available"]), None)}
            selected = rows[0] if choice is None else next(
                (r for r in rows if r["profile_id"] == choice and r["available"]), None)
            if selected is None:
                raise ValueError("Choose an active, readable CV.")
            selected_content_hash = connection.execute("SELECT content_hash FROM v2_cv_pool WHERE profile_id=? ORDER BY version DESC LIMIT 1", (selected["profile_id"],)).fetchone()
            result = {
                "state": "ready",
                "selected_profile_id": selected["profile_id"],
                "reason": "Primary CV for this job’s category." if selected["category_primary"] else "Selected because it has the strongest available combination of criterion wording overlap and job-term coverage in the CV pool.",
                "candidates": rows,
                "source_hash": source_hash,
                "checklist_version": effective.checklist_version if effective else None,
            }
            if choice is not None:
                result["reason"] = "You chose this CV for this job."
            timestamp = _now()
            if choice is not None or force or connection.execute("SELECT 1 FROM v2_cv_recommendations WHERE job_id=?", (job_id,)).fetchone() is None:
                connection.execute("INSERT INTO v2_recommendation_history(job_id,result_json) SELECT job_id,result_json FROM v2_cv_recommendations WHERE job_id=?", (job_id,))
                connection.execute(
                    "INSERT INTO v2_cv_recommendations(job_id,selected_profile_id,selected_content_hash,source_hash,result_json,created_at,updated_at) "
                    "VALUES(?,?,?,?,?,?,?) ON CONFLICT(job_id) DO UPDATE SET selected_profile_id=excluded.selected_profile_id, "
                    "selected_content_hash=excluded.selected_content_hash,source_hash=excluded.source_hash,result_json=excluded.result_json,updated_at=excluded.updated_at",
                    (job_id, selected["profile_id"], selected_content_hash[0] if selected_content_hash else None, source_hash, json.dumps(result), timestamp, timestamp),
                )
                connection.commit()
            return result

    def ensure_for_job(self, job_id: int) -> dict:
        with closing(self._connect()) as connection:
            row = connection.execute("SELECT result_json FROM v2_cv_recommendations WHERE job_id=?", (job_id,)).fetchone()
        if row:
            return json.loads(row["result_json"])
        return self.recommend(job_id)

    def rerun(self, job_id: int) -> dict:
        return self.recommend(job_id, force=True)
