"""Evaluate requirement extraction against a labelled development/holdout corpus."""
from __future__ import annotations
import json
from pathlib import Path
import sys

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "api"))
from app.job_analysis import analyse_job_description  # noqa: E402


def evaluate(entry: dict, corpus: Path) -> dict:
    path = (corpus / entry["path"]).resolve()
    text = path.read_text(encoding="utf-8")
    analysis = analyse_job_description(text)
    items = analysis.criteria
    covered = sum(len(item.source_quote) for item in items if item.source_quote and item.source_quote in text)
    excluded = sum(1 for item in items if item.requirement_type == "other")
    labels = entry.get("labels", [])
    agreement = sum(1 for label in labels if any(label["snippet"].casefold() in item.source_quote.casefold() and item.requirement_type == label["type"] for item in items))
    return {"name": entry["name"], "items": len(items), "coverage": round((covered / len(text)) if text else 1, 3), "gated": sum(item.confidence == "low" for item in items), "gated_rate": round(sum(item.confidence == "low" for item in items) / len(items), 3) if items else 0, "agreement": f"{agreement}/{len(labels)}", "holdout": entry.get("holdout", False), "excluded": excluded}


def main() -> int:
    corpus = ROOT / "tests" / "corpus"
    data = json.loads((corpus / "labels.json").read_text(encoding="utf-8"))
    rows = [evaluate(entry, corpus) for entry in data.get("postings", [])]
    print("set\tposting\titems\tcoverage\texcluded\tgated\tgated_rate\tagreement")
    for holdout in (False, True):
        for row in rows:
            if row["holdout"] == holdout:
                print(f"{'holdout' if holdout else 'dev'}\t{row['name']}\t{row['items']}\t{row['coverage']}\t{row['excluded']}\t{row['gated']}\t{row['gated_rate']}\t{row['agreement']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
