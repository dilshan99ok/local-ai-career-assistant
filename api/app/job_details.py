"""General job-detail vocabularies, detection and provenance helpers."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass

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

def _states(text: str) -> set[str]:
    return {STATE_NAMES[name] for name in STATE_ORDER if re.search(rf"\b{re.escape(name)}\b", text, re.I)}

def detect_state(location_text: str | None, description_text: str | None = None) -> Detection:
    text = f"{location_text or ''} {description_text or ''}"
    found = _states(text)
    postcode = re.search(r"\b(0[89]\d{2}|[1-9]\d{3})\b", location_text or "")
    if postcode:
        number = int(postcode.group(1))
        ranges = {"NSW": (2000, 2599), "VIC": (3000, 3999), "QLD": (4000, 4999), "SA": (5000, 5999), "WA": (6000, 6999), "TAS": (7000, 7999), "NT": (800, 899), "ACT": (2600, 2914)}
        for state, (low, high) in ranges.items():
            if low <= number <= high:
                found.add(state)
    if len(found) == 1:
        return Detection(next(iter(found)), "high", "explicit state or postcode")
    if len(found) > 1:
        return Detection(None, "low", "conflicting state evidence")
    return Detection(None, "low", "no unambiguous state evidence")

def detect_arrangement(text: str | None) -> Detection:
    value = text or ""
    remote = re.search(r"\b(remote|work\s+from\s+home|wfh|telecommut)\b", value, re.I)
    onsite = re.search(r"\b(on[- ]site|in[- ]office|office[- ]based|on premises)\b", value, re.I)
    hybrid = re.search(r"\bhybrid\b|\b\d+\s+days?\s+(?:in|at)\s+the\s+office", value, re.I)
    if remote and re.search(r"\bnot\s+(?:a\s+)?remote\b", value[:remote.start()+12], re.I):
        remote = None
    if hybrid or (remote and onsite):
        return Detection("Hybrid", "high", "hybrid or mixed workplace wording")
    if remote:
        return Detection("Remote", "high", "remote workplace wording")
    if onsite:
        return Detection("On-site", "high", "on-site workplace wording")
    return Detection("Unknown", "low", "no unambiguous arrangement evidence")

def detect_field(title: str | None, description: str | None, model_requester=None) -> Detection:
    text = f"{title or ''} {description or ''}"
    if model_requester and os.getenv("AIJA_V2_CHECKLIST_MODEL", "").strip():
        try:
            result = model_requester(text)
            if result in JOB_FIELDS:
                return Detection(result, "high", "configured classifier", "model")
        except Exception:
            pass
    groups = (("Cybersecurity", r"cyber|security operations|information security|incident response"), ("Cloud", r"\bcloud\b|azure|aws|gcp"), ("Networking", r"network|routing|switching|firewall"), ("IT Support", r"it support|service desk|help desk|desktop support|technical support"), ("Infrastructure and Systems", r"infrastructure|systems administrator|system administration|windows server|linux server"))
    matches = [name for name, pattern in groups if re.search(pattern, text, re.I)]
    if len(matches) == 1:
        return Detection(matches[0], "medium", "general keyword evidence")
    if len(matches) > 1:
        return Detection(None, "low", "multiple field families detected")
    return Detection(None, "low", "no field evidence")

def normalise_arrangement(value: str | None) -> str | None:
    if not value: return None
    lowered = value.strip().casefold()
    return next((item for item in WORK_ARRANGEMENTS if item.casefold() == lowered), None)
