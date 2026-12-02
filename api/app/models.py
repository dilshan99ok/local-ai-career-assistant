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


class CvSection(StrictModel):
    name: str
    items: list[CvSectionItem]


class StudioSnapshot(StrictModel):
    state: Literal["ready", "stale"]
    job: JobSummary
    recommended_cv: RecommendedCv
    evidence_measure: Measure
    keyword_measure: Measure
    sections: list[CvSection]
    warnings: list[str]
    review_saved_at: str | None


class ApiError(StrictModel):
    code: str
    message: str
