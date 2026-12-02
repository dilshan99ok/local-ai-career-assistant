from __future__ import annotations

import hashlib
import json
import re
import sqlite3
import uuid
from collections import Counter
from contextlib import closing
from dataclasses import dataclass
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
from .v1_compat import parse_sections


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
    source_file: bytes | None
    source_filename: str | None


FUNCTION_WORDS = {
    "a", "an", "and", "as", "at", "by", "for", "from", "in", "into", "of",
    "on", "or", "the", "through", "to", "using", "with", "within",
}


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

    def __init__(self, database_path: Path):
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
        recommendation = connection.execute(
            "SELECT result_json FROM job_resume_recommendations WHERE job_id = ?",
            (job_id,),
        ).fetchone()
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
        return SourceContext(
            job_id=job_id,
            profile_id=profile_id,
            resume_text=resume_text,
            source_hash=_sha256(resume_text),
            sections=sections,
            criteria=criteria,
            assessments=assessments,
            suggestions=[item for item in result.get("suggestions") or [] if isinstance(item, dict)],
            missing_terms=missing_terms,
            source_file=bytes(profile["source_file"]) if profile["source_file"] else None,
            source_filename=str(profile["source_filename"] or "").strip() or None,
        )

    @staticmethod
    def _find_targets(context: SourceContext, evidence: str) -> list[tuple[str, int]]:
        target = _normalized(evidence)
        if not target:
            return []
        matches: list[tuple[str, int]] = []
        for section in context.sections:
            for index, item in enumerate(section["items"]):
                if _normalized(item.get("text")) == target:
                    matches.append((section["name"], index))
        return matches

    def _proposal_rows(self, context: SourceContext) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        used_targets: set[tuple[str, int]] = set()
        for saved in context.suggestions:
            criterion_id = str(saved.get("criterion_id") or "")
            assessment = context.assessments.get(criterion_id, {})
            criterion = context.criteria.get(criterion_id, {})
            evidence = _evidence_text(assessment.get("evidence"))
            matches = self._find_targets(context, evidence)
            section_name = str(saved.get("edit_section") or "Location not verified")
            item_index = -1
            support_state = "needs_input"
            original = evidence or "No supporting passage located in the selected CV."
            proposed = _normalized(saved.get("suggested_wording")) or original
            assessment_status = str(assessment.get("status") or "")
            evidence_state = str(assessment.get("evidence_state") or "")
            limitation = _normalized(assessment.get("reason"))
            clarification = _normalized(saved.get("clarify") or assessment.get("clarification")) or None

            if len(matches) == 1:
                section_name, item_index = matches[0]
                if (section_name, item_index) in used_targets:
                    continue
                used_targets.add((section_name, item_index))
                if (
                    assessment_status == "Demonstrated"
                    and evidence_state == "direct"
                    and _meaningful_change(original, proposed)
                    and _safe_edit(original, proposed)
                ):
                    support_state = "supported"
                else:
                    proposed = original
                    if assessment_status != "Demonstrated":
                        limitation = (
                            "The CV contains related wording, but the saved evidence review does not "
                            "establish the requested level of experience or understanding. Rewording "
                            "the existing term would not close that evidence gap."
                        )
                    elif not _meaningful_change(original, _normalized(saved.get("suggested_wording"))):
                        limitation = (
                            "The saved wording is identical, cosmetic, or only rearranges the same words, "
                            "so it is not a useful CV improvement."
                        )
            elif len(matches) > 1:
                support_state = "ambiguous"

            row_id = str(uuid.uuid5(
                uuid.NAMESPACE_URL,
                f"{context.job_id}:{context.profile_id}:{context.source_hash}:{criterion_id}:{section_name}:{item_index}",
            ))
            rows.append({
                "id": row_id,
                "criterion_id": criterion_id or None,
                "section_name": section_name,
                "item_index": item_index,
                "original_text": original,
                "original_sha256": _sha256(original),
                "proposed_text": proposed,
                "job_target": _normalized(criterion.get("criterion")) or criterion_id or "Saved job requirement",
                "reason": limitation or "Clarifies wording already supported by the selected CV.",
                "evidence_text": evidence or "No verified evidence passage is available.",
                "evidence_location": section_name,
                "clarification": clarification,
                "support_state": support_state,
            })
            if len(rows) >= 3:
                break

        if not rows:
            for term in context.missing_terms[:2]:
                row_id = str(uuid.uuid5(
                    uuid.NAMESPACE_URL,
                    f"{context.job_id}:{context.profile_id}:{context.source_hash}:missing:{term.casefold()}",
                ))
                rows.append({
                    "id": row_id,
                    "criterion_id": None,
                    "section_name": "Needs your input",
                    "item_index": -1,
                    "original_text": "No supporting passage located in the selected CV.",
                    "original_sha256": _sha256("No supporting passage located in the selected CV."),
                    "proposed_text": "No wording is proposed until relevant experience is confirmed.",
                    "job_target": term,
                    "reason": "The term is absent from the selected CV and cannot be added as a claim without evidence.",
                    "evidence_text": "No verified evidence passage is available.",
                    "evidence_location": "Not evidenced",
                    "clarification": f"What work, study, project or lab experience do you have with {term}?",
                    "support_state": "needs_input",
                })
        return rows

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
        changed = False
        for row in rows:
            generated_text = _normalized(row["proposed_text"])
            edited_text = _normalized(row["edited_text"])
            has_distinct_user_edit = bool(edited_text) and edited_text != generated_text
            if row["support_state"] != "supported" or has_distinct_user_edit:
                continue
            assessment = context.assessments.get(str(row["criterion_id"] or ""), {})
            demonstrated = str(assessment.get("status") or "") == "Demonstrated"
            direct = str(assessment.get("evidence_state") or "") == "direct"
            meaningful = _meaningful_change(row["original_text"], row["proposed_text"])
            if demonstrated and direct and meaningful:
                continue
            reason = (
                "The CV contains related wording, but the saved evidence review does not establish "
                "the requested level of experience or understanding. Rewording the term would not "
                "close that evidence gap."
                if not demonstrated or not direct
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

    def _load_current(self, connection: sqlite3.Connection, context: SourceContext) -> TailoringDraft:
        draft = connection.execute(
            "SELECT * FROM v2_tailoring_drafts WHERE job_id = ? AND source_profile_id = ? "
            "AND source_text_sha256 = ?",
            (context.job_id, context.profile_id, context.source_hash),
        ).fetchone()
        if draft is None:
            raise DraftNotFound("No job-specific draft exists for this job and source CV.")
        self._repair_legacy_cosmetic_rows(connection, int(draft["id"]), context)
        rows = connection.execute(
            "SELECT * FROM v2_tailoring_suggestions WHERE draft_id = ? "
            "ORDER BY CASE support_state WHEN 'supported' THEN 0 WHEN 'needs_input' THEN 1 ELSE 2 END, created_at, id",
            (draft["id"],),
        ).fetchall()
        suggestions: list[TailoringSuggestion] = []
        for row in rows:
            current_text = row["edited_text"] or row["proposed_text"]
            if row["support_state"] == "supported" and context.source_file:
                inspection = inspect_target(context.source_file, row["original_text"], current_text)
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
            elif suggestion.action_state == "pending" and suggestion.support_state == "supported":
                item["text"] = suggestion.current_text
                item["edit_state"] = "pending"
        accepted = [item for item in suggestions if item.action_state == "accepted"]
        blocked = [item for item in accepted if item.export_state != "ready"]
        download_available = bool(accepted) and not blocked
        if not accepted:
            download_message = "Accept at least one supported DOCX edit to enable download."
        elif blocked:
            download_message = blocked[0].export_reason
        else:
            download_message = (
                f"{len(accepted)} approved edit{'s' if len(accepted) != 1 else ''} can be applied "
                "to a protected copy of the source DOCX."
            )
        return TailoringDraft(
            id=int(draft["id"]), job_id=context.job_id, source_profile_id=context.profile_id,
            source_text_sha256=context.source_hash,
            suggestions=suggestions,
            preview_sections=[CvSection.model_validate(section) for section in sections],
            download_available=download_available,
            download_message=download_message,
            created_at=draft["created_at"], updated_at=draft["updated_at"],
        )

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
            if action_state == "accepted":
                assessment = context.assessments.get(str(suggestion["criterion_id"] or ""), {})
                if (
                    suggestion["support_state"] != "supported"
                    or str(assessment.get("status") or "") != "Demonstrated"
                    or str(assessment.get("evidence_state") or "") != "direct"
                ):
                    raise UnsafeEdit(
                        "This suggestion does not have direct evidence for the requested level and cannot be accepted."
                    )
                if not _meaningful_change(suggestion["original_text"], effective_text):
                    raise UnsafeEdit("Cosmetic, punctuation-only, and rearrangement-only edits cannot be accepted.")
            if candidate is not None and not _safe_edit(suggestion["original_text"], candidate):
                raise UnsafeEdit(
                    "The edited wording adds factual terms not present in the verified source passage."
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
            return self._load_current(connection, context)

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
                    context.source_file, suggestion.original_text, suggestion.current_text
                )
                if inspection.state != "ready" or inspection.target is None:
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
            output_hash = sha256_bytes(output)
            complete_manifest = {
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
