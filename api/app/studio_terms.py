"""Local term presence for V2 reviews. Never infer experience from a match."""
import re

from .v1_compat import SKILL_ALIAS_GROUPS, normalize_skill_name, parse_profile_skills

# Exclude ambiguous short forms from free-text discovery.
_TERMS = {
    name: aliases - {"ios", "entra", "service now"}
    for name, aliases in SKILL_ALIAS_GROUPS.items()
}
_TERMS.update({name: set() for name in (
    "DNS", "DHCP", "TCP/IP", "VPN", "Windows Server", "Linux", "PowerShell",
    "Python", "SQL", "AWS", "Azure", "Jira", "ITIL", "Desktop Support",
    "Service Desk", "Incident Management", "Hardware Deployment", "Microsoft Teams",
)})
_TERMS["AWS"].add("amazon web services")
_TERMS["VPN"].add("vpns")


def _mentions(text, labels):
    aliases = {word.casefold(): name for name in labels for word in _TERMS.get(name, set()) | {name}}
    # Consume the longest alias first so Azure Active Directory cannot also
    # award Active Directory. Include the longer term even for a legacy list.
    if "Active Directory" in labels:
        aliases["azure active directory"] = "Microsoft Entra ID"
    if not aliases:
        return set()
    pattern = r"(?<!\w)(?:" + "|".join(map(re.escape, sorted(aliases, key=len, reverse=True))) + r")(?!\w)"
    return {aliases[m.group()] for m in re.finditer(pattern, " ".join(text.casefold().split()))}


def requested_terms(skills, description):
    saved = {normalize_skill_name(row.get("raw_skill"), row.get("specific_skill")) for row in skills}
    saved = {name.casefold(): name for name in sorted(saved) if name}
    return set(saved.values()) or _mentions(description, _TERMS)


def compare_terms(requested, resume, skills_json):
    known = parse_profile_skills(skills_json)
    found = _mentions(resume or "", requested)
    terms = [
        {"label": name, "state": "matched" if name in found or name.casefold() in known else "missing"}
        for name in sorted(requested, key=str.casefold)
    ]
    count = sum(term["state"] == "matched" for term in terms)
    return terms, {"numerator": count, "denominator": len(terms),
                   "value": round(100 * count / len(terms)) if terms else None}
