# Architecture

## Implemented

```text
React + TypeScript (Vite)
  frontend/src/App.tsx
          │ studio snapshot + draft/proposal actions
          ▼
FastAPI
  api/app/main.py
  api/app/repository.py
  api/app/v1_compat.py
  api/app/tailoring.py
  api/app/docx_export.py
  api/app/migrations.py
          │ read-only source queries + v2-owned draft writes
          ▼
Isolated v2 development database
  copied from the verified v1 backup with SQLite backup API
```

`api/app/config.py` rejects a configured database path that resolves to the live v1 database. The API selects only safe text columns and never returns source-file BLOBs, raw model responses, pipeline traces, or stored result JSON.

`v2_tailoring_drafts` is uniquely keyed by job, recommended profile and source-text hash. `v2_tailoring_suggestions` stores the exact original passage, target location, evidence, proposal and action state. `v2_tailoring_suggestion_history` stores append-only pre-change snapshots for user actions and automatic legacy revalidation. `v2_tailoring_exports` records source/output hashes and the applied-target manifest. Foreign-key cascade removes only a discarded draft's v2-owned proposals, history and export records. Source rows in `resume_profiles` are never updated.

## V1 compatibility adapter

The adapter reads the verified v1 tables directly rather than importing `App/app_utils/database.py`, because that module owns schema initialization and writes. Two small pure behaviours were adapted:

- Skill alias normalization and term overlap from `Scripts/skill_taxonomy.py` and `Scripts/job_fit.py`.
- CV section parsing from `Scripts/draft_workflow.py`.

No Streamlit module or session state is imported. Compatibility code and schema assumptions are isolated in `api/app/v1_compat.py` and `api/app/repository.py`.

## Read contract

The API uses the saved recommendation's `selected_profile_id`. It never substitutes the table profile ID, ranking leader, or another available CV. Missing job, recommendation, or selected CV records return explicit error codes. Staleness is reported when the checklist version differs, the review is incomplete, identities conflict, or a source was updated after the review.

## Proposal safety

The proposal adapter requires saved direct evidence to match exactly one parsed CV item. Duplicate targets are marked ambiguous. Identical, punctuation/case-only, and word-rearrangement-only proposals are rejected as cosmetic. Partial or related evidence produces a question, not a claim. User edits are rejected if they add factual tokens absent from the verified source passage. Older generated rows are revalidated on load; unsupported accepted rows return to pending without overwriting a genuinely distinct user edit. Before a legacy reset, the complete prior suggestion row is saved to history and the returned suggestion carries a visible review note explaining the reset.

## DOCX export safety

`api/app/docx_export.py` opens the stored source DOCX in memory and locates an exact, unique paragraph in `word/document.xml`. An edit is exportable only when its changed span is contained within one ordinary `w:t` node and is not inside a table, text box, field, header, footer, or ambiguous duplicate passage. The exporter replaces only that text node, keeps all other package parts unchanged, verifies paragraph/run property hashes, records a manifest, and streams a new file. It never updates the source BLOB.

## Planned architecture

Later slices will expand safe targeting across supported multi-run text, add a bundled rendered page-count/visual fidelity gate, and recheck exported versions against the job. The on-screen preview remains extracted-text based and is explicitly labelled as a simplified content preview rather than a rendering of the source DOCX.
