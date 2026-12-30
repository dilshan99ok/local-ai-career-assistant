from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import uuid
from collections import Counter
from contextlib import closing
from dataclasses import dataclass, replace
import httpx
from . import studio_rewrite, ai_usage, optimise
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .docx_export import (
    DocxExportError,
    apply_targets,
    inspect_target,
    manifest_json,
    sha256_bytes,
)
from .models import CvSection, TailoringDraft, TailoringSuggestion
from .tailoring_policy import (
    TailoringGenerationContext,
    build_generation_context,
    requirement_priority,
)
from .v1_compat import parse_sections
from .studio_terms import alignment, focused_profile, job_terms, profile_change, profile_evidence


class TailoringError(RuntimeError):
    code = "TAILORING_UNAVAILABLE"


class DraftNotFound(TailoringError):
    code = "DRAFT_NOT_FOUND"


class UnsafeEdit(TailoringError):
    code = "UNSAFE_EDIT"


@dataclass(frozen=True)
class SourceContext:
    job_id: int
    profile_id: int
    resume_text: str
    source_hash: str
    sections: list[dict]
    criteria: dict[str, dict[str, Any]]
    assessments: dict[str, dict[str, Any]]
    suggestions: list[dict[str, Any]]
    missing_terms: list[str]
    generation: TailoringGenerationContext
    source_file: bytes | None
    source_filename: str | None
    terms: set[str]
    answers: dict[str, str]
    ai_choice: str = ""
    optimised: tuple = ()
    reviewed_keys: frozenset[str] = frozenset()


FUNCTION_WORDS = {
    "a", "an", "and", "as", "at", "by", "for", "from", "in", "into", "of",
    "on", "or", "the", "through", "to", "using", "with", "within",
}

CLAIM_QUALIFIERS = {
    "assisted", "basic", "coursework", "intern", "internship", "lab", "occasionally",
    "part-time", "simulated", "simulation", "training",
}
MAX_SUGGESTIONS = 6
MAX_OPTIONAL_QUESTIONS = 2


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _normalized(text: object) -> str:
    return " ".join(str(text or "").split())


def _content_words(text: str) -> set[str]:
    tokens = (token.strip(".") for token in re.findall(r"[a-z0-9+#.]+", text.casefold()))
    return {token for token in tokens if len(token) > 1 and token not in FUNCTION_WORDS}


def _safe_edit(original: str, candidate: str) -> bool:
    candidate = _normalized(candidate)
    return bool(candidate) and _content_words(candidate) <= _content_words(original)


def _word_counts(text: str) -> Counter[str]:
    return Counter(re.findall(r"[a-z0-9+#.]+", text.casefold()))


def _meaningful_change(original: str, candidate: str) -> bool:
    """Reject identical, punctuation-only, case-only, and rearrangement-only edits."""
    original = _normalized(original)
    candidate = _normalized(candidate)
    return bool(candidate) and original != candidate and _word_counts(original) != _word_counts(candidate)


def _preserves_claim_boundaries(original: str, candidate: str) -> bool:
    original_words = _content_words(original)
    candidate_words = _content_words(candidate)
    return (original_words & CLAIM_QUALIFIERS) <= candidate_words


def _clarity_rewrite(original: str) -> str:
    """Apply small, general compressions that retain the source passage's factual boundary."""
    candidate = original
    if re.search(r",\s*including\s+", candidate, flags=re.IGNORECASE):
        candidate = re.sub(r",\s*including\s+", " — ", candidate, count=1, flags=re.IGNORECASE)
    elif re.search(r"\bto\s+simulate\s+real-world\s+", candidate, flags=re.IGNORECASE):
        candidate = re.sub(
            r"\bto\s+simulate\s+real-world\s+",
            "for ",
            candidate,
            count=1,
            flags=re.IGNORECASE,
        )
    elif re.search(r"\s+involving\s+", candidate, flags=re.IGNORECASE):
        candidate = re.sub(r"\s+involving\s+", " — ", candidate, count=1, flags=re.IGNORECASE)
    return _normalized(candidate) if candidate != original else ""


def _evidence_text(value: object) -> str:
    if isinstance(value, str):
        return _normalized(value)
    if isinstance(value, dict):
        for key in ("quote", "text", "passage", "evidence"):
            if isinstance(value.get(key), str):
                return _normalized(value[key])
    if isinstance(value, list):
        for item in value:
            text = _evidence_text(item)
            if text:
                return text
    return ""


class TailoringRepository:
    """Persist v2-only drafts while treating copied v1 source rows as immutable."""

    def __init__(self, database_path: Path, studio_settings=None):
        self.studio_settings = studio_settings
        self.database_path = database_path.expanduser().resolve(strict=True)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        return connection

    @staticmethod
    def _record_suggestion_history(
        connection: sqlite3.Connection,
        row: sqlite3.Row,
        event_type: str,
        explanation: str,
        timestamp: str,
    ) -> None:
        snapshot = dict(row)
        snapshot_json = json.dumps(snapshot, ensure_ascii=False, sort_keys=True)
        connection.execute(
            "INSERT OR IGNORE INTO v2_tailoring_suggestion_history("
            "suggestion_id, event_type, snapshot_sha256, snapshot_json, explanation, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                row["id"],
                event_type,
                _sha256(snapshot_json),
                snapshot_json,
                explanation,
                timestamp,
            ),
        )

    def _source_context(self, connection: sqlite3.Connection, job_id: int) -> SourceContext:
        job_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(jobs)").fetchall()
        }
        description_column = "raw_description" if "raw_description" in job_columns else "NULL"
        job = connection.execute(
            f"SELECT {description_column} AS raw_description FROM jobs WHERE id = ?",
            (job_id,),
        ).fetchone()
        if job is None:
            raise TailoringError("The saved job is unavailable for tailoring.")
        job_description = str(job["raw_description"] or "")
        recommendation = None
        tables = {row[0] for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )}
        for table in ("v2_cv_recommendations", "job_resume_recommendations"):
            if table in tables:
                recommendation = connection.execute(
                    f"SELECT result_json FROM {table} WHERE job_id=?", (job_id,)
                ).fetchone()
                if recommendation is not None:
                    break
        if recommendation is None:
            raise TailoringError("A saved CV recommendation is required before tailoring.")
        try:
            result = json.loads(recommendation["result_json"])
        except (TypeError, json.JSONDecodeError) as error:
            raise TailoringError("The saved CV recommendation cannot be read.") from error

        profile_id = result.get("selected_profile_id")
        if profile_id is None:
            raise TailoringError("The saved review does not identify a source CV.")
        profile_id = int(profile_id)
        profile = connection.execute(
            "SELECT resume_text, skills_json, source_file, source_filename "
            "FROM resume_profiles WHERE id = ?",
            (profile_id,),
        ).fetchone()
        if profile is None:
            raise TailoringError("The recommended source CV is unavailable.")
        resume_text = str(profile["resume_text"] or "")
        sections = parse_sections(resume_text)
        criteria = {
            str(item.get("id")): item
            for item in result.get("criteria_snapshot") or []
            if item.get("id") is not None
        }
        review = next(
            (
                item for item in result.get("cv_reviews") or []
                if int(item.get("profile_id") or -1) == profile_id
            ),
            {},
        )
        assessments = {
            str(item.get("criterion_id")): item
            for item in review.get("assessments") or []
            if item.get("criterion_id") is not None
        }

        known = {
            str(item.get("skill") or item.get("raw_skill") or "").casefold()
            for item in json.loads(profile["skills_json"] or "[]")
            if isinstance(item, dict)
        }
        requested = [
            str(row[0] or row[1] or "").strip()
            for row in connection.execute(
                "SELECT specific_skill, raw_skill FROM job_skills WHERE job_id = ?",
                (job_id,),
            ).fetchall()
        ]
        missing_terms = [term for term in requested if term and term.casefold() not in known]
        evidence_passages = [
            _evidence_text(item.get("evidence")) for item in assessments.values()
        ]
        generation = build_generation_context(
            job_description=job_description,
            cv_text=resume_text,
            criteria=criteria.values(),
            assessments=assessments.values(),
            evidence_passages=evidence_passages,
            job_terms=requested,
        )
        terms = job_terms(job_description, requested)
        answers = dict(connection.execute("SELECT term, context FROM v2_experience WHERE profile_id=?", (profile_id,))) if "v2_experience" in tables else {}
        return SourceContext(
            terms=terms, answers=answers,
            reviewed_keys=frozenset(r[0] for r in connection.execute(
                "SELECT s.criterion_id FROM v2_tailoring_suggestions s JOIN v2_tailoring_drafts d ON s.draft_id=d.id "
                "WHERE d.job_id=? AND d.source_profile_id=? AND d.source_text_sha256=? "
                "AND s.action_state != 'pending' AND s.criterion_id LIKE 'focus:%'",
                (job_id,profile_id,_sha256(resume_text)))) if "v2_tailoring_suggestions" in tables else frozenset(),
            optimised=tuple(tuple(r) for r in connection.execute(
                "SELECT s.section_name,s.item_index,s.proposed_text,s.criterion_id FROM v2_tailoring_suggestions s "
                "JOIN v2_tailoring_drafts d ON s.draft_id=d.id WHERE d.job_id=? AND d.source_profile_id=? "
                "AND d.source_text_sha256=? AND s.criterion_id LIKE 'focus:optimise:%' AND s.review_required=0 "
                "ORDER BY s.created_at", (job_id,profile_id,_sha256(resume_text)))) if "v2_tailoring_suggestions" in tables else (),
            ai_choice=next((r[0] for r in connection.execute(
                "SELECT s.criterion_id FROM v2_tailoring_suggestions s JOIN v2_tailoring_drafts d ON s.draft_id=d.id "
                "WHERE d.job_id=? AND d.source_profile_id=? AND d.source_text_sha256=? AND s.criterion_id LIKE 'focus:ai:%' "
                "ORDER BY s.created_at DESC LIMIT 1", (job_id, profile_id, _sha256(resume_text)))), "") if "v2_tailoring_suggestions" in tables else "",
            job_id=job_id,
            profile_id=profile_id,
            resume_text=resume_text,
            source_hash=_sha256(resume_text),
            sections=sections,
            criteria=criteria,
            assessments=assessments,
            suggestions=[item for item in result.get("suggestions") or [] if isinstance(item, dict)],
            missing_terms=missing_terms,
            generation=generation,
            source_file=bytes(profile["source_file"]) if profile["source_file"] else None,
            source_filename=str(profile["source_filename"] or "").strip() or None,
        )

    @staticmethod
    def _find_targets(context: SourceContext, evidence: str) -> list[tuple[str, int]]:
        target = _normalized(evidence)
        if not target:
            return []
        exact: list[tuple[str, int]] = []
        contained: list[tuple[str, int]] = []
        for section in context.sections:
            for index, item in enumerate(section["items"]):
                item_text = _normalized(item.get("text"))
                if item_text == target:
                    exact.append((section["name"], index))
                elif target in item_text:
                    contained.append((section["name"], index))
        return exact or contained

    @staticmethod
    def _target_text(context: SourceContext, target: tuple[str, int]) -> str:
        section_name, item_index = target
        section = next(item for item in context.sections if item["name"] == section_name)
        return _normalized(section["items"][item_index].get("text"))

    @staticmethod
    def _candidate_is_relevant(original: str, candidate: str, evidence: str, job_target: str) -> bool:
        required_terms = _content_words(evidence) & _content_words(job_target)
        return (
            _meaningful_change(original, candidate)
            and _safe_edit(original, candidate)
            and _preserves_claim_boundaries(original, candidate)
            and (not required_terms or bool(required_terms & _content_words(candidate)))
        )

    def _proposal_rows(self, context: SourceContext) -> list[dict[str, Any]]:
        ready: list[dict[str, Any]] = []
        optional: list[dict[str, Any]] = []
        used_ready_targets: set[tuple[str, int]] = set()
        saved_by_criterion = {
            str(item.get("criterion_id")): item
            for item in context.suggestions
            if item.get("criterion_id") is not None
        }
        status_rank = {"Demonstrated": 0, "Partially demonstrated": 1, "Not shown": 2}
        evidence_rank = {"direct": 0, "related_insufficient": 1}
        assessment_order = {
            criterion_id: index for index, criterion_id in enumerate(context.assessments)
        }
        ordered = sorted(
            context.assessments.items(),
            key=lambda item: (
                requirement_priority(context.criteria.get(item[0], {})),
                status_rank.get(str(item[1].get("status") or ""), 3),
                evidence_rank.get(str(item[1].get("evidence_state") or ""), 2),
                assessment_order[item[0]],
            ),
        )

        for criterion_id, assessment in ordered:
            assessment = context.assessments.get(criterion_id, {})
            criterion = context.criteria.get(criterion_id, {})
            evidence = _evidence_text(assessment.get("evidence"))
            matches = self._find_targets(context, evidence)
            saved = saved_by_criterion.get(criterion_id, {})
            job_target = _normalized(criterion.get("criterion")) or criterion_id or "Saved job requirement"
            saved_wording = _normalized(saved.get("suggested_wording"))
            clarification = _normalized(saved.get("clarify") or assessment.get("clarification")) or None
            if len(matches) > 1:
                proposed = saved_wording if self._candidate_is_relevant(
                    evidence, saved_wording, evidence, job_target
                ) else evidence
                optional.append(self._proposal_row(
                    context, criterion_id, "Ambiguous source target", -1, evidence, proposed,
                    job_target,
                    "The evidence passage appears more than once in the selected CV, so the exact edit "
                    "location cannot be chosen safely.",
                    evidence, clarification, "ambiguous",
                ))
                continue
            if not matches:
                continue
            section_name, item_index = matches[0]
            target = (section_name, item_index)
            original = self._target_text(context, target)
            proposed = saved_wording if self._candidate_is_relevant(
                original, saved_wording, evidence, job_target
            ) else _clarity_rewrite(original)
            if proposed and not self._candidate_is_relevant(original, proposed, evidence, job_target):
                proposed = ""
            assessment_status = str(assessment.get("status") or "")
            evidence_state = str(assessment.get("evidence_state") or "")
            limitation = _normalized(assessment.get("reason"))
            if proposed and target not in used_ready_targets:
                used_ready_targets.add(target)
                if assessment_status == "Demonstrated" and evidence_state == "direct":
                    reason = (
                        "Makes the verified CV evidence easier to scan while keeping the same duties, "
                        "tools, setting and level of responsibility."
                    )
                else:
                    reason = (
                        "Clarifies relevant evidence already present in the CV without claiming that it "
                        f"fully proves this requirement. The saved review still notes: {limitation}"
                    )
                ready.append(self._proposal_row(
                    context, criterion_id, section_name, item_index, original, proposed,
                    job_target, reason, evidence, clarification, "supported",
                ))
                continue

            if (
                clarification
                and evidence
                and evidence_state == "related_insufficient"
                and target not in used_ready_targets
                and all((row["section_name"], row["item_index"]) != target for row in optional)
            ):
                optional.append(self._proposal_row(
                    context, criterion_id, section_name, item_index, original, original,
                    job_target,
                    "The CV has related evidence, but changing its wording alone would risk implying "
                    f"experience the source does not establish. The saved review notes: {limitation}",
                    evidence, clarification, "needs_input",
                ))

        targeted = []
        profile_text = " ".join(item["text"] for section in context.sections if section["name"] == "Profile"
                                for item in section["items"])
        missing_in_profile = alignment(context.terms, profile_text)["missing"]
        source = profile_evidence(context.sections, set(missing_in_profile))
        for section in context.sections:
            name = section["name"]
            if name not in {"Profile", "Skills", "Experience", "Projects & Labs"}:
                continue
            if name == "Skills":
                additions = _skill_additions(section["items"], alignment(context.terms, context.resume_text)["missing"], context.answers)
            for index, item in enumerate(section["items"]):
                original = item["text"]
                if item["type"] == "Entry" or (name, index) in used_ready_targets:
                    continue
                change = (focused_profile if name == "Profile" else profile_change)(original, context.terms, context.generation.job_description)
                evidence = original
                ai = False
                if name == "Profile" and index == 0:
                    choices = studio_rewrite.options(original, context.terms, context.generation.job_description, context.resume_text)
                    if choices:
                        selected = next((c for c in choices if "focus:ai:" + _sha256(c[2]) == context.ai_choice), None)
                        ai = selected is not None
                        goal, _, wording = selected or choices[0]
                        change = (wording, goal)
                if not change and name == "Profile" and index == 0 and source and len(original) >= 80:
                    setting, term, evidence = source
                    change = (original.rstrip(".") + f". {setting} includes {term}.", term)
                if name == "Skills" and index in additions:
                    legacy = original.rstrip(".; ") + ". " + " ".join(additions[index])
                    wording = (legacy if "focus:" + _sha256(legacy) in context.reviewed_keys
                               else optimise.integrated(original, additions[index]))
                    change = (wording, "Confirmed skills")
                if not change:
                    continue
                proposed, term = change
                key = ("focus:ai:" if ai else "focus:") + _sha256(proposed)
                if key not in context.reviewed_keys and not optimise.substantive(original, proposed):
                    continue
                targeted.append(self._proposal_row(
                    context, key, name, index, original, proposed, f"AI focus: {term}" if ai else f"Highlight {term}",
                    "Review the career objective. Your experience stays unchanged." if name == "Profile" and original != proposed and "Seeking a role in " in proposed else
                    "Keep the context you confirmed for each skill." if term == "Confirmed skills" else
                    "Bring one existing skill into your profile and retain its source context." if evidence != original else
                    "Lead with a relevant sentence or clarify an existing abbreviation without changing your experience.",
                    evidence, None, "supported"))
                if evidence != original:
                    targeted[-1]["evidence_location"] = "Experience" if setting == "Work experience" else "Projects & Labs"
        if context.optimised:
            items = {r[:2]:r for r in self._optimisation_targets(context)}
            for name,index,text,key in context.optimised:
                target = items.get((name,index))
                if not target or not optimise.verified(context,target,text,key):
                    continue
                if key not in context.reviewed_keys:
                    if not optimise.substantive(target[2], text):
                        continue
                    if target[3] and text != optimise.integrated(target[2],target[3]):
                        continue
                for rows in (targeted,ready,optional):
                    rows[:] = [r for r in rows if (r["section_name"],r["item_index"]) != (name,index)]
                targeted.insert(0,self._proposal_row(context,key,name,index,target[2],text,
                    "Integrate confirmed skills" if target[3] else "AI · "+name,
                    "Check the wording against the source and your confirmations.",
                    target[2],None,"supported"))
        targeted.sort(key=lambda row: row["section_name"] != "Profile")
        ready = (targeted + ready)[:MAX_SUGGESTIONS + len(context.optimised)]
        remaining = max(0, MAX_SUGGESTIONS - len(ready))
        return ready + optional[:min(MAX_OPTIONAL_QUESTIONS, remaining)]

    @staticmethod
    def _proposal_row(
        context: SourceContext,
        criterion_id: str,
        section_name: str,
        item_index: int,
        original: str,
        proposed: str,
        job_target: str,
        reason: str,
        evidence: str,
        clarification: str | None,
        support_state: str,
    ) -> dict[str, Any]:
        row_id = str(uuid.uuid5(
            uuid.NAMESPACE_URL,
            f"{context.job_id}:{context.profile_id}:{context.source_hash}:{criterion_id}:{section_name}:{item_index}",
        ))
        return {
            "id": row_id,
            "criterion_id": criterion_id or None,
            "section_name": section_name,
            "item_index": item_index,
            "original_text": original,
            "original_sha256": _sha256(original),
            "proposed_text": proposed,
            "job_target": job_target,
            "reason": reason,
            "evidence_text": evidence,
            "evidence_location": section_name,
            "clarification": clarification,
            "support_state": support_state,
        }

    @staticmethod
    def _insert_generated_row(
        connection: sqlite3.Connection, draft_id: int, row: dict[str, Any], timestamp: str
    ) -> None:
        connection.execute(
            "INSERT INTO v2_tailoring_suggestions("
            "id, draft_id, criterion_id, section_name, item_index, original_text, original_sha256, "
            "proposed_text, job_target, reason, evidence_text, evidence_location, clarification, "
            "support_state, action_state, export_state, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', 'unavailable', ?, ?)",
            (row["id"], draft_id, row["criterion_id"], row["section_name"], row["item_index"],
             row["original_text"], row["original_sha256"], row["proposed_text"], row["job_target"],
             row["reason"], row["evidence_text"], row["evidence_location"], row["clarification"],
             row["support_state"], timestamp, timestamp),
        )

    def _reconcile_generated_rows(
        self, connection: sqlite3.Connection, draft_id: int, context: SourceContext
    ) -> None:
        expected = {row["id"]: row for row in self._proposal_rows(context)}
        current = {
            row["id"]: row
            for row in connection.execute(
                "SELECT * FROM v2_tailoring_suggestions WHERE draft_id = ?", (draft_id,)
            ).fetchall()
        }
        history_ids = {
            row[0]
            for row in connection.execute(
                "SELECT DISTINCT suggestion_id FROM v2_tailoring_suggestion_history "
                "WHERE suggestion_id IN (SELECT id FROM v2_tailoring_suggestions WHERE draft_id = ?)",
                (draft_id,),
            ).fetchall()
        }
        timestamp = _now()
        changed = False
        for suggestion_id, generated in expected.items():
            stored = current.get(suggestion_id)
            if stored is None:
                self._insert_generated_row(connection, draft_id, generated, timestamp)
                changed = True
                continue
            untouched = (
                stored["action_state"] == "pending"
                and not _normalized(stored["edited_text"])
                and suggestion_id not in history_ids
            )
            if not untouched:
                continue
            generated_values = (
                generated["criterion_id"], generated["section_name"], generated["item_index"],
                generated["original_text"], generated["original_sha256"], generated["proposed_text"],
                generated["job_target"], generated["reason"], generated["evidence_text"],
                generated["evidence_location"], generated["clarification"], generated["support_state"],
            )
            stored_values = (
                stored["criterion_id"], stored["section_name"], stored["item_index"],
                stored["original_text"], stored["original_sha256"], stored["proposed_text"],
                stored["job_target"], stored["reason"], stored["evidence_text"],
                stored["evidence_location"], stored["clarification"], stored["support_state"],
            )
            if generated_values == stored_values and not stored["review_required"] and not stored["review_note"]:
                continue
            connection.execute(
                "UPDATE v2_tailoring_suggestions SET criterion_id = ?, section_name = ?, item_index = ?, "
                "original_text = ?, original_sha256 = ?, proposed_text = ?, job_target = ?, reason = ?, "
                "evidence_text = ?, evidence_location = ?, clarification = ?, support_state = ?, "
                "export_state = 'unavailable', review_required = 0, review_note = NULL, updated_at = ? "
                "WHERE id = ? AND draft_id = ?",
                (generated["criterion_id"], generated["section_name"], generated["item_index"],
                 generated["original_text"], generated["original_sha256"], generated["proposed_text"],
                 generated["job_target"], generated["reason"], generated["evidence_text"],
                 generated["evidence_location"], generated["clarification"], generated["support_state"],
                 timestamp, suggestion_id, draft_id),
            )
            changed = True

        for suggestion_id, stored in current.items():
            if suggestion_id in expected or suggestion_id in history_ids:
                continue
            if stored["action_state"] == "pending" and not _normalized(stored["edited_text"]):
                connection.execute(
                    "DELETE FROM v2_tailoring_suggestions WHERE id = ? AND draft_id = ?",
                    (suggestion_id, draft_id),
                )
                changed = True
        if changed:
            connection.execute(
                "UPDATE v2_tailoring_drafts SET updated_at = ? WHERE id = ?", (timestamp, draft_id)
            )
            connection.commit()

    def create_draft(self, job_id: int) -> TailoringDraft:
        with closing(self._connect()) as connection:
            context = self._source_context(connection, job_id)
            existing = connection.execute(
                "SELECT id FROM v2_tailoring_drafts WHERE job_id = ? AND source_profile_id = ? "
                "AND source_text_sha256 = ?",
                (job_id, context.profile_id, context.source_hash),
            ).fetchone()
            if existing is None:
                timestamp = _now()
                cursor = connection.execute(
                    "INSERT INTO v2_tailoring_drafts(job_id, source_profile_id, source_text_sha256, created_at, updated_at) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (job_id, context.profile_id, context.source_hash, timestamp, timestamp),
                )
                draft_id = int(cursor.lastrowid)
                for row in self._proposal_rows(context):
                    self._insert_generated_row(connection, draft_id, row, timestamp)
                connection.commit()
            return self._load_current(connection, context)

    def get_draft(self, job_id: int) -> TailoringDraft:
        with closing(self._connect()) as connection:
            context = self._source_context(connection, job_id)
            return self._load_current(connection, context)

    def _repair_legacy_cosmetic_rows(
        self, connection: sqlite3.Connection, draft_id: int, context: SourceContext
    ) -> None:
        rows = connection.execute(
            "SELECT * FROM v2_tailoring_suggestions WHERE draft_id = ?",
            (draft_id,),
        ).fetchall()
        generated_rows = {item["id"]: item for item in self._proposal_rows(context)}
        changed = False
        for row in rows:
            generated_text = _normalized(row["proposed_text"])
            edited_text = _normalized(row["edited_text"])
            has_distinct_user_edit = bool(edited_text) and edited_text != generated_text
            if row["support_state"] != "supported" or (has_distinct_user_edit and not str(row["criterion_id"]).startswith("focus:")):
                continue
            generated = generated_rows.get(row["id"])
            meaningful = _meaningful_change(row["original_text"], row["proposed_text"])
            valid_generated = generated is not None and generated["support_state"] == "supported"
            if valid_generated and str(row["criterion_id"]).startswith("focus:") and generated["proposed_text"] == row["proposed_text"]:
                continue
            if valid_generated and meaningful and _safe_edit(row["original_text"], row["proposed_text"]):
                continue
            reason = (
                "The CV contains related wording, but the saved evidence review does not establish "
                "the requested level of experience or understanding. Rewording the term would not "
                "close that evidence gap."
                if not valid_generated
                else "The previous proposal was only cosmetic or rearranged the same words."
            )
            timestamp = _now()
            review_note = (
                f"Review required: {reason} The previous accepted/generated state was preserved "
                "in suggestion history."
            )
            self._record_suggestion_history(
                connection,
                row,
                "legacy_revalidation_reset",
                review_note,
                timestamp,
            )
            connection.execute(
                "UPDATE v2_tailoring_suggestions SET support_state = 'needs_input', "
                "action_state = 'pending', proposed_text = original_text, edited_text = NULL, reason = ?, "
                "export_state = 'unavailable', review_required = 1, review_note = ?, "
                "updated_at = ? WHERE id = ?",
                (reason, review_note, timestamp, row["id"]),
            )
            changed = True
        if changed:
            connection.commit()

    def _load_current(self, connection: sqlite3.Connection, context: SourceContext, *, verify_layout=False) -> TailoringDraft:
        draft = connection.execute(
            "SELECT * FROM v2_tailoring_drafts WHERE job_id = ? AND source_profile_id = ? "
            "AND source_text_sha256 = ?",
            (context.job_id, context.profile_id, context.source_hash),
        ).fetchone()
        if draft is None:
            raise DraftNotFound("No job-specific draft exists for this job and source CV.")
        self._reconcile_generated_rows(connection, int(draft["id"]), context)
        self._repair_legacy_cosmetic_rows(connection, int(draft["id"]), context)
        draft = connection.execute(
            "SELECT * FROM v2_tailoring_drafts WHERE id = ?", (draft["id"],)
        ).fetchone()
        rows = connection.execute(
            "SELECT * FROM v2_tailoring_suggestions WHERE draft_id = ?",
            (draft["id"],),
        ).fetchall()
        proposal_order = {
            item["id"]: index for index, item in enumerate(self._proposal_rows(context))
        }
        support_order = {"supported": 0, "needs_input": 1, "ambiguous": 2}
        rows = sorted(
            rows,
            key=lambda row: (
                support_order.get(row["support_state"], 3),
                proposal_order.get(row["id"], MAX_SUGGESTIONS + 1),
                row["created_at"],
                row["id"],
            ),
        )
        suggestions: list[TailoringSuggestion] = []
        targets = []
        for row in rows:
            if row["review_required"] and str(row["criterion_id"]).startswith("focus:") and row["id"] not in proposal_order:
                continue
            current_text = row["edited_text"] or row["proposed_text"]
            if row["support_state"] == "supported" and context.source_file:
                inspection = inspect_target(context.source_file, row["original_text"], current_text, allow_cross=True)
                if row["action_state"] == "accepted" and inspection.target:
                    targets.append(inspection.target)
                export_state = inspection.state
                export_reason = inspection.reason
            elif row["support_state"] == "ambiguous":
                export_state = "unsupported"
                export_reason = "The source passage is ambiguous and cannot be exported safely."
            else:
                export_state = "unavailable"
                export_reason = "No supported wording change is available for DOCX export."
            suggestions.append(TailoringSuggestion(
                id=row["id"], criterion_id=row["criterion_id"], section_name=row["section_name"],
                item_index=int(row["item_index"]), original_text=row["original_text"],
                proposed_text=row["proposed_text"], current_text=current_text,
                job_target=row["job_target"], reason=row["reason"], evidence_text=row["evidence_text"],
                evidence_location=row["evidence_location"], clarification=row["clarification"],
                support_state=row["support_state"], action_state=row["action_state"],
                export_state=export_state, export_reason=export_reason,
                review_required=bool(row["review_required"]), review_note=row["review_note"],
            ))
        sections = json.loads(json.dumps(context.sections))
        for suggestion in suggestions:
            if suggestion.item_index < 0:
                continue
            matching = next((item for item in sections if item["name"] == suggestion.section_name), None)
            if not matching or suggestion.item_index >= len(matching["items"]):
                continue
            item = matching["items"][suggestion.item_index]
            if _sha256(_normalized(item["text"])) != _sha256(_normalized(suggestion.original_text)):
                continue
            if suggestion.action_state == "accepted":
                item["text"] = suggestion.current_text
                item["edit_state"] = "accepted"
        accepted = [item for item in suggestions if item.action_state == "accepted"]
        pages = None
        can_check = bool(accepted) and len(targets)==len(accepted) and not any(s.review_required for s in accepted)
        if can_check:
            from . import layout
            try:
                candidate, _ = apply_targets(context.source_file, targets)
                pages = layout.verified(context.source_file, candidate)
                if verify_layout:
                    pages = layout.verify(context.source_file, candidate, [(t.original,t.approved) for t in targets])
                if pages:
                    for item in accepted:
                        item.export_state = "ready"
                        item.export_reason = f"Word layout verified across {pages} pages."
            except DocxExportError as error:
                if verify_layout:
                    raise UnsafeEdit(str(error)) from error
                can_check = False
                accepted[0].export_state = "unsupported"
                accepted[0].export_reason = str(error)
        elif verify_layout:
            raise UnsafeEdit("Review the approved passages before checking layout.")
        blocked = [item for item in accepted if item.export_state != "ready"]
        download_available = can_check and not blocked
        if not accepted:
            download_message = "Accept at least one supported DOCX edit to enable download."
        elif blocked:
            download_message = blocked[0].export_reason
        elif not can_check:
            download_message = "An approved passage requires review."
        elif pages:
            download_message = f"Word layout checked · {pages} pages. No changes outside the edited lines."
        else:
            download_message = (
                f"{len(accepted)} approved edit{'s' if len(accepted) != 1 else ''} can be applied "
                "to a protected copy of the source DOCX."
            )
        current = context.resume_text
        for edit in accepted:
            current = current.replace(edit.original_text, edit.current_text, 1)
        return TailoringDraft(
            layout_check=can_check and not pages, verified_pages=pages,
            optimisation={"reserve_usd": self._estimate_ai(context),
                          "ai_available": all(self.studio_settings.active()) if self.studio_settings else studio_rewrite.configured(),
                          "training": studio_rewrite.training(context.generation.job_description, context.terms),
                          "before": alignment(context.terms, context.resume_text, context.generation.job_description, include_objectives=True),
                          "after": alignment(context.terms, current, context.generation.job_description, include_objectives=True),
                          "answers": {t: v for t, v in context.answers.items() if t in context.terms}},
            id=int(draft["id"]), job_id=context.job_id, source_profile_id=context.profile_id,
            source_text_sha256=context.source_hash,
            suggestions=suggestions,
            preview_sections=[CvSection.model_validate(section) for section in sections],
            download_available=download_available,
            download_message=download_message,
            created_at=draft["created_at"], updated_at=draft["updated_at"],
        )

    def verify_layout(self, job_id):
        with closing(self._connect()) as connection:
            context = self._source_context(connection, job_id)
            self._load_current(connection, context, verify_layout=True)
        return self.get_draft(job_id)

    def update_suggestion(
        self, job_id: int, suggestion_id: str, action_state: str, edited_text: str | None
    ) -> TailoringDraft:
        with closing(self._connect()) as connection:
            context = self._source_context(connection, job_id)
            draft = connection.execute(
                "SELECT id FROM v2_tailoring_drafts WHERE job_id = ? AND source_profile_id = ? "
                "AND source_text_sha256 = ?",
                (job_id, context.profile_id, context.source_hash),
            ).fetchone()
            if draft is None:
                raise DraftNotFound("No current draft exists for this source CV.")
            suggestion = connection.execute(
                "SELECT * FROM v2_tailoring_suggestions WHERE id = ? AND draft_id = ?",
                (suggestion_id, draft["id"]),
            ).fetchone()
            if suggestion is None:
                raise DraftNotFound("The selected suggestion does not belong to this draft.")
            candidate = _normalized(edited_text) if edited_text is not None else None
            effective_text = candidate or suggestion["edited_text"] or suggestion["proposed_text"]
            focused = str(suggestion["criterion_id"]).startswith("focus:")
            optimised = str(suggestion["criterion_id"]).startswith("focus:optimise:")
            if optimised:
                target = next((r for r in self._optimisation_targets(context)
                               if r[:2] == (suggestion["section_name"], suggestion["item_index"])), None)
                if not target or not (optimise.verified(context,target,effective_text,suggestion["criterion_id"])
                                      or optimise.valid(context,target,effective_text)):
                    raise UnsafeEdit("Keep the source facts and the confirmed lab or workplace context.")
            if focused and not optimised and effective_text != suggestion["proposed_text"]:
                raise UnsafeEdit("Review the verified wording or skip this suggestion.")
            if action_state == "accepted":
                generated = {row["id"]: row for row in self._proposal_rows(context)}.get(suggestion_id)
                if (
                    suggestion["support_state"] != "supported"
                    or generated is None
                    or generated["support_state"] != "supported"
                ):
                    raise UnsafeEdit(
                        "This suggestion is not supported by a current, safely targeted CV passage."
                    )
                if focused and not optimised and effective_text != generated["proposed_text"]:
                    raise UnsafeEdit("This proposal changed. Reload the draft.")
                if not focused and not _meaningful_change(suggestion["original_text"], effective_text):
                    raise UnsafeEdit("Cosmetic, punctuation-only, and rearrangement-only edits cannot be accepted.")
            if not focused and candidate is not None and not _safe_edit(suggestion["original_text"], candidate):
                raise UnsafeEdit(
                    "The edited wording adds factual terms not present in the verified source passage."
                )
            if not focused and candidate is not None and not _preserves_claim_boundaries(
                suggestion["original_text"], candidate
            ):
                raise UnsafeEdit(
                    "The edited wording removes a source qualifier such as lab, simulated, assisted or basic."
                )
            timestamp = _now()
            self._record_suggestion_history(
                connection,
                suggestion,
                f"user_{action_state}",
                f"The user changed this suggestion to {action_state}.",
                timestamp,
            )
            connection.execute(
                "UPDATE v2_tailoring_suggestions SET action_state = ?, edited_text = ?, updated_at = ? "
                "WHERE id = ? AND draft_id = ?",
                (action_state, candidate, timestamp, suggestion_id, draft["id"]),
            )
            connection.execute(
                "UPDATE v2_tailoring_drafts SET updated_at = ? WHERE id = ?",
                (timestamp, draft["id"]),
            )
            connection.commit()
            return self._load_current(connection, self._source_context(connection, job_id))

    def _optimisation_targets(self, ctx):
        skills = next((s["items"] for s in ctx.sections if s["name"] == "Skills"), [])
        additions = _skill_additions(skills, alignment(ctx.terms,ctx.resume_text)["missing"], ctx.answers)
        return optimise.targets(ctx, additions)

    def _estimate_ai(self, ctx):
        model = self.studio_settings.active()[1] if self.studio_settings else None
        if model in ai_usage.RATES:
            return optimise.estimate(ctx,self._optimisation_targets(ctx),model)/ai_usage.UNITS

    def optimise_cv(self, job_id):
        with closing(self._connect()) as db:
            ctx = self._source_context(db,job_id)
            draft = self._load_current(db,ctx)
        locked = {(s.section_name,s.item_index) for s in draft.suggestions
                  if s.action_state != "pending" or (s.current_text != s.proposed_text and not
                      (s.criterion_id or "").startswith("focus:"))}
        items = [r for r in self._optimisation_targets(ctx) if r[:2] not in locked]
        if not items:
            raise UnsafeEdit("No eligible passages. Reopen a reviewed suggestion to include it.")
        try:
            changes = optimise.generate(ctx,items,self.studio_settings)
        except (ai_usage.BudgetError, optimise.NoChanges) as error:
            raise UnsafeEdit(str(error)) from None
        except (ValueError,TypeError,KeyError,AttributeError,httpx.HTTPError):
            raise UnsafeEdit("AI optimisation unavailable. Your draft is unchanged.") from None
        if not changes:
            raise UnsafeEdit("The proposed edits could not be verified against your CV. Your draft is unchanged.")
        with closing(self._connect()) as db:
            current = self._source_context(db,job_id)
            if current != ctx or self._load_current(db,current) != draft:
                raise UnsafeEdit("Draft changed. Reload before trying again.")
            rows = [r for r in ctx.optimised if r[:2] not in changes]
            for target in items:
                if text := changes.get(target[:2]):
                    key = (optimise.identity(ctx,text) if optimise.valid(ctx,target,text)
                           else optimise.reviewed_id(ctx,target,text))
                    rows.append((*target[:2],text,key))
            return self._load_current(db,replace(current,optimised=tuple(rows)))

    def rewrite(self, job_id: int) -> TailoringDraft:
        with closing(self._connect()) as db:
            context = self._source_context(db, job_id)
            draft = self._load_current(db, context)
            if any(s.section_name == "Profile" and s.action_state != "pending" for s in draft.suggestions):
                raise UnsafeEdit("Keep your reviewed profile or reopen the suggestion first.")
            original = next((item["text"] for section in context.sections if section["name"] == "Profile"
                             for item in section["items"][:1]), "")
            description = context.generation.job_description
            choices = studio_rewrite.options(original, context.terms, description, context.resume_text)
            if not choices:
                raise UnsafeEdit("No safe career objective to refine. Keep the current profile.")
        try:
            _, _, text = studio_rewrite.choose(choices, studio_rewrite.priorities(description, context.terms), self.studio_settings)
        except ai_usage.BudgetError as error:
            raise UnsafeEdit(str(error)) from None
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError, AttributeError):
            raise UnsafeEdit("AI selection unavailable. Your local suggestions are still available.") from None
        with closing(self._connect()) as db:
            current = self._source_context(db, job_id)
            if current != context or self._load_current(db, current) != draft:
                raise UnsafeEdit("The draft changed. Reload before trying again.")
            return self._load_current(db, replace(current, ai_choice="focus:ai:" + _sha256(text)))

    def answer(self, job_id: int, term: str, answer: str) -> TailoringDraft:
        with closing(self._connect()) as db, db:
            context = self._source_context(db, job_id)
            draft = self._load_current(db, context)
            if term not in draft.optimisation["before"]["missing"]:
                raise UnsafeEdit("Choose a missing job term.")
            if any(s.action_state == "accepted" and s.job_target in {"Highlight Confirmed skills", "Integrate confirmed skills"}
                   for s in draft.suggestions):
                raise UnsafeEdit("Reopen your confirmed skills edit before changing answers.")
            if answer == "forget":
                db.execute("DELETE FROM v2_experience WHERE profile_id=? AND term=?", (context.profile_id, term))
            else:
                db.execute("INSERT OR REPLACE INTO v2_experience VALUES(?,?,?)", (context.profile_id, term, answer))
            db.commit()
            return self._load_current(db, self._source_context(db, job_id))

    def document(self, job_id: int, version: int) -> bytes:
        with closing(self._connect()) as db:
            row = db.execute("SELECT document, digest FROM v2_job_documents WHERE job_id=? AND id=?",
                             (job_id, version)).fetchone()
            if not row or sha256_bytes(row[0]) != row[1]:
                raise DraftNotFound("Saved document unavailable.")
            return row[0]

    def export_draft(self, job_id: int) -> tuple[bytes, str, str]:
        with closing(self._connect()) as connection:
            context = self._source_context(connection, job_id)
            draft_model = self._load_current(connection, context)
            if not draft_model.download_available or not context.source_file:
                raise UnsafeEdit(draft_model.download_message)
            accepted = [
                item for item in draft_model.suggestions if item.action_state == "accepted"
            ]
            targets = []
            manifest_entries: list[dict[str, Any]] = []
            for suggestion in accepted:
                inspection = inspect_target(
                    context.source_file, suggestion.original_text, suggestion.current_text, allow_cross=True
                )
                if inspection.target is None or (inspection.state != "ready" and not draft_model.verified_pages):
                    raise UnsafeEdit(inspection.reason)
                targets.append(inspection.target)
                manifest_entries.append({
                    "suggestion_id": suggestion.id,
                    "criterion_id": suggestion.criterion_id,
                    "action_state": suggestion.action_state,
                    "source_location": {
                        "part_name": inspection.target.part_name,
                        "paragraph_index": inspection.target.paragraph_index,
                        "text_node_index": inspection.target.text_node_index,
                    },
                    "original_sha256": _sha256(suggestion.original_text),
                    "approved_sha256": _sha256(suggestion.current_text),
                })
            try:
                output, structural_manifest = apply_targets(context.source_file, targets)
            except DocxExportError as error:
                raise UnsafeEdit(str(error)) from error
            source_hash = sha256_bytes(context.source_file)
            from . import layout
            pages = layout.verified(context.source_file, output)
            if any(t.segments for t in targets) and not pages:
                raise UnsafeEdit("Check Word layout again before exporting.")
            output_hash = sha256_bytes(output)
            complete_manifest = {
                "verified_pages": pages,
                "job_id": context.job_id,
                "source_profile_id": context.profile_id,
                "source_text_sha256": context.source_hash,
                "source_blob_sha256": source_hash,
                "output_blob_sha256": output_hash,
                "approved_edits": manifest_entries,
                "structural_targets": structural_manifest,
                "changed_parts": ["word/document.xml"],
            }
            connection.execute(
                "INSERT INTO v2_tailoring_exports(draft_id, source_blob_sha256, "
                "output_blob_sha256, manifest_json, created_at) VALUES (?, ?, ?, ?, ?)",
                (draft_model.id, source_hash, output_hash, manifest_json(complete_manifest), _now()),
            )
            connection.execute(
                "INSERT INTO v2_job_documents(job_id,digest,document,created_at) VALUES(?,?,?,?) "
                "ON CONFLICT(job_id,digest) DO NOTHING", (job_id, output_hash, output, _now()))
            connection.commit()
            stem = Path(context.source_filename or "source-cv.docx").stem
            safe_stem = re.sub(r"[^A-Za-z0-9._ -]+", "", stem).strip() or "source-cv"
            filename = f"{safe_stem}-job-{job_id}-tailored.docx"
            return output, filename, output_hash

    def discard_draft(self, job_id: int) -> None:
        with closing(self._connect()) as connection:
            context = self._source_context(connection, job_id)
            connection.execute(
                "DELETE FROM v2_tailoring_drafts WHERE job_id = ? AND source_profile_id = ? "
                "AND source_text_sha256 = ?",
                (job_id, context.profile_id, context.source_hash),
            )
            connection.commit()


# Restrict automatic insertions to a compatible skills group. Unplaced
# confirmations remain available for manual editing.
def _skill_additions(items, missing, answers):
    groups = (
        (r"network|dns|dhcp|vpn|tcp/ip", r"network\w*|dns|dhcp|vpn|tcp/ip"),
        (r"technical support|customer service|desktop support|it support|ticketing|sla", r"end.user support|service desk|help desk|service management|desktop support"),
        (r"hardware|servers|it infrastructure|data cent(?:re|er) operations",
         r"hardware|servers?|infrastructure|systems|data cent(?:re|er)"),
        (r"aws|azure", r"cloud|aws|azure"),
    )
    additions = {}
    for term in missing:
        if answers.get(term) not in {"lab", "work"}:
            continue
        anchor = next((anchor for prefix, anchor in groups if re.match(prefix, term, re.I)), None)
        if not anchor:
            continue
        for i, item in enumerate(items):
            heading = item["text"].split(":", 1)[0]
            if item["type"] != "Entry" and re.search(r"\b(?:" + anchor + r")\b", heading, re.I):
                skill = studio_rewrite.display(term)
                setting = "Lab practice in" if answers[term] == "lab" else "Workplace experience with"
                additions.setdefault(i, {}).setdefault(setting, []).append(skill)
                break
    return {i: [f"{setting} {', '.join(skills)}." for setting, skills in groups.items()]
            for i, groups in additions.items()}
