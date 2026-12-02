# Current state

## Implemented

- Separate sibling Git repository with React + TypeScript and FastAPI.
- Independent environment-based configuration.
- Guard that refuses the live v1 database path.
- SQLite backup script for an isolated development copy.
- Query-only v1 compatibility adapter with no Streamlit dependency.
- Read-only API for one saved job, its explicit recommended CV, separate measures, explanation, and CV sections.
- Responsive read-only frontend with loading, stale, and unavailable states.
- API and frontend tests for the delivered slice.

## Planned, not implemented

- Job intake, company research, tracking, or other full-dashboard pages in React.
- V2-owned migrations and write models.
- CV proposals, accept/edit/reject actions, job-specific versions, or rechecking.
- DOCX targeting, patching, rendering, or export.
- Live-data migration.

## Known limitations

- The API reads the current v1 schema from a copied database; future v1 schema changes may require adapter updates.
- Term normalization is a small compatibility port and must be kept in sync deliberately.
- CV sections come from v1 extracted text, not the visual DOCX structure.
- Staleness detection is conservative and does not recompute v1's complete recommendation fingerprint.
- The screen opens a job by numeric query parameter and has no job picker yet.

## Verification status

- API: 6 focused tests passed on 2 December 2026. They cover saved-data loading, missing jobs, missing recommendations, unavailable CVs, response-field safety, and the live-v1-database guard.
- Frontend: 1 loading/display test passed on 2 December 2026.
- Frontend production build passed with Vite 8.4.0; `npm audit --audit-level=high` reported 0 vulnerabilities.
- Isolated development database: SQLite `integrity_check` is `ok`, foreign-key check has 0 violations, and the database SHA-256 matches its manifest. It contains 1 job, 1 resume profile, and 1 saved recommendation.
- Live v2 smoke check: the API returned the saved recommendation for job 1 and the browser rendered the job, recommended CV, separate evidence and term-detection measures, explanation, and nine read-only CV sections.
- V1 regression: all 254 existing unit tests passed against a disposable database, and the untouched Streamlit app returned `ok` from its health endpoint on port 8512 using another disposable database.
- The desktop browser layout was inspected. Responsive narrow-screen behavior is implemented in CSS but was not separately inspected on a physical mobile browser.

## Next task

Add the first v2-owned persistence slice: create an immutable source-CV reference and a job-specific version that can be saved and reopened, without editing DOCX content yet.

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

Open `http://localhost:5173/?job=1` and confirm the recommendation and two measures remain visibly distinct.
