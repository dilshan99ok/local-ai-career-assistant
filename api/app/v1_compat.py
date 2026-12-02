"""Small, framework-neutral adaptations of verified v1 pure logic.

The section parser follows `Scripts/draft_workflow.parse_sections` and the
skill aliases follow `Scripts/skill_taxonomy.normalize_skill_name` at the v1
baseline. They are kept here so v2 does not import Streamlit or mutate v1.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable


SECTION_NAMES = ("Profile", "Skills", "Experience", "Education", "Certifications")
SECTION_ALIASES = {
    "summary": "Profile",
    "professional summary": "Profile",
    "professional profile": "Profile",
    "profile": "Profile",
    "technical skills": "Skills",
    "key skills": "Skills",
    "skills": "Skills",
    "work experience": "Experience",
    "professional experience": "Experience",
    "employment history": "Experience",
    "experience": "Experience",
    "relevant experience": "Experience",
    "technical projects": "Projects",
    "projects": "Projects",
    "education": "Education",
    "qualifications": "Education",
    "certifications": "Certifications",
    "certifications and training": "Certifications",
    "certificates": "Certifications",
    "licenses": "Certifications",
    "internship experience": "Experience",
    "personal labs": "Projects & Labs",
    "projects & labs": "Projects & Labs",
    "certification and training": "Certifications",
    "selected achievements": "Achievements",
    "additional information": "Additional Information",
}

SKILL_ALIAS_GROUPS = {
    "Microsoft 365": {
        "microsoft 365", "microsoft office 365", "office 365", "office365", "m365"
    },
    "Microsoft Entra ID": {
        "microsoft entra id", "entra id", "entra", "azure ad",
        "microsoft azure ad", "azure active directory",
    },
    "Active Directory": {
        "active directory", "windows active directory", "ad administration",
        "active directory administration",
    },
    "Cisco IOS": {"cisco ios", "ios", "cisco ios configuration"},
    "Network Troubleshooting": {
        "network troubleshooting", "troubleshooting networks", "network fault finding",
        "network fault-finding",
    },
    "Routing and Switching": {
        "routing and switching", "routing & switching", "cisco routing and switching",
        "cisco routing & switching",
    },
    "Microsoft Intune": {
        "microsoft intune", "intune", "microsoft endpoint manager", "endpoint manager"
    },
    "ServiceNow": {"servicenow", "service now"},
}


def _normalization_key(value: object) -> str:
    return " ".join(str(value or "").strip().lower().replace("–", "-").split())


def normalize_skill_name(raw_skill: object, current_skill: object = "") -> str:
    candidate = current_skill or raw_skill
    key = _normalization_key(candidate)
    if not key:
        return ""
    for canonical, aliases in SKILL_ALIAS_GROUPS.items():
        normalized = {_normalization_key(alias) for alias in aliases}
        if key == _normalization_key(canonical) or key in normalized:
            return canonical
    return str(candidate).strip()


def parse_profile_skills(skills_json: str | None) -> set[str]:
    try:
        rows = json.loads(skills_json or "[]")
    except (TypeError, json.JSONDecodeError):
        rows = []
    known: set[str] = set()
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, dict):
            continue
        for key in ("skill", "raw_skill", "specific_skill"):
            value = normalize_skill_name(row.get(key), row.get(key))
            if value:
                known.add(value.casefold())
    return known


def term_coverage(job_skills: Iterable[dict], profile_skills_json: str | None) -> tuple[int, int]:
    requested = {
        normalize_skill_name(row.get("raw_skill"), row.get("specific_skill")).casefold()
        for row in job_skills
        if normalize_skill_name(row.get("raw_skill"), row.get("specific_skill"))
    }
    return len(requested & parse_profile_skills(profile_skills_json)), len(requested)


def term_details(job_skills: Iterable[dict], profile_skills_json: str | None) -> list[dict]:
    """Return deterministic term presence without implying evidence or proficiency."""
    known = parse_profile_skills(profile_skills_json)
    requested: dict[str, str] = {}
    for row in job_skills:
        label = normalize_skill_name(row.get("raw_skill"), row.get("specific_skill"))
        if label:
            requested.setdefault(label.casefold(), label)
    return [
        {"label": label, "state": "matched" if key in known else "missing"}
        for key, label in sorted(requested.items(), key=lambda item: item[1].casefold())
    ]


def _without_editor_notes(content: str) -> str:
    lines = str(content or "").splitlines()
    marker = next(
        (
            index
            for index, line in enumerate(lines)
            if re.match(r"^#{0,3}\s*editor\s+notes?\b", line.strip(), re.I)
        ),
        None,
    )
    return str(content or "").strip() if marker is None else "\n".join(lines[:marker]).strip()


def parse_sections(content: str) -> list[dict]:
    sections = [{"name": "Header", "items": []}]
    for raw in _without_editor_notes(content).splitlines():
        line = raw.strip()
        if not line:
            continue
        heading = re.match(r"^#{1,3}\s+(.+)$", line)
        plain = heading.group(1).strip() if heading else line
        key = plain.rstrip(":").casefold()
        section_name = SECTION_ALIASES.get(key)
        if section_name:
            if key == "internship experience" and sections[-1]["name"] == "Experience":
                sections[-1]["items"].append({"type": "Entry", "text": "Internship Experience"})
                continue
            sections.append({"name": section_name, "items": []})
            continue
        if line.isupper() and len(line) < 50 and sections[0]["items"]:
            sections.append({"name": line.title(), "items": []})
            continue
        if heading and sections[0]["items"]:
            if heading.group(0).startswith("###") or sections[-1]["name"] != "Header":
                sections[-1]["items"].append({"type": "Entry", "text": plain})
                continue
            sections.append({"name": plain, "items": []})
            continue
        bullet = bool(re.match(r"^[-*•]\s+", line))
        text = re.sub(r"^[-*•]\s+", "", line) if bullet else plain
        sections[-1]["items"].append(
            {"type": "Bullet" if bullet else "Detail", "text": text}
        )
    found = {section["name"] for section in sections}
    sections.extend(
        {"name": name, "items": []} for name in SECTION_NAMES if name not in found
    )
    return sections
