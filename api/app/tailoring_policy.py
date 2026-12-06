from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterable, Mapping


POLICY_VERSION = "role-independent-v1"
POLICY_PATH = Path(__file__).with_name("prompts") / "tailoring_suggestions.md"


@dataclass(frozen=True)
class TailoringGenerationContext:
    """Complete, role-independent source material for one job/CV generation run."""

    policy_version: str
    shared_instructions: str
    job_description: str
    cv_text: str
    criteria: tuple[Mapping[str, Any], ...]
    assessments: tuple[Mapping[str, Any], ...]
    evidence_passages: tuple[str, ...]
    job_terms: tuple[str, ...]


@lru_cache(maxsize=1)
def shared_tailoring_instructions() -> str:
    return POLICY_PATH.read_text(encoding="utf-8").strip()


def build_generation_context(
    *,
    job_description: str,
    cv_text: str,
    criteria: Iterable[Mapping[str, Any]],
    assessments: Iterable[Mapping[str, Any]],
    evidence_passages: Iterable[str],
    job_terms: Iterable[str],
) -> TailoringGenerationContext:
    return TailoringGenerationContext(
        policy_version=POLICY_VERSION,
        shared_instructions=shared_tailoring_instructions(),
        job_description=job_description.strip(),
        cv_text=cv_text,
        criteria=tuple(criteria),
        assessments=tuple(assessments),
        evidence_passages=tuple(item for item in evidence_passages if item),
        job_terms=tuple(dict.fromkeys(item.strip() for item in job_terms if item.strip())),
    )


def requirement_priority(criterion: Mapping[str, Any]) -> int:
    """Rank the current job's own requirement type without inferring a job family."""
    kind = str(
        criterion.get("kind")
        or criterion.get("requirement_level")
        or criterion.get("priority")
        or ""
    ).casefold()
    if kind in {"mandatory", "must", "required", "essential"}:
        return 0
    if kind in {"preferred", "desirable", "optional", "nice to have", "nice-to-have"}:
        return 2
    return 1

