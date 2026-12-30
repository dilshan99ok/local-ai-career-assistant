from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator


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


class ExperienceAnswer(StrictModel):
    term: str
    context: Literal["work", "lab", "skip", "forget"]


class TailoringDraft(StrictModel):
    layout_check: bool = False
    verified_pages: int | None = None
    optimisation: dict | None = None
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


class JobListItem(StrictModel):
    id: int
    title: str
    company: str
    location: str | None
    application_status: str | None
    state_territory: str | None = None
    work_mode: str | None = None
    field: str | None = None
    field_source: Literal["auto", "user"] | None = None
    arrangement_source: Literal["auto", "user"] | None = None
    state_source: Literal["auto", "user"] | None = None
    arrangement_note: str | None = None
    state_conflict: bool = False
    date_added: str | None = None
    follow_up_date: str | None = None
    contact_name: str | None = None
    contact_role: str | None = None
    contact_email: str | None = None
    contact_phone: str | None = None
    fit: str | None = None


class JobListResponse(StrictModel):
    items: list[JobListItem]
    total: int


class CvLibraryItem(StrictModel):
    id: int
    name: str
    target_domain: str | None = None
    source_type: str | None = None
    source_filename: str | None = None
    updated_at: str | None = None
    has_source_document: bool

class CvPoolItem(StrictModel):
    category: str
    primary_cv: dict | None = None
    active_cv_count: int
    job_count: int

class CvDetail(CvLibraryItem):
    label: str
    category: str | None = None
    is_primary: bool = False
    status: str
    version: int
    original_file_name: str
    size_bytes: int
    parse_status: str
    section_counts: dict = {}
    best_match_job_count: int = 0
    versions: list[dict] = []
    jobs: list[dict] = []

class CvUpdate(StrictModel):
    label: str | None = None
    category: str | None = None
    is_primary: bool | None = None
    status: Literal["active", "archived"] | None = None

class CvPreview(StrictModel):
    sections: list[CvSection]
    hide_contact: bool


class ResearchFinding(StrictModel):
    id: int
    category: str
    status: str
    proposed_use: str
    approved_use: str | None = None
    source_url: str | None = None
    page_title: str | None = None
    source_passage: str
    retrieved_at: str | None = None


class ResearchWorkspace(StrictModel):
    job_id: int
    official_url: str | None = None
    confirmed_at: str | None = None
    findings: list[ResearchFinding]


class Application(StrictModel):
    id: int
    source_application_id: int | None = None
    job_id: int
    company: str
    job_title: str
    current_status: str
    date_applied: str | None = None
    follow_up_date: str | None = None
    follow_up_source: str | None = None
    reminder_state: Literal["active", "removed", "stopped"] | None = None
    contact_name: str | None = None
    contact_role: str | None = None
    contact_email: str | None = None
    contact_phone: str | None = None
    notes: str | None = None
    created_at: str
    updated_at: str


class ApplicationUpdate(StrictModel):
    current_status: str | None = None
    follow_up_date: str | None = None
    contact_name: str | None = None
    contact_role: str | None = None
    contact_email: str | None = None
    contact_phone: str | None = None
    notes: str | None = None

    @field_validator("follow_up_date")
    @classmethod
    def validate_follow_up_date(cls, value: str | None) -> str | None:
        if value is not None:
            from datetime import date
            try:
                date.fromisoformat(value)
            except ValueError as exc:
                raise ValueError("follow_up_date must be an ISO date (YYYY-MM-DD)") from exc
        return value


class DashboardAttention(StrictModel):
    job_id: int
    application_id: int
    job_title: str
    company: str
    status: str
    follow_up_date: str
    due_state: Literal["overdue", "today", "upcoming"]
    contact_name: str | None = None
    contact_email: str | None = None
    contact_phone: str | None = None


class DashboardSummary(StrictModel):
    counts: dict[str, int]
    pipeline: dict[str, int]
    by_field: dict[str, int]
    needs_attention: list[DashboardAttention]
    needs_attention_total: int


class ApplicationStatusEvent(StrictModel):
    id: int
    application_id: int
    status: str
    note: str
    changed_at: str


class FollowUpEvent(StrictModel):
    id: int
    application_id: int
    event_type: str
    expected_date: str | None = None
    scheduled_for: str | None = None
    created_at: str


class JobDetail(JobListItem):
    advertiser: dict | None = None
    tailored_versions: list[dict] = []
    work_mode: str | None
    source_url: str | None
    raw_description: str | None
    source: str | None = None
    follow_up_date: str | None = None
    contact_name: str | None = None
    contact_role: str | None = None
    contact_email: str | None = None
    contact_phone: str | None = None
    application_id: int | None = None
    has_application: bool = False
    default_cv: dict | None = None


class JobDetailUpdate(StrictModel):
    title: str | None = None
    company: str | None = None
    location: str | None = None
    work_mode: str | None = None
    state_territory: str | None = None
    field: str | None = None

    @field_validator("work_mode")
    @classmethod
    def validate_work_mode(cls, value: str | None) -> str | None:
        if value and value not in {"On-site", "Hybrid", "Remote", "Unknown"}:
            raise ValueError("work_mode must be On-site, Hybrid, Remote or Unknown")
        return value

    @field_validator("state_territory")
    @classmethod
    def validate_state_territory(cls, value: str | None) -> str | None:
        if value and value not in {"ACT", "NSW", "NT", "QLD", "SA", "TAS", "VIC", "WA", "Unknown"}:
            raise ValueError("state_territory must be an Australian state abbreviation or Unknown")
        return value

class DetectedJobDetail(StrictModel):
    current: str | None = None
    current_source: Literal["auto", "user"] | None = None
    proposed: str | None = None
    reason: str
    method: Literal["rules", "model"]
    confidence: Literal["high", "medium", "low"]
    will_change: bool
    would_overwrite_user_value: bool
    evidence: str | None = None
    state_storage: Literal["available", "unavailable"] | None = None
    status: Literal["change", "same", "none"] = "none"


class JobDetailsProposal(StrictModel):
    state_territory: DetectedJobDetail
    work_mode: DetectedJobDetail
    field: DetectedJobDetail
    location: DetectedJobDetail
    # Legacy flat values are retained for older callers during the transition.
    proposed_state_territory: str | None = None
    proposed_work_mode: str | None = None
    proposed_field: str | None = None


class ApplyDetectedDetails(StrictModel):
    fields: list[Literal["field", "work_mode", "state_territory", "location"]] = ["field", "work_mode", "state_territory"]
    overwrite_user_values: bool = False


class JobDetailsOptions(StrictModel):
    work_arrangements: list[str]
    fields: list[str]
    states: list[str]


class Criterion(StrictModel):
    id: str
    text: str
    summary: str | None = None
    summary_state: Literal["ready", "review"] = "review"
    strength: Literal["required", "preferred", "expected", "unclear"]
    source_quote: str
    passages: list[str] = []
    basis: str = ""
    details: list[str] = []
    source_match: Literal["matched", "review"] = "review"
    section_type: str | None = None
    requirement_type: Literal["responsibility", "requirement", "preference", "company", "other"] | None = None
    confidence: Literal["high", "medium", "low"] | None = None
    source_block_id: str | None = None
    ignored: bool = False


class JobLocation(StrictModel):
    city: str | None
    state_territory: str
    country: str
    arrangement: Literal["On-site", "Hybrid", "Remote", "Unclear"]
    source_quote: str


class WorkRightsFinding(StrictModel):
    category: Literal[
        "citizenship", "permanent_residency", "citizenship_or_permanent_residency",
        "general_work_rights", "sponsorship", "security_clearance", "no_requirement_stated",
    ]
    status: Literal["required", "preferred", "ambiguous", "not_stated"]
    source_quote: str


class JobAnalysis(StrictModel):
    job_id: int
    state: Literal["not_assessed", "ready"]
    source_hash: str
    criteria: list[Criterion]
    locations: list[JobLocation]
    work_arrangement: Literal["On-site", "Hybrid", "Remote", "Unclear"]
    work_rights: list[WorkRightsFinding]
    user_confirmed: bool
    analysed_at: str | None
    provenance: dict[str, str | int] = {}
    checklist_version: str = ""
    summary_refresh_required: bool = False


class JobAnalysisUpdate(StrictModel):
    criteria: list[Criterion] | None = None
    locations: list[JobLocation] | None = None
    work_arrangement: Literal["On-site", "Hybrid", "Remote", "Unclear"] | None = None
    work_rights: list[WorkRightsFinding] | None = None


class GatedPassageRequest(StrictModel):
    passage: str
    items: list[Criterion] = []


class GatedPassageProposal(StrictModel):
    job_id: int
    passage: str
    items: list[Criterion]
    saved: bool = False


class JobIntakeCreate(StrictModel):
    input_method: Literal["url", "text"]
    source_url: str | None = None
    source_text: str | None = None
    idempotency_key: str | None = None


class JobIntakeUpdate(StrictModel):
    input_method: Literal["url", "text"] | None = None
    source_url: str | None = None
    source_text: str | None = None
    title: str | None = None
    company: str | None = None
    location: str | None = None
    work_mode: str | None = None
    field: str | None = None
    state_territory: str | None = None
    raw_description: str | None = None
    description_reviewed: bool | None = None
    contact_name: str | None = None
    contact_role: str | None = None
    contact_email: str | None = None
    contact_phone: str | None = None


class JobIntake(StrictModel):
    id: int
    input_method: Literal["url", "text"]
    source_url: str | None
    source_text: str | None
    fetch_state: Literal["pending", "succeeded", "failed", "not_needed", "fallback"]
    analysis_state: Literal["pending", "ready", "failed"]
    failure_code: str | None
    failure_message: str | None
    title: str
    company: str
    company_source: Literal["label", "about", "at", "none"] = "none"
    title_source: Literal["header", "label", "none"] = "none"
    location_source: Literal["header", "label", "none"] = "none"
    location: str
    raw_location: str = ""
    work_mode: str
    work_mode_source: str = ""
    work_mode_evidence: str = ""
    field: str = ""
    state_territory: str = ""
    raw_description: str
    description_quality: Literal["clean", "needs_review", "raw"] = "raw"
    description_reviewed: bool = False
    eligibility: list[WorkRightsFinding] = []
    contact_name: str = ""
    contact_role: str = ""
    contact_email: str = ""
    contact_phone: str = ""
    confirmed_job_id: int | None
    created_at: str
    updated_at: str


class DescriptionCorrection(StrictModel):
    job_id: int
    original_text: str
    candidate_text: str
    accepted: bool = False


class JobConfirmation(StrictModel):
    job_id: int
