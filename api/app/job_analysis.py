from __future__ import annotations

import hashlib
import json
import re
import os
import logging
import httpx
import sqlite3
import unicodedata
from difflib import SequenceMatcher
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import checklist_provider, ai_usage
from .models import (
    Criterion,
    JobAnalysis,
    JobAnalysisUpdate,
    JobLocation,
    WorkRightsFinding,
)


class JobAnalysisError(RuntimeError):
    code = "ANALYSIS_UNAVAILABLE"


class AnalysisJobNotFound(JobAnalysisError):
    code = "JOB_NOT_FOUND"


class _ClosingConnection(sqlite3.Connection):
    def __exit__(self, exc_type, exc_value, traceback):
        try:
            return super().__exit__(exc_type, exc_value, traceback)
        finally:
            self.close()


STATES = {
    "australian capital territory": "ACT", "act": "ACT", "new south wales": "NSW", "nsw": "NSW",
    "northern territory": "NT", "nt": "NT", "queensland": "QLD", "qld": "QLD",
    "south australia": "SA", "sa": "SA", "tasmania": "TAS", "tas": "TAS",
    "victoria": "VIC", "vic": "VIC", "western australia": "WA", "wa": "WA",
}
_STATE_RE = re.compile(r"\b(?:ACT|NSW|NT|QLD|SA|TAS|VIC|WA|Australian Capital Territory|New South Wales|Northern Territory|Queensland|South Australia|Tasmania|Victoria|Western Australia)\b", re.I)
_SPLIT_RE = re.compile(r"\s*(?:\bor\b|/|;|\||\n)\s*", re.I)
_BULLET_RE = re.compile(r"^(?:[-*•▪‣]|\d+[.)])\s+")
_REQUIREMENT_WORDS = re.compile(r"\b(?:must|required|essential|experience|knowledge|proficien(?:t|cy)|ability|skilled|qualification|certification|degree|responsible for|you will)\b", re.I)
_PREFERRED_WORDS = re.compile(r"\b(?:preferred|desirable|nice to have|advantage(?:ous)?|highly regarded|ideally|bonus|would be beneficial)\b", re.I)
_REQUIRED_WORDS = re.compile(r"\b(?:must|required|essential|mandatory|need to)\b", re.I)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _clean(value: str) -> str:
    return " ".join(value.split()).strip(" -•")


def _criterion_summary(value: str) -> str:
    summary = _clean(value).rstrip(".")
    # Remove boilerplate only. Alternatives, qualifiers and substantive terms
    # remain; requirement strength is carried separately by the badge.
    summary = re.sub(r"^(?:must|required to|you will be responsible for)\s+", "", summary, flags=re.I)
    summary = re.sub(r"^(?:a demonstrated ability to|the ability to)\s+", "Ability to ", summary, flags=re.I)
    # Classification is rendered by the badge, so remove only the trailing
    # classification boilerplate from the summary itself before reordering
    # experience/knowledge lead-ins.
    summary = re.sub(r"\s+(?:is|are|will be|would be)?\s*(?:required|essential|mandatory|preferred|desirable|advantageous)$", "", summary, flags=re.I)
    # Keep the substantive object while removing repetitive requirement
    # lead-ins. These are deliberately role-independent; they work for
    # experience, knowledge, qualifications, tools, duties and domains.
    summary = re.sub(r"^experience\s+(?:with|in)\s+(.+)$", r"\1 experience", summary, flags=re.I)
    summary = re.sub(r"^experience supporting\s+", "Support experience: ", summary, flags=re.I)
    summary = re.sub(r"^knowledge\s+of\s+(.+)$", r"\1 knowledge", summary, flags=re.I)
    summary = re.sub(r"^familiarity\s+with\s+(.+)$", r"\1 familiarity", summary, flags=re.I)
    summary = re.sub(r"^proficiency\s+in\s+(.+)$", r"\1 proficiency", summary, flags=re.I)
    summary = re.sub(r"\s+(?:(?:is|are|will be)\s+)?highly regarded$", "", summary, flags=re.I)

    summary = re.sub(r"^a relevant\s+", "Relevant ", summary, flags=re.I)
    summary = _clean(summary)
    if not summary:
        return ""
    return summary[:1].upper() + summary[1:] + "."


def canonical_state(value: str) -> str:
    return STATES.get(value.strip().casefold(), "" if value.strip().casefold() in {"unknown", "not specified"} else value)


def _quote_lines(description: str) -> list[str]:
    lines = [_clean(line) for line in description.splitlines() if _clean(line)]
    if len(lines) == 1 and len(lines[0]) > 240:
        # Some platform extractors flatten visible text into one paragraph.
        # Recover sentence-level evidence for analysis without changing the
        # saved job description or its provenance.
        heading_count = len(re.findall(r"\b(?:what you'll do|what you['’]ll bring|why join us|responsibilities|requirements|benefits|about us)\b", lines[0], re.I))
        if heading_count >= 2:
            return lines
        lines = [_clean(part) for part in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9])", lines[0]) if _clean(part)]
    return lines


def _arrangement(text: str) -> str:
    lowered = text.casefold()
    if re.search(r"\bhybrid\b", lowered):
        return "Hybrid"
    if re.search(r"\b(?:fully\s+)?remote\b|work from home", lowered):
        return "Remote"
    if re.search(r"\bon[- ]site\b|onsite|in the office", lowered):
        return "On-site"
    return "Unclear"


def _state(value: str) -> str:
    match = _STATE_RE.search(value)
    return STATES.get(match.group(0).casefold(), "Unknown") if match else "Unknown"


def _locations(description: str) -> list[JobLocation]:
    results: list[JobLocation] = []
    seen: set[tuple[str, str, str, str]] = set()
    for line in _quote_lines(description):
        if re.search(r"\b(?:similar jobs|people also viewed|similar searches|more searches|sign in to create job alert|get notified about new)\b", line, re.I):
            break
        if not (_STATE_RE.search(line) or re.search(r"\b(?:location|based in|office in|work from)\b", line, re.I)):
            continue
        # Keep extraction conservative: long employer descriptions and related-job
        # footers often mention a state without establishing the saved role's
        # location. A location line should contain a short locality/state pair.
        explicit = re.match(r"^(?:locations?|based in|office in|work from)\b", line, re.I)
        if len(line) > 100 and not explicit:
            continue
        for part in _SPLIT_RE.split(line):
            part = _clean(part)
            state = _state(part)
            if state == "Unknown" and not re.search(r"\b(?:location|based in|office in)\b", part, re.I):
                continue
            country = "Australia" if re.search(r"\bAustralia\b", part, re.I) else "Unknown"
            match = _STATE_RE.search(part)
            city = _clean(part[:match.start()].strip(" ,:-")) if match else ""
            city = re.sub(r"^(?:location|based in|office in|work from)\s*[:,-]?\s*", "", city, flags=re.I)
            if city and (len(city) > 64 or len(city.split()) > 4 or re.search(r"[.!?]", city)):
                city = ""
            if not city and not explicit:
                continue
            item = JobLocation(city=city or None, state_territory=state, country=country, arrangement=_arrangement(part), source_quote=line)
            key = (item.city or "", item.state_territory, item.country, item.arrangement)
            if key not in seen:
                seen.add(key)
                results.append(item)
    arrangement = _arrangement(description)
    if not results and arrangement != "Unclear":
        results.append(JobLocation(city=None, state_territory="Unknown", country="Unknown", arrangement=arrangement, source_quote=""))
    return results


def _criteria(description: str) -> list[Criterion]:
    results: list[Criterion] = []
    groups: dict[tuple[str, str], Criterion] = {}
    section = "other"
    section_priority = ""
    heading_names = {
        "what you'll do": "responsibilities", "responsibilities": "responsibilities",
        "the role": "responsibilities", "what you'll bring": "requirements", "what you'll be doing": "excluded", "what you’ll be doing": "excluded",
        "requirements": "requirements", "qualifications": "requirements",
        "skills": "requirements", "about you": "requirements", "nice to have": "preference",
        "why join us": "company", "benefits": "company", "about us": "company", "who we are": "company",
    }
    for line in _quote_lines(description):
        heading = line.casefold().rstrip(":")
        detected = next((value for key, value in heading_names.items() if re.search(rf"\b{re.escape(key)}\b", heading)), None)
        priority_heading = re.fullmatch(r"(preferred|mandatory|required|essential) (skills|criteria|experience|qualifications|requirements)", heading)
        if priority_heading:
            detected = "preference" if priority_heading.group(1) == "preferred" else "requirements"
            section_priority = "preferred" if detected == "preference" else "required"
        heading_line = bool(re.match(
            r"^(?:(?:preferred|mandatory|required|essential) (?:skills|criteria|experience|qualifications|requirements)|what you'll do|what you'll be doing|what you’ll be doing|responsibilities|the role|what you'll bring|requirements|qualifications|skills|about you|nice to have|why join us|benefits|about us|who we are)(?:\s*[:?!.-]|\s*$)",
            heading,
        ))
        if detected and heading_line:
            section = detected
            if not priority_heading:
                section_priority = "required" if re.fullmatch(r"what you['’]ll bring", heading) else "preferred" if detected == "preference" else ""
            # A flattened heading may share a line with content. Remove the
            # heading prefix and keep the remainder as the candidate block.
            line = _clean(re.sub(r"^(?:.*?)(?:what you'll do|responsibilities|the role|what you'll bring|requirements|qualifications|skills|about you|nice to have|why join us|benefits|about us|who we are)\s*:?'?\s*", "", line, flags=re.I))
            if not line:
                continue
        if section == "excluded":
            continue
        if re.fullmatch(r"what you['’]ll do|what you['’]ll be doing|responsibilities|the role|what you['’]ll bring|requirements|qualifications|skills|about you|nice to have|why join us|benefits|about us|who we are|(?:preferred|mandatory|required|essential) (?:skills|criteria|experience|qualifications|requirements)", heading):
            continue
        candidate = _clean(_BULLET_RE.sub("", line))
        if not candidate or not any(char.isalpha() for char in candidate):
            continue
        if re.search(r"equal (?:employment )?opportunit|reasonable accommodation|protected veteran|non.discrimination|accessibility assistance|EEO (?:policy|statement|commitment)", candidate, re.I):
            continue
        if line.endswith(":"):
            continue
        if re.search(r"citizen|permanent resident|work rights|visa|sponsor|security clearance", candidate, re.I):
            continue
        preferred = re.search(r"\b(?:advantage|advantages|preferred|desirable|beneficial|nice to have|highly regarded)\b", candidate, re.I)
        required = re.search(r"\b(?:must|essential|mandatory|minimum)\b", candidate, re.I)
        gated = section != "company" and (len(candidate) > 240 or len(re.findall(r"\b(?:what you'll do|what you'll bring|why join us|responsibilities|requirements|benefits|about us)\b", candidate, re.I)) >= 2)
        if section == "other" and not gated and not preferred and not required and not _REQUIREMENT_WORDS.search(candidate):
            continue
        if preferred:
            requirement_type, strength, basis = "preference", "preferred", preferred[0]
        elif section == "responsibilities":
            requirement_type, strength, basis = "responsibility", "unclear", "Responsibilities section"
        elif section == "company":
            if not re.search(r"\b(?:colleagues|countries)\b", candidate, re.I):
                continue
            requirement_type, strength, basis = "company", "unclear", "Company information"
        elif section in {"requirements", "preference"}:
            if section == "preference":
                requirement_type, strength, basis = "preference", "preferred", "Preferred section"
            elif section_priority == "required" or required:
                requirement_type, strength, basis = "requirement", "required", "Requirements section"
            else:
                requirement_type, strength, basis = "requirement", "expected", "Requirements section"
        elif required and (section == "other" or re.search(r"\b(skill|experience|knowledge|ability|qualification|proficiency)\b", candidate, re.I)):
            requirement_type, strength, basis = "requirement", "required", required[0]
        else:
            requirement_type, strength, basis = "other", "unclear", "No confident classification"
        if re.search(r"\bas required\b", candidate, re.I) and not re.search(r"\b(?:must|essential|mandatory|minimum)\b", candidate, re.I):
            strength = "unclear"
        confidence = "low" if gated or (section == "other" and not preferred and not required) else "high" if section != "other" else "medium"
        if gated:
            strength, requirement_type, basis = "unclear", "other", "Passage needs review"
        title = _criterion_summary(candidate) or candidate
        block_id = "block-" + _hash(json.dumps([section, len(results), _normalised(candidate)]))[:20]
        key = (requirement_type, _normalised(title).rstrip("."))
        if key in groups:
            if line not in groups[key].passages:
                groups[key].passages.append(line)
            continue
        criterion = Criterion(
            id="jd-" + _hash(json.dumps(key))[:20], text=candidate, summary=title,
            summary_state="ready" if not gated else "review", strength=strength, basis=basis, passages=[line],
            source_quote=line, source_match="review" if gated else "matched", section_type=section,
            requirement_type=requirement_type, confidence=confidence, source_block_id=block_id,
        )
        groups[key] = criterion
        results.append(criterion)
    return results


def _work_rights(description: str) -> list[WorkRightsFinding]:
    findings: list[WorkRightsFinding] = []
    for sentence in re.split(r"(?<=[.!?])\s+|\n", description):
        sentence = _clean(sentence)
        lower = sentence.casefold()
        if not sentence or not re.search(r"citizen|permanent residen|pr status|work rights|right to work|unrestricted work|\bvisas?\b|sponsor|security clearance", lower):
            continue
        categories: list[str] = []
        if re.search(r"citizen(?:s|ship)?\s*(?:or|/|and)\s*(?:an?\s+)?(?:australian\s+)?permanent resident|permanent resident(?:s|ship)?\s*(?:or|/)\s*citizen", lower):
            categories.append("citizenship_or_permanent_residency")
        elif re.search(r"citizen(?:s|ship)?", lower):
            categories.append("citizenship")
        elif re.search(r"permanent resident|permanent residency|pr status", lower):
            categories.append("permanent_residency")
        if re.search(r"work rights|right to work|unrestricted work|full work", lower):
            categories.append("general_work_rights")
        if re.search(r"sponsor|sponsorship|visa", lower):
            categories.append("sponsorship")
        if re.search(r"security clearance|clearance", lower):
            categories.append("security_clearance")
        if not categories:
            categories.append("general_work_rights")
        if re.search(r"preferred|desirable|ideally|would be beneficial", lower):
            status = "preferred"
        elif re.search(r"must|required|mandatory|only|need to", lower):
            status = "required"
        elif re.search(r"no sponsorship|not sponsor|without sponsorship", lower):
            status = "ambiguous" if not re.search(r"must|required", lower) else "required"
        else:
            status = "ambiguous"
        findings.extend(WorkRightsFinding(category=category, status=status, source_quote=sentence) for category in categories)
    if not findings:
        findings.append(WorkRightsFinding(category="no_requirement_stated", status="not_stated", source_quote=""))
    return findings


def analyse_job_description(description: str, job_id: int = 0) -> JobAnalysis:
    text = description.strip()
    locations = _locations(text)
    return JobAnalysis(
        job_id=job_id,
        state="ready",
        source_hash=_hash(text),
        criteria=_criteria(text),
        locations=locations,
        work_arrangement=_arrangement(text),
        work_rights=_work_rights(text),
        provenance={"provider": "local", "method": "rules", "policy": "requirements-2"},
        user_confirmed=False,
        analysed_at=_now(),
    )


def _merge(base: JobAnalysis, overrides: dict[str, Any]) -> JobAnalysis:
    data = base.model_dump()
    for key in ("criteria", "locations", "work_arrangement", "work_rights"):
        if key in overrides:
            data[key] = overrides[key]
    data["user_confirmed"] = bool(overrides)
    return JobAnalysis.model_validate(data)


def _normalised(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value).translate(str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"', "–": "-", "—": "-"}))
    return " ".join(normalized.split()).casefold()


def _annotate_saved_criteria(analysis: JobAnalysis, description: str) -> JobAnalysis:
    """Annotate legacy/user-edited criteria without changing persisted data."""
    normalised_description = _normalised(description)
    criteria: list[Criterion] = []
    refresh_required = False
    for criterion in analysis.criteria:
        source_match = all(q.strip() and _normalised(q) in normalised_description for q in [criterion.source_quote, *criterion.passages])
        summary_ready = bool(criterion.summary and criterion.summary.strip() and criterion.summary_state == "ready")
        if not summary_ready or not source_match:
            refresh_required = True
        criteria.append(criterion.model_copy(update={
            "summary_state": "ready" if summary_ready else "review",
            "source_match": "matched" if source_match else "review",
        }))
    version = _hash(json.dumps([analysis.source_hash, [c.model_dump() for c in analysis.criteria]], sort_keys=True))
    return analysis.model_copy(update={"criteria": criteria, "summary_refresh_required": refresh_required, "checklist_version": version})


def _refresh_criterion_summaries(analysis: JobAnalysis) -> JobAnalysis:
    """Refresh only derived summaries during an explicit reanalysis."""
    criteria: list[Criterion] = []
    for criterion in analysis.criteria:
        summary = criterion.summary if criterion.summary_state == "ready" else _criterion_summary(criterion.text)
        criteria.append(criterion.model_copy(update={
            "summary": summary or None,
            "summary_state": "ready" if summary else "review",
        }))
    return analysis.model_copy(update={"criteria": criteria, "summary_refresh_required": False})


def _criterion_key(criterion: Criterion) -> str:
    return criterion.source_block_id or criterion.id


def _remap_corrections(old: list[Criterion], new: list[Criterion], overrides: dict[str, Any]) -> tuple[list[Criterion], dict[str, Any]]:
    """Apply corrections by stable block, then exact text; never discard misses."""
    corrections = dict(overrides.get("criteria_overrides") or {})
    legacy = overrides.get("criteria") if isinstance(overrides.get("criteria"), list) else []
    old_by_id = {_criterion_key(item): item for item in old}
    new_by_block = {_criterion_key(item): item for item in new}
    new_by_text = {_normalised(item.text): item for item in new}
    unresolved: list[dict[str, Any]] = []
    for key, correction in corrections.items():
        target = new_by_block.get(key)
        if target is None and key in old_by_id:
            target = new_by_text.get(_normalised(old_by_id[key].text))
            if target is None:
                old_text = _normalised(old_by_id[key].text)
                target = max(new, key=lambda item: SequenceMatcher(None, old_text, _normalised(item.text)).ratio(), default=None)
                if target is not None and SequenceMatcher(None, old_text, _normalised(target.text)).ratio() < 0.65:
                    target = None
        if target is None:
            unresolved.append({"key": key, "correction": correction, "status": "needs a decision"})
            continue
        new_by_block[_criterion_key(target)] = target.model_copy(update=correction)
    for item in legacy:
        if not isinstance(item, dict):
            continue
        target = new_by_block.get(str(item.get("source_block_id") or item.get("id"))) or new_by_text.get(_normalised(str(item.get("text") or "")))
        if target is None:
            unresolved.append({"key": item.get("id") or item.get("text"), "correction": item, "status": "needs a decision"})
            continue
        updates = {key: value for key, value in item.items() if key in {"summary", "strength", "ignored"}}
        new_by_block[_criterion_key(target)] = target.model_copy(update=updates)
    applied = [new_by_block.get(_criterion_key(item), item) for item in new]
    return applied, {**overrides, "criteria_overrides": corrections, "unresolved_corrections": unresolved}


def _split_heading_text(passage: str) -> str:
    pattern = r"(?i)(?=(?:what you.{0,3}ll do|what you.{0,3}ll bring|why join us|the role|what you.{0,3}ll be doing|responsibilities|requirements|nice to have|benefits|about us|who we are)\b)"
    return re.sub(pattern, "\n", passage).strip()


class JobAnalysisRepository:
    def __init__(self, database_path: Path):
        self.database_path = database_path.expanduser().resolve(strict=True)

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, factory=_ClosingConnection)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        return connection

    def _job_description(self, job_id: int) -> str:
        with self._connect() as connection:
            columns = {row[1] for row in connection.execute("PRAGMA table_info(jobs)")}
            if "raw_description" not in columns:
                return ""
            row = connection.execute("SELECT raw_description FROM jobs WHERE id=?", (job_id,)).fetchone()
        if row is None:
            raise AnalysisJobNotFound("The saved job was not found.")
        return str(row["raw_description"] or "")

    def _record(self, job_id: int) -> sqlite3.Row | None:
        with self._connect() as connection:
            return connection.execute("SELECT * FROM v2_job_analysis WHERE job_id=?", (job_id,)).fetchone()

    def details_overrides(self, job_id: int) -> dict[str, str]:
        record = self._record(job_id)
        return json.loads(record["detail_overrides_json"] or "{}") if record else {}

    def get(self, job_id: int) -> JobAnalysis:
        description = self._job_description(job_id)
        record = self._record(job_id)
        if not record:
            return JobAnalysis(job_id=job_id, state="not_assessed", source_hash=_hash(description), criteria=[], locations=[], work_arrangement="Unclear", work_rights=[], user_confirmed=False, analysed_at=None)
        base = JobAnalysis.model_validate(json.loads(record["analysis_json"]))
        overrides = json.loads(record["analysis_overrides_json"] or "{}")
        return _annotate_saved_criteria(_merge(base, overrides), description)

    def analyse(self, job_id: int) -> JobAnalysis:
        description = self._job_description(job_id)
        existing = self._record(job_id)
        overrides = json.loads(existing["analysis_overrides_json"] or "{}") if existing else {}
        old_criteria = []
        if existing:
            try:
                old_criteria = [Criterion.model_validate(item) for item in json.loads(existing["analysis_json"]).get("criteria", [])]
            except (TypeError, ValueError, json.JSONDecodeError):
                old_criteria = []
        base = analyse_job_description(description, job_id)
        from .job_intake import propose_text_correction
        _, correction_candidate = propose_text_correction(description)
        if correction_candidate:
            logging.getLogger(__name__).info(
                "requirements description_review=available analysis_continues=true"
            )
        _, model = ai_usage.credentials("analysis")
        logging.getLogger(__name__).info("requirements method=%s model=%s", "ai" if model else "deterministic", model or "none")
        if model:
            try:
                base.criteria, base.provenance = checklist_provider.extract(description, model)
            except (ValueError, TypeError, KeyError, AttributeError, httpx.HTTPError) as error:
                logging.getLogger(__name__).warning("requirements outcome=failed exception=%s fallback=rules", type(error).__name__)
                base.provenance = {"provider": "local", "method": "rules", "fallback": "model_validation_failed", "model": model, "policy": "requirements-2"}
        else:
            base.provenance = {"provider": "local", "method": "rules", "policy": "requirements-2"}
        for index, criterion in enumerate(base.criteria):
            source = criterion.source_quote or criterion.text
            multi_heading = len(re.findall(r"\b(?:what you'll do|what you'll bring|why join us|responsibilities|requirements|benefits|about us)\b", source, re.I)) >= 2
            if len(source) > 240 or multi_heading:
                base.criteria[index] = criterion.model_copy(update={"strength": "unclear", "requirement_type": "other", "confidence": "low", "summary_state": "review", "source_match": "review", "basis": "Passage needs review"})
        logging.getLogger(__name__).info("requirements outcome=completed provider=%s model=%s", base.provenance.get("provider"), base.provenance.get("model", "none"))
        remapped, overrides = _remap_corrections(old_criteria, base.criteria, overrides)
        base.criteria = remapped
        analysis = _refresh_criterion_summaries(_merge(base, overrides))
        analysis.checklist_version = _hash(json.dumps([analysis.source_hash, [c.model_dump() for c in analysis.criteria]], sort_keys=True))
        now = _now()
        with self._connect() as connection:
            connection.execute(
                "INSERT OR IGNORE INTO v2_job_analysis_history(job_id, source_hash, analysis_json, overrides_json) "
                "SELECT job_id, source_hash, analysis_json, analysis_overrides_json FROM v2_job_analysis WHERE job_id=?", (job_id,),
            )
            connection.execute(
                "INSERT INTO v2_job_analysis(job_id, source_hash, analysis_json, detail_overrides_json, analysis_overrides_json, created_at, updated_at) VALUES (?, ?, ?, ?, ?, COALESCE((SELECT created_at FROM v2_job_analysis WHERE job_id=?), ?), ?) ON CONFLICT(job_id) DO UPDATE SET source_hash=excluded.source_hash, analysis_json=excluded.analysis_json, updated_at=excluded.updated_at",
                (job_id, analysis.source_hash, json.dumps(analysis.model_dump()), json.dumps(json.loads(existing["detail_overrides_json"] or "{}") if existing else {}), json.dumps(overrides), job_id, now, now),
            )
        return _annotate_saved_criteria(analysis, description)

    def _history(self, job_id: int) -> None:
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO v2_job_analysis_history(job_id, source_hash, analysis_json, overrides_json) SELECT job_id, source_hash, analysis_json, analysis_overrides_json FROM v2_job_analysis WHERE job_id=?",
                (job_id,),
            )

    def split_by_headings(self, job_id: int, passage: str):
        proposed = analyse_job_description(_split_heading_text(passage), job_id)
        return {"job_id": job_id, "passage": passage, "items": proposed.criteria, "saved": False}

    def confirm_split(self, job_id: int, passage: str, items: list[Criterion]) -> JobAnalysis:
        current = self.get(job_id)
        self._history(job_id)
        criteria = [item for item in current.criteria if _normalised(item.source_quote) != _normalised(passage)] + items
        return self.update_analysis(job_id, JobAnalysisUpdate(criteria=criteria))

    def ignore_passage(self, job_id: int, passage: str) -> JobAnalysis:
        current = self.get(job_id)
        self._history(job_id)
        criteria = [item.model_copy(update={"ignored": True}) if _normalised(item.source_quote) == _normalised(passage) else item for item in current.criteria]
        return self.update_analysis(job_id, JobAnalysisUpdate(criteria=criteria))

    def edit_manually(self, job_id: int, passage: str, items: list[Criterion]) -> JobAnalysis:
        current = self.get(job_id)
        self._history(job_id)
        criteria = [item for item in current.criteria if _normalised(item.source_quote) != _normalised(passage)] + items
        return self.update_analysis(job_id, JobAnalysisUpdate(criteria=criteria))

    def update_details(self, job_id: int, values: dict[str, str]) -> dict[str, str]:
        existing = self._record(job_id)
        detail_overrides = json.loads(existing["detail_overrides_json"] or "{}") if existing else {}
        detail_overrides.update({key: canonical_state(value) if key == "state_territory" else value for key, value in values.items() if value is not None})
        now = _now()
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO v2_job_analysis(job_id, source_hash, analysis_json, detail_overrides_json, analysis_overrides_json, created_at, updated_at) VALUES (?, ?, ?, ?, '{}', ?, ?) ON CONFLICT(job_id) DO UPDATE SET detail_overrides_json=excluded.detail_overrides_json, updated_at=excluded.updated_at",
                (job_id, _hash(self._job_description(job_id)), json.dumps(analyse_job_description(self._job_description(job_id), job_id).model_dump()), json.dumps(detail_overrides), now, now),
            )
        return detail_overrides

    def update_analysis(self, job_id: int, payload: JobAnalysisUpdate) -> JobAnalysis:
        existing = self._record(job_id)
        overrides = json.loads(existing["analysis_overrides_json"] or "{}") if existing else {}
        overrides.update(payload.model_dump(exclude_unset=True))
        if not existing:
            self.analyse(job_id)
            existing = self._record(job_id)
        now = _now()
        with self._connect() as connection:
            connection.execute(
                "INSERT OR IGNORE INTO v2_job_analysis_history(job_id, source_hash, analysis_json, overrides_json) "
                "SELECT job_id,source_hash,analysis_json,analysis_overrides_json FROM v2_job_analysis WHERE job_id=?", (job_id,),
            )
            connection.execute("UPDATE v2_job_analysis SET analysis_overrides_json=?, updated_at=? WHERE job_id=?", (json.dumps(overrides), now, job_id))
        return self.get(job_id)
