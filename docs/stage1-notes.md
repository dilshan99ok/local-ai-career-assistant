# Stage 1 notes

## Implemented in this pass

- Extended `Criterion` with nullable `section_type`, `requirement_type`, `confidence` and `source_block_id` fields, preserving legacy JSON rows.
- Added bounded sentence recovery for flattened long descriptions without rewriting `jobs.raw_description`.
- Added role-independent heading recognition for responsibility, requirement, preference, company and excluded sections.
- Added conservative confidence gating for long or multi-heading passages. Gated items are `unclear`, low-confidence and source-review items.
- Prevented the phrase “as required” from independently making an item Required.
- Preserved existing expected-strength behavior and existing generic “What you’ll be doing” exclusion.
- Existing analysis history and override storage remain unchanged.

## Verification

- Stage 1b focused extraction suite: 4 tests passed.
- API suite: 55 tests passed.
- Existing tests remain green after the compatibility adjustment.
- No live database, V1 files, source CVs or user records were accessed or modified.

## Stage 1b Step 2 — parser result

- Read-only export of the saved ASSA ABLOY job produced a flat `raw_description` with no line breaks or bullets. The exported fixture is `tests/fixtures/assa_abloy_flattened.txt`; the hand-structured comparison fixture is `tests/fixtures/assa_abloy_structured.txt`.
- The structured fixture now produces 9 responsibilities, 4 required items, 3 preferred items and 1 company-information item. The opening introduction and `Why Join Us` narrative are not used as matching criteria; the 63,000-colleagues statement is retained as company information.
- `What You'll Bring` supplies a required default, while item-level `advantage`, `advantages`, `preferred`, `desirable`, `beneficial` and `highly regarded` wording produces a preferred item. The phrase `as required` does not promote a responsibility to Required.
- Long or multi-heading flattened passages are retained as low-confidence `unclear` review items rather than being silently assigned Required or Preferred. The saved job description is not rewritten.
- Heading detection was tightened so words such as `skills` inside an ordinary sentence do not reset the active section. Generic `What You'll Be Doing` content remains excluded from criteria.

Step 3 correction remapping and Step 4 gated-passage API actions were not started in this pass.

## Not yet implemented

- Full DOM block-preserving canonical import format for all platforms.
- Stable correction remapping by `source_block_id`; current legacy overrides remain criterion-oriented.
- API action for proposed “split by headings”, “ignore passage” and “edit manually” workflows.
- Requirements UI grouping, segmented filters and gated-passage review card matching the mockups.

These remaining items should be implemented as the next Stage 1 slices. The current changes are backward-compatible metadata and deterministic analysis improvements; they do not alter suggestions, tailoring, evidence scoring, DOCX export, Overview or Jobs behavior.

## Read-only fixture export

The V2 application reads its database from `AIJA_V2_DB_PATH` when that environment variable is set. If it is not set, the default is `%LOCALAPPDATA%\\AI Job Assistant v2\\development.db` on Windows, or the platform equivalent of the local application-data directory. Do not guess the path: use the path shown by the running V2 API configuration or provide it explicitly.

The helper `scripts/export_job_description.py` opens SQLite with `mode=ro`, does not run migrations, and does not create or modify a database. Example:

```powershell
python scripts/export_job_description.py "C:\\explicit\\path\\development.db" --company "ASSA ABLOY" --output tests/fixtures/assa_abloy_flattened.txt
```

If several jobs match, it lists their IDs and writes no export. The user should select a unique title/company search or extend the helper with an ID selector before exporting.
After the listing, export a selected record with `--id N` and the same explicit database/output arguments.
