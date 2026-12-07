"""Evaluate deterministic field detection; model calls require --use-model."""
from __future__ import annotations
import argparse, csv, json, os
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "api"))
from app.job_details import detect_field

def load_labels(path: Path | None) -> dict[str, str]:
    if not path or not path.exists(): return {}
    if path.suffix.lower() == ".json": return json.loads(path.read_text(encoding="utf-8"))
    with path.open(newline="", encoding="utf-8") as handle:
        return {row["file_name"]: row["expected_field"].strip() for row in csv.DictReader(handle) if row["expected_field"].strip()}

def evaluate(corpus: Path, labels: dict[str, str], use_model: bool = False) -> tuple[dict[str, int], list[dict[str, str]]]:
    counts = {"correct": 0, "wrong": 0, "blank": 0}
    rows = []
    saved_details = os.environ.get("AIJA_V2_DETAILS_MODEL")
    saved_checklist = os.environ.get("AIJA_V2_CHECKLIST_MODEL")
    if not use_model:
        os.environ.pop("AIJA_V2_DETAILS_MODEL", None)
        os.environ.pop("AIJA_V2_CHECKLIST_MODEL", None)
    for path in sorted(corpus.glob("*.txt")):
        result = detect_field(path.stem, path.read_text(encoding="utf-8"), job_id=None)
        expected = labels.get(path.name, labels.get(path.stem))
        if not expected: continue
        if result.value is None:
            if expected.casefold() == "none": counts["correct"] += 1
            else: counts["blank"] += 1
        elif result.value == expected: counts["correct"] += 1
        else: counts["wrong"] += 1
        rows.append({"file_name": path.name, "expected": expected, "detected": result.value or "blank", "reason": result.reason})
    if saved_details is not None: os.environ["AIJA_V2_DETAILS_MODEL"] = saved_details
    if saved_checklist is not None: os.environ["AIJA_V2_CHECKLIST_MODEL"] = saved_checklist
    return counts, rows

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--corpus", type=Path, default=Path("tests/corpus"))
    parser.add_argument("--labels", type=Path)
    parser.add_argument("--use-model", action="store_true")
    args = parser.parse_args()
    labels = load_labels(args.labels or args.corpus / "field_labels.csv")
    counts, rows = evaluate(args.corpus, labels, args.use_model)
    print(f"mode: {'rules+model' if args.use_model else 'rules'}")
    print(f"correct: {counts['correct']}\nwrong: {counts['wrong']}\nblank: {counts['blank']}")
    print("\nfile_name\texpected\tdetected\treason")
    for row in rows: print("\t".join(row[key] for key in ("file_name", "expected", "detected", "reason")))

if __name__ == "__main__": main()
