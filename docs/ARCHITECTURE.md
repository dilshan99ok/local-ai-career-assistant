# Architecture

## Implemented

```text
React + TypeScript (Vite)
  frontend/src/App.tsx
  frontend/src/Dashboard.tsx
          │ jobs, persistent intake, review + studio actions
          ▼
FastAPI
  api/app/main.py
  api/app/job_intake.py
  api/app/job_analysis.py
  api/app/recommendation.py
  api/app/repository.py
  api/app/v1_compat.py
  api/app/tailoring.py
  api/app/tailoring_policy.py
  api/app/prompts/tailoring_suggestions.md
  api/app/docx_export.py
  api/app/migrations.py
          │ read-only source queries + v2-owned draft writes
          ▼
Isolated v2 development database
  copied from the verified v1 backup with SQLite backup API
```

`api/app/config.py` rejects a configured database path that resolves to the live v1 database. The API selects only safe text columns and never returns source-file BLOBs, raw model responses, pipeline traces, or stored result JSON.

`v2_tailoring_drafts` is uniquely keyed by job, recommended profile and source-text hash. `v2_tailoring_suggestions` stores the exact original passage, target location, evidence, proposal and action state. `v2_tailoring_suggestion_history` stores append-only pre-change snapshots for user actions and automatic legacy revalidation. `v2_tailoring_exports` records source/output hashes and the applied-target manifest. Foreign-key cascade removes only a discarded draft's v2-owned proposals, history and export records. Source rows in `resume_profiles` are never updated.

`v2_job_intakes` owns pre-confirmation URL/paste workflow state. URL and paste both produce the same editable normalized fields. Confirmation inserts one saved `jobs` row and records its ID on the intake; repeated confirmation returns that same ID. URL retrieval is isolated in `api/app/job_intake.py`, validates public resolved addresses before every request and redirect, and applies strict time, redirect and response-size limits.

`api/app/job_analysis.py` provides the Milestone 1 role-independent analysis adapter. It derives criteria strength, locations/work arrangement, and precise work-rights categories from the saved job description without job-family branches. Migration 5 creates `v2_job_analysis`, keyed by saved job ID, with the source hash, extracted analysis, separate detail overrides, and separate analysis overrides. Reanalysis replaces extracted values while retaining user overrides; the API and UI label corrected results as user-confirmed.

The jobs list uses server-side query parameters for search, state, work arrangement, application status and sort. `GET /api/cvs` exposes only CV metadata, and `GET /api/jobs/{job_id}/research` exposes saved official-site and finding provenance without raw document bytes or model diagnostics. The `/jobs/{job_id}/cv` screen is a read-only recommendation review over the existing `StudioSnapshot` contract; alternative-CV selection and rerunning a review remain separate work. These are read surfaces over the isolated V2 database/compatibility snapshot; research mutation and discovery remain separate work.

Newly confirmed jobs are analysed and passed to `api/app/recommendation.py`, which ranks all available source CVs using job-derived required-criterion token evidence and separate term coverage. The selected result is stored in `v2_cv_recommendations`; it is V2-owned metadata only, and the source profile rows and document BLOBs remain unchanged. `POST /api/jobs/{job_id}/recommendation` explicitly reruns this deterministic recommendation.

## V1 compatibility adapter

The adapter reads the verified v1 tables directly rather than importing `App/app_utils/database.py`, because that module owns schema initialization and writes. Two small pure behaviours were adapted:

- Skill alias normalization and term overlap from `Scripts/skill_taxonomy.py` and `Scripts/job_fit.py`.
- CV section parsing from `Scripts/draft_workflow.py`.

No Streamlit module or session state is imported. Compatibility code and schema assumptions are isolated in `api/app/v1_compat.py` and `api/app/repository.py`.

## Read contract

The API uses the saved recommendation's `selected_profile_id`. It never substitutes the table profile ID, ranking leader, or another available CV. Missing job, recommendation, or selected CV records return explicit error codes. Staleness is reported when the checklist version differs, the review is incomplete, identities conflict, or a source was updated after the review.

## Proposal safety

`api/app/prompts/tailoring_suggestions.md` is the versioned, role-independent purpose and rule set. `api/app/tailoring_policy.py` loads it and builds a complete generation context for every draft from the actual saved job description, selected CV, extracted criteria, assessments, evidence passages and job-derived terms. The current implementation is deterministic and does not call an AI model, but this context is the single input contract for proposal generation and a future model adapter.

The proposal adapter ranks all saved criterion assessments by the current job's own requirement type, then evidence status, rather than considering only the short saved-v1 suggestion list. It contains no job-family or technology branches. Evidence must identify one actual parsed CV item; duplicate targets are marked ambiguous. A proposal may make that passage more direct or scannable even when the assessment is partial, but its factual content must remain a subset of the verified source passage and claim-boundary terms such as `lab`, `simulated`, `assisted`, and `basic` must remain. The assessment itself is not upgraded. Identical, punctuation/case-only, word-rearrangement-only, duplicate-target, and unsupported proposals are rejected. Related evidence that cannot support a safe rewrite can produce an optional clarification question; no wording is drafted from absent evidence. User edits are rejected if they add factual tokens absent from the verified source passage. Older generated rows are reconciled on load without replacing rows that have user decisions or history. Unsupported accepted rows return to pending without overwriting a genuinely distinct user edit; the complete prior row is saved to history and the returned card explains the reset.

## DOCX export safety

`api/app/docx_export.py` opens the stored source DOCX in memory and locates an exact, unique paragraph in `word/document.xml`. An edit is exportable only when its changed span is contained within one ordinary `w:t` node and is not inside a table, text box, field, header, footer, or ambiguous duplicate passage. The exporter replaces only that text node, keeps all other package parts unchanged, verifies paragraph/run property hashes, records a manifest, and streams a new file. It never updates the source BLOB.

## Planned architecture

`docs/DASHBOARD_WORKFLOW_SPEC.md` defines the route and model boundaries. Its shell, job-list, unified-intake, saved-job-analysis and read-only CV recommendation review slices are now implemented; alternative CV selection, employer research mutation and broader review operations remain planned. New services remain framework-independent and use v2-owned migrations where transient or workflow state is required. Source-v1 reads stay behind adapters until a deliberate migration is approved.

The proposed intake separates acquisition, extraction, analysis and confirmation. A persisted intake retains original URL, pasted fallback text, normalized fields and provenance; idempotency prevents duplicate save or analysis. URL and paste converge before job confirmation.

Later slices will also expand safe DOCX targeting across supported multi-run text, add a bundled rendered page-count/visual fidelity gate, and recheck exported versions against the job. The on-screen preview remains extracted-text based and is explicitly labelled as a content preview rather than a rendering of the source DOCX.
