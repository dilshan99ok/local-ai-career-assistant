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


_TERMS.update({name: set() for name in (
    "Excel", "Power BI", "Tableau", "JavaScript", "TypeScript", "React", "PostgreSQL",
    "Docker", "Kubernetes", "Terraform", "Git", "Windows 11", "Windows 10", "Exchange Online",
    "SharePoint", "Outlook", "Group Policy", "VMware", "Hyper-V", "Bash", "Cybersecurity",
    "IT Support", "Project Management", "Customer Service", "Technical Support", "Data Analysis",
    "Network Monitoring", "Troubleshooting", "Ticketing", "ITSM", "SLA", "Remote Support",
)})
_TERMS["MFA"] = {"multi-factor authentication", "multifactor authentication"}
_TERMS["SLA"] = {"service level agreement", "slas"}
_TERMS.update({
    "Hardware": {"it hardware", "computer hardware", "hardware components"},
    "Networking": {"network equipment", "networking devices", "network devices"},
    "Servers": {"server", "server maintenance", "server support"},
    "Hardware Troubleshooting": {"diagnosing hardware faults", "hardware diagnostics", "server break/fix"},
    "Ticketing": {"ticket tracking systems", "ticketing systems", "ticket management"},
    "Standard Operating Procedures": {"sop", "sops"},
})
_TERMS["Network Troubleshooting"].update({"troubleshooting network links", "network fault diagnosis"})
_TERMS["SLA"].add("service level agreements")
_TERMS.update({
    "Data Centre Operations": {"data center operations", "data centre operations"},
    "IT Infrastructure": {"computing infrastructure"},
    "Inventory Management": set(),
    "Technical Documentation": {"technical documents", "documenting solutions"},

})
_TERMS["Ticketing"].update({"ticket tracking", "ticket prioritisation"})
_TRAINING = re.compile(r"\b(?:you(?:'ll| will) (?:be trained|learn)|(?:full )?training will be provided)\b", re.I)
_NOISE = re.compile(r"equal opportunity|reasonable accommodation|application process|privacy policy|apply now|job alerts|protected veteran|discrimination|accessibility assistance", re.I)
_NEGATED = re.compile(r"\b(no|without|never|not|lack of)\b(?! only)\s+[^,;.!?]{0,45}$", re.I)


def _mentions(text, labels):
    aliases = {word.casefold(): name for name in labels for word in _TERMS.get(name, set()) | {name}}
    # Consume the longest alias first so Azure Active Directory cannot also
    # award Active Directory. Include the longer term even for a legacy list.
    if "Active Directory" in labels or "Azure" in labels:
        aliases["azure active directory"] = "Microsoft Entra ID"
        aliases["azure ad"] = "Microsoft Entra ID"
    if not aliases:
        return set()
    pattern = r"(?<!\w)(?:" + "|".join(map(re.escape, sorted(aliases, key=len, reverse=True))) + r")(?!\w)"
    found = set()
    for line in re.split(r"[\n;]|(?<=[.!?])\s+", text):
        if _NOISE.search(line):
            continue
        line = " ".join(line.casefold().split())
        for match in re.finditer(pattern, line):
            if _NEGATED.search(line[:match.start()]) or re.match(
                r"\s+(?:experience\s+)?(?:is\s+)?not (?:required|needed|necessary)", line[match.end():]
            ):
                continue
            if aliases[match.group()] in labels:
                found.add(aliases[match.group()])
    return found


def requested_terms(skills, description):
    saved = {normalize_skill_name(row.get("raw_skill"), row.get("specific_skill")) for row in skills}
    saved = {name.casefold(): name for name in sorted(saved) if name}
    return job_terms(description, saved.values()) if description.strip() else set(saved.values())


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


def alignment(terms, text, description="", *, include_objectives=False):
    """Count unique concepts and literal wording separately, without scoring claims."""
    # Aspirations are not evidence of prior exposure.
    if not include_objectives:
        text = re.sub(r"(?:^|(?<=\.\s))(?:Seeking|Looking for) (?:a |an |to )[^.!?\n]+", "", text, flags=re.M | re.I)
    found = _mentions(text, terms)
    if "Technical Support" in terms and _mentions(text, {"IT Support", "Desktop Support"}):
        found.add("Technical Support")
    exact = set()
    for term in found:
        forms = _TERMS.get(term, set()) | {term}
        requested = _mentions_exact(description, forms) or {term}
        if _mentions_exact(text, requested):
            exact.add(term)
    total = len(terms)
    priority = priorities(description, terms)
    weight = {t: {"Required": 3, "Preferred": 1, "Core": 2}[priority[t]] for t in terms}
    earned = sum(weight[t] for t in found) + sum(weight[t] for t in exact)
    return {"priority": priority, "matched": len(found), "exact": len(exact), "total": total,
            "score": round(100 * earned / (2 * sum(weight.values()))) if total and not sparse(total, description) else None,
            "missing": sorted(terms - found), "related": sorted(found - exact), "present": sorted(exact)}


def _mentions_exact(text, terms):
    return {term for term in terms if re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", text, re.I)}


def priorities(description, terms):
    result = {}
    section = "Core"
    for line in description.splitlines():
        if re.match(r"^\s*(preferred|desirable|nice to have)", line, re.I):
            section = "Preferred"
        elif re.match(r"^\s*(required|essential|basic qualifications|responsibilities)", line, re.I):
            section = "Core"
        for sentence in re.split(r"(?<=[.!?])\s+", line):
            if _TRAINING.search(sentence):
                continue
            level = section
            if re.search(r"\b(optional|preferred|desirable|bonus)\b", sentence, re.I):
                level = "Preferred"
            elif re.search(r"\b(must|required|essential|mandatory)\b", sentence, re.I):
                level = "Required"
            for term in _mentions(sentence, terms):
                if term not in result or level == "Required" or result[term] == "Preferred":
                    result[term] = level
    return {t: result.get(t, "Core") for t in terms}


def sparse(total, description):
    return total < 3 and len(description.split()) >= 60


def job_terms(description, saved):
    if not description.strip():
        return {s for s in saved if s}
    description = re.sub(r"https?://\S+", "", description, flags=re.I)
    description = re.sub(r"\bAWS\s+(?=stakeholders|teams|employees|colleagues)", "", description, flags=re.I)
    # Keep exposure and day-to-day work. Do not grade future training as prior skills.
    description = "\n".join(
        line for line in re.split(r"[\n;]|(?<=[.!?])\s+", description)
        if not _TRAINING.search(line)
    )
    # Use the same canonical label for recognised aliases in both documents.
    found = _mentions(description, _TERMS)
    found |= _mentions(description, {s for s in saved if s and s not in _TERMS})
    if any(term.endswith(" Troubleshooting") for term in found):
        found.discard("Troubleshooting")
    if "Technical Support" in found:
        found.discard("IT Support")
    return found


def profile_change(original, terms, description=""):
    """Make one bounded change. Keep every sentence and qualifier intact."""
    for term in sorted(_mentions(original, terms) - _mentions_exact(original, terms)):
        if description and term not in _mentions_exact(description, {term}):
            continue
        for alias in sorted(_TERMS.get(term, ()), key=len, reverse=True):
            match = re.search(r"(?<!\w)" + re.escape(alias) + r"(?!\w)", original, re.I)
            if match and alias in {"m365", "azure ad", "office 365", "office365", "amazon web services",
                                   "multi-factor authentication", "multifactor authentication"}:
                return original[:match.end()] + f" ({term})" + original[match.end():], term
    return None


def focused_profile(original, terms, description=""):
    change = profile_change(original, terms, description)
    if change:
        return change
    # Move a complete, standalone sentence to the lead without dropping facts.
    sentences = re.split(r"(?<=\.) +(?=[A-Z])", original)
    if len(sentences) > 1 and not _mentions(sentences[0], terms):
        for i, sentence in enumerate(sentences[1:], 1):
            matches = sorted(_mentions(sentence, terms))
            if matches and re.match(r"^(Experienced in|Skilled in|Proficient in|Hands-on experience with|I have)\b", sentence):
                return " ".join([sentence] + sentences[:i] + sentences[i+1:]), matches[0]
    return None


def profile_evidence(sections, terms):
    """Use one concrete, scoped task and its exact source line."""
    for section in sections:
        if section["name"] not in {"Experience", "Projects & Labs"}:
            continue
        for item in section["items"]:
            value = item["text"]
            if item["type"] == "Entry" or not re.match(
                r"^(configured|administered|maintained|troubleshot|deployed|supported|implemented|managed)\b", value, re.I
            ):
                continue
            if re.search(r"\b(training|simulat\w*|course|lab|basic|assisted|supervised|learning|shadowed|limited|without|not|never)\b", value, re.I):
                continue
            matches = sorted(_mentions(value, terms) & _mentions_exact(value, terms))
            if matches:
                setting = "Project work" if section["name"] == "Projects & Labs" else "Work experience"
                return setting, matches[0], value
    return None
