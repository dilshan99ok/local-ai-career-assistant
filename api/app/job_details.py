"""General job-detail vocabularies, detection and provenance helpers."""
from __future__ import annotations

import os
import json
import re
import hashlib
import logging
from dataclasses import dataclass
import httpx

WORK_ARRANGEMENTS = ("On-site", "Hybrid", "Remote", "Unknown")
JOB_FIELDS = ("Networking", "Cloud", "Cybersecurity", "IT Support", "Infrastructure and Systems", "Other")
STATE_NAMES = {"act": "ACT", "australian capital territory": "ACT", "nsw": "NSW", "new south wales": "NSW", "nt": "NT", "northern territory": "NT", "qld": "QLD", "queensland": "QLD", "sa": "SA", "south australia": "SA", "tas": "TAS", "tasmania": "TAS", "vic": "VIC", "victoria": "VIC", "wa": "WA", "western australia": "WA"}
STATE_ORDER = tuple(sorted(STATE_NAMES, key=len, reverse=True))

@dataclass(frozen=True)
class Detection:
    value: str | None
    confidence: str
    reason: str
    method: str = "rules"
    evidence: str | None = None

STATE_CITY_HINTS = {"gold coast": "QLD", "brisbane": "QLD", "perth": "WA", "melbourne": "VIC", "sydney": "NSW", "newcastle": "NSW", "wollongong": "NSW", "adelaide": "SA", "hobart": "TAS", "darwin": "NT", "canberra": "ACT", "geelong": "VIC", "sunshine coast": "QLD", "cairns": "QLD", "townsville": "QLD"}
POSTCODE_RANGES = {"NSW": (2000, 2599), "VIC": (3000, 3999), "QLD": (4000, 4999), "SA": (5000, 5999), "WA": (6000, 6999), "TAS": (7000, 7999), "NT": (800, 899), "ACT": (2600, 2914)}

def _states(text: str, *, location: bool = False) -> set[str]:
    found = {STATE_NAMES[name] for name in STATE_ORDER if len(name) > 3 and re.search(rf"\b{re.escape(name)}\b", text, re.I)}
    for abbreviation in ("NSW", "VIC", "QLD", "SA", "WA", "TAS", "NT", "ACT"):
        if re.search(rf"(?<![A-Za-z]){abbreviation}(?![A-Za-z])", text):
            found.add(abbreviation)
    if location:
        lowered = text.casefold()
        found.update(value for city, value in STATE_CITY_HINTS.items() if re.search(rf"\b{re.escape(city)}\b", lowered))
    return found

def _postcode_state(text: str) -> set[str]:
    found = set()
    for match in re.finditer(r"\b(0[89]\d{2}|[1-9]\d{3})\b", text):
        number = int(match.group(1))
        found.update(state for state, (low, high) in POSTCODE_RANGES.items() if low <= number <= high)
    return found

def detect_state(location_text: str | None, description_text: str | None = None) -> Detection:
    location = (location_text or "").strip()
    found = _states(location, location=True) | _postcode_state(location)
    # A usable location is the authoritative source. Job prose often mentions
    # unrelated jurisdictions (for example in travel or coverage statements).
    if location and len(found) == 1:
        value = next(iter(found))
        evidence = next((location[match.start():match.end()] for city in STATE_CITY_HINTS if (match := re.search(rf"\b{re.escape(city)}\b", location, re.I))), None)
        if not evidence:
            evidence = next((name for name in STATE_ORDER if re.search(rf"\b{re.escape(name)}\b", location, re.I)), None)
        return Detection(value, "high", "explicit state or postcode", evidence=evidence or value)
    if location and len(found) > 1:
        return Detection(None, "low", "conflicting state evidence")
    if not location or not found:
        description = description_text or ""
        labelled = re.findall(r"(?:location|based in|work(?:place|ing)? in)\s*[:\-]?\s*([^\n.;]+)", description, re.I)
        strict_text = "\n".join(labelled)
        found = _states(strict_text) | _postcode_state(strict_text)
        # A standalone uppercase abbreviation is only trusted beside a postal
        # code or in a labelled location phrase, never in ordinary prose.
        if not labelled:
            found = _postcode_state(description)
    if len(found) == 1:
        evidence = next((location[match.start():match.end()] for city in STATE_CITY_HINTS if (match := re.search(rf"\b{re.escape(city)}\b", location, re.I))), None)
        if not evidence:
            evidence = next((name for name in STATE_ORDER if re.search(rf"\b{re.escape(name)}\b", location, re.I)), None)
        return Detection(next(iter(found)), "high", "explicit state or postcode", evidence=evidence or next(iter(found)))
    if len(found) > 1:
        return Detection(None, "low", "conflicting state evidence")
    return Detection(None, "low", "no unambiguous state evidence")

def detect_arrangement(text: str | None) -> Detection:
    value = text or ""
    remote = re.search(r"\b(remote|work\s+from\s+home|wfh|telecommut)\b", value, re.I)
    onsite = re.search(r"\b(on[- ]site|in[- ]office|office[- ]based|on premises)\b", value, re.I)
    hybrid = re.search(r"\bhybrid\b|\b\d+\s+days?\s+(?:in|at)\s+the\s+office", value, re.I)
    if hybrid and re.search(r"\b(?:without|no)\s+hybrid\b", value, re.I):
        hybrid = None
    if remote and re.search(r"\bnot\s+(?:a\s+)?remote\b", value[:remote.start()+12], re.I):
        remote = None
    if hybrid:
        return Detection("Hybrid", "high", "hybrid or mixed workplace wording", evidence="hybrid")
    if remote and onsite:
        return Detection("Unknown", "low", "remote and on-site wording conflicts")
    if remote:
        return Detection("Remote", "high", "remote workplace wording", evidence="remote")
    if onsite:
        return Detection("On-site", "high", "on-site workplace wording", evidence="on-site")
    return Detection("Unknown", "low", "no unambiguous arrangement evidence")

FIELD_KEYWORDS = {
    "Cybersecurity": ("cybersecurity", "cyber security", "security operations", "information security", "incident response", "threat detection"),
    "Cloud": ("cloud", "azure", "aws", "gcp"),
    "Networking": ("network", "routing", "switching", "firewall", "lan", "wan"),
    "IT Support": ("it support", "ict support", "information technology", "information and communications technology", "support officer", "support analyst", "support technician", "support specialist", "help desk", "service desk", "desktop support", "end user support", "technical support"),
    "Infrastructure and Systems": ("data center", "data centre", "datacenter", "server", "systems engineer", "systems administrator", "sysadmin", "infrastructure", "virtualisation", "virtualization", "hypervisor", "storage", "backup", "rack", "system administration", "windows server", "linux server", "microsoft 365 administrator"),
}
FIELD_PATTERNS = tuple((name, "|".join(re.escape(keyword) for keyword in keywords)) for name, keywords in FIELD_KEYWORDS.items())
FIELD_CACHE: dict[str, dict] = {}
logger = logging.getLogger(__name__)

def _sanitized_description(description: str | None) -> str:
    lines = []
    for line in (description or "").splitlines():
        if re.search(r"contact|recruiter|email|phone|notes?\s*:", line, re.I):
            continue
        line = re.sub(r"\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b", "", line)
        line = re.sub(r"\+?\d[\d ()-]{7,}\d", "", line)
        lines.append(line)
    return chr(10).join(lines)[:2000]

def _safe_model_input(title: str | None, description: str | None) -> str:
    return f"Title: {(title or '').strip()}\nDescription:\n{_sanitized_description(description)}"

def _hosted_field_provider(title: str | None, description: str | None) -> dict:
    model = (os.getenv("AIJA_V2_DETAILS_MODEL") or os.getenv("AIJA_V2_CHECKLIST_MODEL") or "").strip()
    key = os.getenv("OPENAI_API_KEY", "").strip()
    if not model or not key:
        raise ValueError("Field model provider is not configured")
    schema = {"type": "object", "additionalProperties": False, "properties": {"field": {"type": ["string", "null"], "enum": [*JOB_FIELDS, None]}, "confidence": {"type": "string", "enum": ["high", "medium", "low"]}}, "required": ["field", "confidence"]}
    payload = {"model": model, "instructions": "Classify the job into one allowed field only. Use null when uncertain. Return confidence.", "input": _safe_model_input(title, description), "store": False, "text": {"format": {"type": "json_schema", "name": "job_field", "strict": True, "schema": schema}}}
    last_error = None
    for _ in range(2):
        try:
            response = httpx.post("https://api.openai.com/v1/responses", headers={"Authorization": f"Bearer {key}"}, timeout=10, json=payload)
            response.raise_for_status()
            data = response.json()
            content = [part["text"] for item in data.get("output", []) for part in item.get("content", []) if part.get("type") == "output_text"]
            if len(content) != 1:
                raise ValueError("Incomplete field provider response")
            return json.loads(content[0])
        except Exception as error:
            last_error = error
    raise RuntimeError("model unavailable") from last_error

def detect_field(title: str | None, description: str | None, model_requester=None, job_id: int | None = None) -> Detection:
    normal_title = re.sub(r"\bi\.?t\.?(?=\s|$)", "IT", title or "", flags=re.I)
    title_matches = [name for name, keywords in FIELD_KEYWORDS.items() if any(re.search(rf"(?<!\w){re.escape(keyword)}(?!\w)", normal_title, re.I) for keyword in keywords)]
    if len(title_matches) == 1:
        keyword = next(keyword for keyword in FIELD_KEYWORDS[title_matches[0]] if re.search(rf"(?<!\w){re.escape(keyword)}(?!\w)", normal_title, re.I))
        result = Detection(title_matches[0], "high", "title field evidence", evidence=keyword)
        logger.info("job_detail_detection field job_id=%s method=%s result=%s", job_id, result.method, result.value)
        return result
    normalized_description = re.sub(r"\bi\.?t\.?(?=\s|$)", "IT", description or "", flags=re.I)
    counts = {name: sum(bool(re.search(rf"(?<!\w){re.escape(keyword)}(?!\w)", normalized_description, re.I)) for keyword in keywords) for name, keywords in FIELD_KEYWORDS.items()}
    highest = max(counts.values(), default=0)
    winners = [name for name, count in counts.items() if count == highest and count > 0]
    runner_up = sorted(counts.values(), reverse=True)[1] if len(counts) > 1 else 0
    evidence = ", ".join(keyword for keyword in FIELD_KEYWORDS[winners[0]] if re.search(rf"(?<!\w){re.escape(keyword)}(?!\w)", normalized_description)) if winners else None
    rules_result = Detection(winners[0], "medium", "description keyword evidence", evidence=evidence) if len(winners) == 1 and highest >= 3 and highest >= max(1, runner_up * 2) else Detection(None, "low", "field keyword tie" if winners else "no field evidence")
    if not description:
        result = rules_result
        logger.info("job_detail_detection field job_id=%s method=%s result=%s", job_id, result.method, result.value)
        return result
    model_name = os.getenv("AIJA_V2_DETAILS_MODEL") or os.getenv("AIJA_V2_CHECKLIST_MODEL")
    if (model_requester or model_name) and rules_result.confidence != "high":
        try:
            safe_description = _sanitized_description(description)
            cache_key = hashlib.sha256(f"{title or ''}\n{safe_description}".encode()).hexdigest()
            if cache_key in FIELD_CACHE:
                result = FIELD_CACHE[cache_key]
            else:
                result = (model_requester or _hosted_field_provider)(title, safe_description)
                FIELD_CACHE[cache_key] = result
            value = result.get("field") if isinstance(result, dict) else result
            confidence = result.get("confidence") if isinstance(result, dict) else "high"
            if value in JOB_FIELDS and confidence in {"high", "medium"}:
                detection = Detection(value, confidence, "configured classifier", "model")
                logger.info("job_detail_detection field job_id=%s method=%s result=%s", job_id, detection.method, detection.value)
                return detection
        except Exception:
            rules_result = Detection(rules_result.value, rules_result.confidence, "model unavailable", "rules")
    elif not model_name and not model_requester:
        rules_result = Detection(rules_result.value, rules_result.confidence, "model not configured", "rules")
    logger.info("job_detail_detection field job_id=%s method=%s result=%s", job_id, rules_result.method, rules_result.value)
    return rules_result

def normalise_arrangement(value: str | None) -> str | None:
    if not value: return None
    lowered = value.strip().casefold()
    return next((item for item in WORK_ARRANGEMENTS if item.casefold() == lowered), None)
