"""Constrained profile edits. Only vocabulary IDs can cross the model boundary."""
import json
import os
import re

import httpx
from . import ai_usage

from .checklist_provider import ENDPOINT
from .studio_terms import _TERMS, alignment, priorities


def configured():
    return bool(os.getenv("OPENAI_API_KEY") and model())


def model():
    return os.getenv("AIJA_V2_STUDIO_MODEL") or os.getenv("AIJA_V2_CHECKLIST_MODEL")


def training(description, scored):
    from .studio_terms import _mentions, _TRAINING
    return sorted(_mentions(" ".join(line for line in re.split(r"[\n;]|(?<=[.!?])\s+", description)
                                     if _TRAINING.search(line)), _TERMS) - scored)


def display(term):
    if term.isupper() or any(c.isdigit() for c in term) or term in {"Linux", "Azure", "Python", "PowerShell"}:
        return term
    return re.sub(r"\bit\b", "IT", term.lower())


def options(original, terms, description, resume):
    # Only redirect an explicit career objective. Never replace experience.
    goal = re.search(r"(?:^|(?<=\. ))(?:Seeking|Looking for) (?:a |an |to )[^.!?\n]{5,180}\.?$", original)
    if not goal or re.search(r"\b(?:only|remote|part.time|full.time|visa|sponsorship|must|require|avoid)\b|\d", goal.group(), re.I):
        return []
    known = terms.intersection(_TERMS)
    weights = priorities(description, known)
    evidence = alignment(known, resume)
    present = set(evidence["present"] + evidence["related"])
    targets = ["Data Centre Operations", "IT Infrastructure", "Networking", "Desktop Support",
               "Technical Support", "IT Support", "Cybersecurity", "Data Analysis", "Project Management"]
    choices = []
    for target in targets:
        if target not in known or weights[target] == "Preferred":
            continue
        for skill in sorted(present - {target}, key=lambda t: (weights[t] != "Required", t)):
            if skill in {"Servers", "Hardware", "SLA", "Standard Operating Procedures"} or skill.lower() in target.lower():
                continue
            sentence = f"Seeking a role in {display(target)} with opportunities to develop my {display(skill)} skills."
            if sentence != goal.group():
                choices.append((target, skill, original[:goal.start()] + sentence))
        if not choices:
            choices.append((target, None, original[:goal.start()] + f"Seeking a role in {display(target)}."))
    return choices[:12]


def choose(choices, levels, settings=None):
    key, selected = settings.active() if settings else (os.getenv("OPENAI_API_KEY"), model())
    if not key or not selected:
        raise ValueError
    response = ai_usage.post("profile", ENDPOINT, timeout=20, headers={"Authorization": "Bearer " + key},
        json=request_body(choices, levels, selected))
    response.raise_for_status()
    data = response.json()
    if data.get("status") != "completed":
        raise ValueError
    [part] = [p for item in data["output"] for p in item.get("content", []) if p.get("type") == "output_text"]
    result = json.loads(part["text"])
    index = result["id"]
    if set(result) != {"id"} or type(index) is not int or not 0 <= index < len(choices):
        raise ValueError
    return choices[index]


def request_body(choices, levels, selected):
    payload = [{"id": i, "goal": goal, "skill": skill, "importance": levels.get(skill)}
               for i, (goal, skill, _) in enumerate(choices)]
    return {"max_output_tokens": 512, "service_tier": "default", "model": selected, "store": False,
              "instructions": "Choose the most coherent career goal and relevant skill for this role. Prefer specific goals and complementary required skills. Return one allowed integer ID.",
              "input": json.dumps({"role_terms": {k:v for k,v in levels.items() if k in _TERMS}, "options": payload}),
              "text": {"format": {"type":"json_schema", "name":"focus", "strict":True,
                        "schema":{"type":"object","additionalProperties":False,"required":["id"],
                                  "properties":{"id":{"type":"integer","enum":list(range(len(payload)))}}}}}}


def estimate(context, settings):
    if not settings:
        return None
    _, selected = settings.active()
    if selected not in ai_usage.RATES:
        return None
    original = next((item["text"] for section in context.sections if section["name"] == "Profile"
                     for item in section["items"][:1]), "")
    description = context.generation.job_description
    candidates = options(original, context.terms, description, context.resume_text)
    if not candidates:
        return None
    body = request_body(candidates, priorities(description, context.terms), selected)
    return ai_usage.reservation(body) / ai_usage.UNITS
