# Current state

## Implemented

- Separate sibling Git repository with React + TypeScript and FastAPI.
- Independent environment-based configuration.
- Guard that refuses the live v1 database path.
- SQLite backup script for an isolated development copy.
- Query-only v1 compatibility adapter with no Streamlit dependency.
- Read-only API for one saved job, its explicit recommended CV, separate measures, explanation, and CV sections.
- V2-owned migration for job/source-hash-scoped tailoring drafts and proposal decisions.
- Exact-passage proposal targeting with explicit supported, needs-input, and ambiguous states.
- Accept, constrained edit, reject, reopen, source comparison, and draft discard actions.
- Responsive two-pane workspace with a document-style preview; it stacks on narrow screens.
- Wider desktop workspace with an independently scrolling long-CV preview.
- Suggestion-quality guardrails that reject cosmetic/rearrangement-only changes and avoid treating a present term as proof of experience depth.
- Append-only suggestion history for user decisions and legacy revalidation, with a visible reason when an older accepted/generated suggestion is reset for review.
- Safe in-place DOCX export for unique, single-run main-document edits, with source/output hashes and an export manifest.
- API and frontend tests for source immutability, draft isolation, unsafe edits, ambiguous targets, persistence, and display behavior.

## Planned, not implemented

- Job intake, company research, tracking, or other full-dashboard pages in React.
- Broader DOCX targeting across multiple runs, tables, text boxes, fields, headers, or footers.
- Automated rendered page-count and pixel-level fidelity gating.
- Rechecking an accepted draft against the job.
- AI generation of new proposals or user-answer workflows for missing evidence.
- Live-data migration.

## Known limitations

- The API reads the current v1 schema from a copied database; future v1 schema changes may require adapter updates.
- Term normalization is a small compatibility port and must be kept in sync deliberately.
- CV sections and the browser preview come from v1 extracted text, not a visual DOCX rendering.
- Current proposals are conservative adaptations of saved v1 suggestions; this slice does not call an AI model.
- User edits may only rearrange or clarify factual words already present in the verified source passage.
- DOCX export is deliberately unavailable for duplicate passages, cross-run changes, tables, text boxes, fields, headers, footers, and other unsupported structures.
- Visual rendering was not completed in the bundled verification runtime because LibreOffice is unavailable; structural OOXML fidelity is verified, but page-level visual equivalence is not yet claimed.
- Staleness detection is conservative and does not recompute v1's complete recommendation fingerprint.
- The screen opens a job by numeric query parameter and has no job picker yet.

## Verification status

- API: 19 focused tests pass for saved-data loading, missing records, response-field safety, live-database refusal, source immutability, source-hash isolation, meaningful versus cosmetic edits, partial-evidence handling, history-preserving legacy-row repair, accept/reject/reopen state, ambiguous and cross-run targets, DOCX export, persistence, and discard behavior.
- Frontend: 2 focused interaction tests pass for loading, separate measures, term states, before/after wording, acceptance, preview state, and visible legacy-review explanations.
- Frontend production build passed with Vite 8.4.0; `npm audit --audit-level=high` reported 0 vulnerabilities.
- Isolated development database: the initial SQLite backup passed integrity, foreign-key and manifest-hash checks. The development copy now intentionally differs from that original hash because it contains v2-owned draft tables. A post-feature comparison confirmed that the copied source-profile IDs and SHA-256 hashes of every source CV text/file still equal the verified backup; both databases pass `PRAGMA integrity_check` and `foreign_key_check`.
- Real DOCX package check: source SHA-256 `c0cb837081e2cd97d46f75b2bb418fd3b9d78665dd87b9518a2500680aaf2d34`; a localized test edit changed only `word/document.xml`, preserved the package part list and all paragraph/run property XML, and left the source hash unchanged. The actual DNS paragraph spans two styled runs, so the current exporter correctly reports a cross-run edit as unsupported.
- Live v2 check: the browser rendered the real saved job with DNS and VPN both in `Needs your input`, 0 accepted changes, and the DOCX download disabled. The corrected state survived reload, browser console warnings/errors were empty, the wider desktop layout was balanced, and the page stacked cleanly at 430px.
- V1 regression: all 254 existing unit tests passed against a disposable database, and the untouched Streamlit app returned `ok` from its health endpoint on port 8512 using another disposable database.
- Desktop and a 430px viewport were inspected. The review and preview stack into one readable column at the narrow breakpoint.

## Next task

Implement the read-only inspection phase in `docs/CROSS_RUN_DOCX_EDITING_SPEC.md`. Cross-run and other unsupported structures remain blocked until the structural and visual verification gates pass.

## How to verify

```powershell
# API tests
.\.venv\Scripts\python -m unittest discover -s api\tests -t api -p "test_*.py" -v

# Frontend test and production build
Set-Location frontend
npm test
npm run build

# Local services
.\.venv\Scripts\python -m uvicorn app.main:app --app-dir api --reload --port 8765
Set-Location frontend
npm run dev
```

Open `http://localhost:5173/?job=1`, start or reopen the draft, accept a supported proposal, compare the working and source previews, and reload to confirm persistence.
