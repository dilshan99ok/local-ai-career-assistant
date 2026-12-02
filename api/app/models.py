from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class JobSummary(StrictModel):
    id: int
    title: str
    company: str
    location: str | None
    application_status: str | None


class RecommendedCv(StrictModel):
    id: int
    name: str
    target_domain: str | None
    source_type: str | None
    source_filename: str | None
    explanation: str


class Measure(StrictModel):
    label: str
    value: int | None
    numerator: int | None
    denominator: int | None
    available: bool
    note: str


class CvSectionItem(StrictModel):
    type: Literal["Detail", "Bullet", "Entry"]
    text: str
    edit_state: Literal["source", "pending", "accepted"] = "source"


class CvSection(StrictModel):
    name: str
    items: list[CvSectionItem]


class KeywordTerm(StrictModel):
    label: str
    state: Literal["matched", "missing"]


class TailoringSuggestion(StrictModel):
    id: str
    criterion_id: str | None
    section_name: str
    item_index: int
    original_text: str
    proposed_text: str
    current_text: str
    job_target: str
    reason: str
    evidence_text: str
    evidence_location: str
    clarification: str | None
    support_state: Literal["supported", "needs_input", "ambiguous"]
    action_state: Literal["pending", "accepted", "rejected"]
    export_state: Literal["ready", "unavailable", "unsupported"]
    export_reason: str
    review_required: bool
    review_note: str | None


class TailoringDraft(StrictModel):
    id: int
    job_id: int
    source_profile_id: int
    source_text_sha256: str
    suggestions: list[TailoringSuggestion]
    preview_sections: list[CvSection]
    download_available: bool
    download_message: str
    created_at: str
    updated_at: str


class SuggestionUpdate(StrictModel):
    action_state: Literal["pending", "accepted", "rejected"]
    edited_text: str | None = None


class StudioSnapshot(StrictModel):
    state: Literal["ready", "stale"]
    job: JobSummary
    recommended_cv: RecommendedCv
    evidence_measure: Measure
    keyword_measure: Measure
    keyword_terms: list[KeywordTerm]
    sections: list[CvSection]
    warnings: list[str]
    review_saved_at: str | None


class ApiError(StrictModel):
    code: str
    message: str
