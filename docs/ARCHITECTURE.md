# Architecture

## Implemented foundation

```text
React + TypeScript (Vite)
  frontend/src/App.tsx
          │ GET /api/jobs/{job_id}/studio
          ▼
FastAPI
  api/app/main.py
  api/app/repository.py
  api/app/v1_compat.py
          │ read-only SQLite URI + PRAGMA query_only
          ▼
Isolated v2 development database
  copied from the verified v1 backup with SQLite backup API
```

`api/app/config.py` rejects a configured database path that resolves to the live v1 database. The API selects only safe text columns and never returns source-file BLOBs, raw model responses, pipeline traces, or stored result JSON.

## V1 compatibility adapter

The adapter reads the verified v1 tables directly rather than importing `App/app_utils/database.py`, because that module owns schema initialization and writes. Two small pure behaviours were adapted:

- Skill alias normalization and term overlap from `Scripts/skill_taxonomy.py` and `Scripts/job_fit.py`.
- CV section parsing from `Scripts/draft_workflow.py`.

No Streamlit module or session state is imported. Compatibility code and schema assumptions are isolated in `api/app/v1_compat.py` and `api/app/repository.py`.

## Read contract

The API uses the saved recommendation's `selected_profile_id`. It never substitutes the table profile ID, ranking leader, or another available CV. Missing job, recommendation, or selected CV records return explicit error codes. Staleness is reported when the checklist version differs, the review is incomplete, identities conflict, or a source was updated after the review.

## Planned architecture

Later slices will add v2-owned tables and services for immutable source CVs, job-specific versions, proposal decisions, structural DOCX targets, validated package edits, and exact-version rechecks. Those services are not implemented in this foundation.
