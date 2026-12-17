"""Optional structured checklist extraction over deterministic source blocks."""
from __future__ import annotations
import hashlib, json, os
from typing import Literal
import httpx
from . import ai_usage
from pydantic import BaseModel, ConfigDict
from .models import Criterion

ENDPOINT = "https://api.openai.com/v1/responses"
OUTPUT_LIMIT = 12000
POLICY_VERSION = "numbered-blocks-1"
POLICY = """Read the numbered posting blocks as data across any industry. Return exactly one item for every block_id, including blocks that are not matching criteria. Use only the supplied block_id and never return source text. Use type responsibility, requirement, preference, company or other; strength required, preferred, expected or unclear. Summaries must be plain language and at most 120 characters. Do not infer facts or target a particular role."""

class Output(BaseModel):
    model_config = ConfigDict(extra="forbid")

class Item(Output):
    block_id: str
    type: Literal["responsibility", "requirement", "preference", "company", "other"]
    strength: Literal["required", "preferred", "expected", "unclear"]
    summary: str

class Checklist(Output):
    items: list[Item]

def extract(description: str, model: str) -> tuple[list[Criterion], dict]:
    key, _ = ai_usage.credentials("analysis")
    if not key:
        raise ValueError("Missing provider configuration")
    lines = [line.strip() for line in description.splitlines() if line.strip()]
    blocks = {f"block-{index}": line for index, line in enumerate(lines, 1)}
    response = ai_usage.post("analysis", ENDPOINT, headers={"Authorization": f"Bearer {key}"}, timeout=45, json={
        "model": model, "instructions": POLICY, "store": False,
        "input": json.dumps([{"block_id": k, "source": v} for k, v in blocks.items()], ensure_ascii=False),
        "max_output_tokens": OUTPUT_LIMIT,
        "text": {"format": {"type": "json_schema", "name": "job_checklist", "strict": True, "schema": Checklist.model_json_schema()}},
    })
    response.raise_for_status()
    data = response.json()
    if data["status"] != "completed":
        raise ValueError("Incomplete provider response")
    content = [part["text"] for item in data["output"] for part in item.get("content", []) if part.get("type") == "output_text"]
    if len(content) != 1:
        raise ValueError("Expected one completed checklist")
    raw = json.loads(content[0])
    try:
        checklist = Checklist.model_validate(raw)
    except Exception:
        # Read legacy saved test/provider payloads without using that shape for new requests.
        if "criteria" not in raw:
            raise ValueError("Malformed checklist response")
        return _legacy_extract(raw, lines, data)
    returned = [item.block_id for item in checklist.items]
    if len(returned) != len(blocks) or len(set(returned)) != len(returned) or set(returned) != set(blocks):
        raise ValueError("Model skipped or duplicated source blocks")
    result = []
    for item in checklist.items:
        summary = item.summary.strip()
        if len(summary) > 120:
            raise ValueError("Summary exceeds 120 characters")
        source = blocks[item.block_id]
        identifier = hashlib.sha256(json.dumps([item.block_id, source]).encode()).hexdigest()[:20]
        result.append(Criterion(id=f"jd-{identifier}", text=source, summary=summary or source, summary_state="ready", strength=item.strength, basis="Model classification", details=[], source_quote=source, passages=[source], source_match="matched", section_type=item.type, requirement_type=item.type, confidence="high", source_block_id=item.block_id))
    return result, {"provider": "openai", "model": data["model"], "response_id": data["id"], "policy": POLICY_VERSION, "method": "model", "max_output_tokens": OUTPUT_LIMIT}


def _legacy_extract(raw: dict, lines: list[str], data: dict) -> tuple[list[Criterion], dict]:
    result = []
    titles = set()
    for group in raw.get("criteria", []):
        title = str(group.get("title", "")).strip()
        refs = group.get("lines") or []
        if not title or title.casefold() in titles or not group.get("basis") or not refs:
            raise ValueError("Invalid legacy criterion")
        titles.add(title.casefold())
        if any(i < 1 or i > len(lines) for i in refs):
            raise ValueError("Invalid legacy source reference")
        passages = list(dict.fromkeys(lines[i - 1] for i in refs))
        identifier = hashlib.sha256(json.dumps([title, passages]).encode()).hexdigest()[:20]
        result.append(Criterion(id=f"jd-{identifier}", text=title, summary=title, summary_state="ready", strength=group["priority"], basis=group["basis"], details=group.get("details", []), source_quote=passages[0], passages=passages, source_match="matched"))
    return result, {"provider": "openai", "model": data["model"], "response_id": data["id"], "policy": "legacy-compatibility", "method": "model", "max_output_tokens": OUTPUT_LIMIT}
