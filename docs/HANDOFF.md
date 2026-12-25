# Stage 1b requirements-analysis handoff

## Company research to Cover Letter Studio

Use the job company endpoint's `brief` for letter preparation. Only `brief.sources` contains selected findings. Recheck previous or stale sources, keep web excerpts as untrusted data, and never infer a client from the agency. A topic reference points to a CV section to review. Verify the original example and any lab or work qualifiers before drafting. Skip unsupported topics. Keep company search independent of private CV and application data.

Use the applicant's saved interest and contribution to introduce them in warm, straightforward Australian English. Explain what draws them to the work and what they could do for the team. Use one concrete example to make the case for hiring them. Avoid a career chronology, generic praise and invented motivations. No letter is generated as part of company research.

Before rollback, stop V2 and preserve the current database. Restore a verified pre-migration copy to a separate V2 path with the corresponding schema 15 build. Check integrity and health before switching paths. A pre-migration copy lacks subsequent changes.

The Studio uses POST /api/jobs/{id}/draft/optimise with the saved profile model and usage budget. Earlier tag-only privacy notes apply to the legacy refine route. The new explicit action sends filtered CV and job excerpts. Validate with synthetic fixtures and mocked provider responses.

## Direction change

Further work must be corpus-driven and role-independent. No company name, job title or fixture phrase may be added to parser code or prompts. A parser change needs a one-sentence general justification and must be checked across at least three different layouts. The ASSA ABLOY and Data3 fixtures are evaluation inputs, not target counts.

## Implemented in this pass

- Added `tests/corpus/labels.json` and corpus documentation. The harness currently references the existing structured ASSA ABLOY fixture and a sanitized Data3 fixture; hand-labelled items are still empty until the requested larger corpus is supplied.
- Added `scripts/eval_requirements.py`. It reports items, text coverage, explicitly excluded items, gated items/rate and label agreement, with development rows first and holdout rows last.
- Added corpus property tests for source provenance, oversized-item gating, company classification and fixture-specific-string scanning.
- Changed the optional checklist provider contract to send deterministic numbered blocks and require one structured model item per block containing only `block_id`, type, strength and a summary of at most 120 characters. Source text is reconstructed locally.
- Validation rejects unknown, duplicate or skipped block IDs and overlong summaries. A failed model contract falls back to the conservative rule classifier and records `method=rules`, `fallback=model_validation_failed` and the configured model name. Successful model analysis records `method=model` and the model name.
- Oversized and multi-heading source blocks are forced to low-confidence review regardless of model output.

## Current evaluation

With the two available development postings and no hand labels yet:

```text
set  posting     items  coverage  excluded  gated  gated_rate  agreement
dev  assa_abloy  17     0.643     0         0      0.0         0/0
dev  data3       8      0.562     6         6      0.75        0/0
```

These are structural results only; they are not a quality claim. No holdout postings exist yet, so no holdout result is reported.

## Verification

- Focused corpus, parser, extraction and Stage 1b action tests: 24 passed.
- Full API suite: 60 passed.
- No UI, tailoring, suggestions, scoring, DOCX, Overview or Jobs work was performed.
- No V1 files, source CVs, live records or live databases were modified.

## Waiting for next input

Add 12–15 corpus postings and `labels` entries, marking 4–5 as `holdout: true`. Development rules and prompts must be changed only against non-holdout postings. After the corpus is supplied, run the evaluation harness, report development results first and holdout results last, then decide whether the parser is ready for Stage 1c.

## Stage 2 Part 1 backend additions

- `GET /api/jobs` now accepts `page`, `page_size`, `field` and `follow_up` sorting while preserving existing filters and response fields. The response total is the filtered total before pagination.
- Migration 10 adds nullable `jobs.field`; it is manual-only and accepts Networking, Cloud, Cybersecurity, IT Support or Other. Job updates persist it without changing the analyser.
- `state_conflict(location, stored_state)` is a pure helper. Job list/detail responses expose `state_conflict` without changing stored state.
- Job detail responses expose the latest V2 application follow-up date and contact name, role, email and phone. Contact ownership remains in `v2_applications` and existing application PATCH routes remain the write path.
- Focused Stage 2 backend tests pass; full API suite: 62 tests passed.

The Overview, Jobs and job-detail visual redesign has not started yet. Tailoring contents, requirements extraction, Add Job, suggestions, scoring and DOCX behavior were not changed.

## Task 5 Part A: job-detail detection and provenance

- Step 0b reminder lifecycle coverage is committed separately in `9699f91`; the three added frontend tests pass.
- Added shared, role-independent job-detail vocabularies and conservative detectors for Australian state, work arrangement and field. Ambiguous evidence remains unknown rather than being guessed.
- Added additive `jobs.arrangement_source`, `jobs.field_source` and `jobs.state_source` columns. Existing rows are unchanged; explicit PATCH edits are marked `user` and detected applications are marked `auto`.
- Job intake now fills only empty state, arrangement and field values from the stored posting. Existing values are not overwritten. The allowed field vocabulary now includes `Infrastructure and Systems`.
- Added read/propose route `POST /api/jobs/{job_id}/detect-details` and explicit apply route `POST /api/jobs/{job_id}/apply-detected-details`. Apply has no payload and only fills currently empty fields.
- Job detail responses now include `application_id`, `has_application`, and provenance fields. Contact read/write remains on `PATCH /api/applications/{application_id}` with `contact_name`, `contact_role`, `contact_email`, and `contact_phone`.
- Verification: API suite 77 tests passed; frontend suite 30 tests and production build passed. No live database was opened or changed. Browser verification was not performed.

## OPS1 local run

- Added production-style frontend serving from the API, with client-route fallback and a clear 503 response when `frontend/dist` is absent. API routes remain registered before the fallback.
- `/api/health` now includes the API version. `scripts/start_app.ps1` binds Uvicorn to `127.0.0.1`, respects `AIJA_V2_DB_PATH`, performs timestamped backup/rotation housekeeping, avoids duplicate healthy starts, writes a PID file, and supports `-Open`.
- Added scoped stop, Task Scheduler install/uninstall dry runs, desktop shortcut creation, and `docs/RUNNING.md`.
- Verification: API suite 79 passed; frontend suite 30 passed; frontend build passed; all five PowerShell scripts passed the parser. No app process was started, no scheduled task was created, and no real database was opened.

## OPS1b backup and bind safety

- Moved database backup/rotation into `scripts/backup_database.ps1` with explicit database and backup-folder parameters. It only considers the exact `development_YYYYMMDD_HHMM.db` pattern inside the adjacent backup folder, uses literal paths, preserves unrelated files, and retains the newest ten matching backups plus sidecars.
- `scripts/start_app.ps1` calls the helper and continues with a warning if backup creation fails. A matching manual filename is intentionally treated as an application backup and can be rotated out once it is older than the newest ten.
- Added temporary-folder tests for keep-10, unrelated-file preservation, recent-backup skipping and copy failure. Added static assertions for localhost binding and non-wildcard CORS configuration.
- Verification: API suite 82 passed; frontend suite and build remain unchanged from OPS1. All PowerShell scripts, including the backup helper, pass syntax parsing. No app process, scheduled task or real database was used.

## Known environment limits

- PowerShell test subprocesses are invoked with `-ExecutionPolicy Bypass` so the backup tests can run in restricted local environments.
- Machines with a stricter host policy may still block PowerShell scripts before the script starts; in that case the affected subprocess tests report the PowerShell policy error rather than a backup-script assertion failure.

## CV Library Part A

- Added additive CV-pool storage (`v2_cv_pool`, `v2_cv_versions`) with active/archived status, category, primary selection, version metadata, parse status and section counts. Existing `resume_profiles` are mirrored without changing their values; legacy schemas without `source_file` remain supported.
- Added read-only pool/list/detail/preview/download routes plus upload, metadata update and delete routes. DOCX uploads are validated for size, ZIP structure, macros and entry count; extracted text is parsed into sections and the original bytes are stored outside the repository. Duplicate labels and content hashes are rejected, referenced CVs cannot be deleted, and response/log data excludes CV text and storage paths.
- Job detail now exposes a read-only `default_cv` summary selected by the job field's active primary CV. Recommendation ranking ignores archived pool entries.
- Verification for this Part A: synthetic DOCX API coverage is in `api/tests/test_cv_library.py`; frontend contract coverage is in `frontend/src/CvLibraryPartATest.test.ts`. No live database or real CV was used.

## CVLIB1-fix

- `default_cv` is now returned only when the job has a non-empty field, an active primary in that exact category, and no saved recommendation; archived, non-primary and uncategorised candidates are excluded (`api/app/job_intake.py:806-811`).
- Migration 13 creates an idempotent partial unique index for active primaries and clears duplicate legacy primaries before creating it (`api/app/migrations.py:188-235`). Primary swaps clear the prior primary in the same repository transaction (`api/app/cv_library.py:167-176`).
- Replacement keeps the category and primary flag, rejects duplicate content hashes, creates a version row, and retains the newest five versions (`api/app/cv_library.py:179-198`). Download accepts `version`; unknown versions return 404 (`api/app/main.py:178-181`, `api/app/cv_library.py:219-242`).
- Preview masking covers email, common Australian/US phone forms, profile URLs, PO boxes and common street suffixes (`api/app/cv_library.py:212-217`). Known gaps remain for unusual international numbers, nonstandard address formats, and obfuscated URLs.
- CV text is not sent to an external provider by the current CV features. The audit searched `checklist_provider.py`, `job_analysis.py`, `recommendation.py`, `tailoring.py`, `repository.py`, `main.py` and `cv_library.py`; the OpenAI checklist provider sends job-description blocks only (`api/app/checklist_provider.py:26-37`).
- The frontend Part A contract test was renamed to `frontend/src/cvLibrary.constants.test.ts`; it covers the shared category vocabulary and a null default-CV contract. No UI was changed.

## OPS1c backup test coverage

- `api/tests/test_ops.py` now has dedicated coverage for exact backup-file cleanup, newest-file retention by file modification time, invalid backup-folder handling, the 12-hour skip rule and copy-failure preservation. Tests use temporary folders only.
- The invalid-folder tests currently expose a production-script gap: the existing helper creates a missing folder and accepts an outside folder instead of warning and doing nothing. The script was intentionally not changed in this test-only task.

## OPS1d backup folder safety

- `scripts/backup_database.ps1` now accepts only the real `backups` child directory beside the configured database. Empty, missing, sibling, differently named, `..`-containing and reparse-point paths are rejected before any creation, copy or deletion.
- Cleanup revalidates each candidate path, skips reparse points and never removes directories. `start_app.ps1` records rejected-backup warnings in `app.log` and continues starting.
- Added dedicated tests for sibling and parent-segment rejection plus valid end-to-end database/WAL/SHM backup creation. Focused OPS tests: 13 passed.

## Test reliability rules

- Every report must include the result of `npm run build`.

- Tests must not depend on the real date or clock; use an injected provider, a mocked clock or fake timers.
- Every test subprocess must use a timeout and a non-interactive stdin configuration.
- Test reports must list every failing or hanging test by its exact name; failures must not be described only as existing or unrelated.

## TASK STATE2 — cache policy and canonical state

- API responses are marked `no-store`; SPA HTML and client routes are `no-cache`; hashed `/assets/` files are immutable for one year. A production-only frontend poll checks `/api/health` on focus and every 60 seconds and shows a quiet reload banner when the version changes; it never reloads automatically.
- State reads use only `jobs.state_territory`; analysis overrides are not a second source. A usable location wins over unrelated description mentions, while description fallback requires labelled location evidence or a postcode. Migration 12 copies legacy `state`/`state_name`/`state_region` values only into empty canonical state columns and never overwrites existing values.
- Focused API checks cover location-priority detection and cache headers. Full frontend Vitest/build execution remains blocked in this OneDrive checkout by Vite's `node_modules/.vite-temp` EPERM; TypeScript checks pass. Browser screenshots remain outstanding: a stale-version banner after a mocked health-version change, a Melbourne import with empty state, and a job page after applying state.

## LAYOUT1 wide-screen polish

- Shared page width now uses `--content-max`: dashboard pages expand from 1120px to 1320px, 1520px and 1680px at wider desktop breakpoints; job details and forms remain capped at 1320px and the Add job dialog remains 720px.
- Needs-attention actions remain a single nowrap flex row on desktop and tablet layouts. BarRow labels widen to 190px from 1500px upward.
- Visual screenshots remain to be checked at 1280px, 1920px and 2560px for Overview, Jobs, Applications, a job page and the Add job dialog.

## JOBPAGE1 one-page application surface

- Applications list rows now link to the saved job, Overview no longer shows the separate Open action, and Add contact targets `/jobs/{job_id}?edit=contact`.
- The job page now renders an Application card for status and notes, with reminder controls and application deletion confirmation. The legacy `/applications/{id}` route redirects to the owning job while preserving its query string.
- The standalone application editor component remains in the bundle for the existing `/jobs/{id}/application` compatibility route and still needs a later dead-code cleanup after that route is retired.
- Browser verification and focused job-page interaction tests remain outstanding; use Overview Needs attention, Applications, job page with Application card, delete confirmation, and Add contact landing as screenshot checks.

## JOBPAGE1b verification

- Added ten focused Application-card tests in `frontend/src/JobPage1.test.tsx`; the frontend suite now passes 78 tests across 10 files.
- The legacy `/applications/{id}` redirect and the `/jobs/{id}/application` compatibility path were checked. The standalone editor remains exported for compatibility and is not yet deleted.
- API unittest discovery passes 115 tests and exits in about 32 seconds on two consecutive runs when the diagnostic `faulthandler.dump_traceback_later()` watchdog is cancelled after the suite. Without cancelling that diagnostic watchdog, the test results print `OK` but the Python process remains alive; no application thread, server or file handle was identified as leaking.

## JOBPAGE1c menu and legacy-route cleanup

- Added shared `useMenuDismiss` behavior for reminder More menus and the follow-up date popover. It closes on outside pointer-down, Escape, Tab, item selection and opens only one menu/popover at a time; Escape returns focus to the trigger and arrow keys move between menu items.
- Application-card deletion now lives in the same More menu as reminder actions. The old standalone application editor component was removed; both `/applications/{id}` and `/jobs/{id}/application` now redirect to the one-page job view while preserving the query string where applicable.
- Job/application row links remain real links, with empty-row activation and interactive controls kept separate. Contact edit mode remains `/jobs/{id}?edit=contact`.
- Added 15 focused frontend tests covering shared dismissal, accessibility state, date-popover cancellation, row/card invariants, route cleanup and recruiter focus. Frontend verification: 93 tests passed; API verification: 115 tests passed; `npm run build`: passed. Browser screenshots remain outstanding.

## Application follow-up spacing

- Added more vertical separation and a divider before the follow-up controls in the job-page Application card. Reminder behavior and layout elsewhere are unchanged.

## Task 5G — Apply details and job-page layout fixes

- The apply endpoint was reproduced against a temporary database with a Gold Coast/QLD job. Applying detected fields returned a serialisable job detail, and subsequent detail, list and dashboard-summary requests all returned successfully. The page failure was frontend state handling: action failures reused the initial-load error state, which rendered the full-page error branch.
- Job-detail load errors are now separate from action errors. Apply failures stay inside the Detected details panel with Retry; a successful apply followed by a refresh failure reports `Details were saved, but the page could not refresh.` with Refresh. Empty HTTP errors include their status and action label.
- Apply selected is disabled with no checked changes and while applying. Recruiter validation errors sit under Email/Phone, general save errors sit above a separate side-by-side action row, and the read-only Job details card no longer duplicates recruiter data.
- Focused API tests: 19 passed. Full API suite: 105 passed. Full frontend suite: 61 passed; production build passed. Browser verification remains outstanding.

## Task 5D: field evaluation setup

- Added `tests/corpus/field_labels.csv` with the required columns. It currently has no labelled postings because no text files are present in `tests/corpus` yet.
- `scripts/eval_field_detection.py` now reads that CSV, ignores empty labels, and prints only counts plus filename/expected/detected/reason rows. The rules-only run completed with `correct=0`, `wrong=0`, `blank=0` because the template is empty.
- Added `docs/EVALUATION.md` with rules-only and explicit model-run commands, cost/privacy notes, and the allowed field vocabulary. Corpus README now requires public job-posting text only.
- Verification: API suite 91 passed; frontend suite 30 passed; frontend build passed. No model run, database access or app start occurred.

## Task 5 Part A2: detection contracts and conservative fallback

- Arrangement detection now returns `Unknown` when remote and on-site wording conflict without an explicit hybrid signal. Explicit hybrid wording and a bounded office-day phrase still return `Hybrid`.
- Field detection first checks the title, then uses strictly highest description keyword counts. Ties remain unknown. The hosted provider path uses the existing OpenAI Responses endpoint when both `AIJA_V2_CHECKLIST_MODEL` and `OPENAI_API_KEY` are set; only title and a sanitized first 2000 characters of description are sent. Invalid or low-confidence model output falls back to rules.
- `POST /api/jobs/{job_id}/detect-details` now returns per-field preview objects and retains legacy proposed flat keys:

```json
{
  "field": {"current": null, "current_source": null, "proposed": "Cloud", "reason": "title field evidence", "method": "rules", "confidence": "high", "will_change": true, "would_overwrite_user_value": false},
  "work_mode": {"current": "Hybrid", "current_source": "user", "proposed": "Hybrid", "reason": "hybrid or mixed workplace wording", "method": "rules", "confidence": "high", "will_change": false, "would_overwrite_user_value": false},
  "state_territory": {"current": null, "current_source": null, "proposed": "VIC", "reason": "explicit state or postcode", "method": "rules", "confidence": "high", "will_change": true, "would_overwrite_user_value": false},
  "proposed_field": "Cloud", "proposed_work_mode": "Hybrid", "proposed_state_territory": "VIC"
}
```

- `POST /api/jobs/{job_id}/apply-detected-details` accepts `{ "fields": ["field", "work_mode", "state_territory"], "overwrite_user_values": false }`. It fills empty/auto values by default, optionally overwrites listed user values, never clears with null, and returns `JobDetail`. Unknown jobs return 404.
- Verification: focused job-detail tests 9 passed; full API suite and frontend verification remain required before final release reporting.

## Task 5C: hybrid model field detection

- `AIJA_V2_DETAILS_MODEL` takes precedence for detail detection; `AIJA_V2_CHECKLIST_MODEL` is the fallback model setting. With neither setting, or without `OPENAI_API_KEY`, field detection remains rule-based.
- State and work-arrangement detection never call the model. Field detection uses a high-confidence title result directly; ties, no-result and lower-confidence rule results may call the hosted OpenAI Responses provider.
- Provider input is limited to the title and the first 2000 characters of a redacted description. Email addresses, phone numbers and contact/recruiter/notes lines are removed before the call. Calls use a 10-second timeout, at most one retry, and an in-memory hash cache.
- Model results are accepted only for an allowed field with high or medium confidence. Invalid, low-confidence, timeout and provider-error results fall back to rules with a non-content reason. Detection logs contain only job id, field name, method and result value.
- Added `scripts/eval_field_detection.py`. Default execution is rules-only; model evaluation requires explicit `--use-model`. To count model-needed detections, compare the default `rules` output with a deliberate `--use-model` run while keeping credentials out of logs.
- Verification: focused job-detail tests 13 passed; full API suite 88 passed; frontend suite 30 passed; frontend build passed. No model evaluator run and no network model call was made.

## Stage 2 Part 2 UI pass

- Jobs now uses the backend `total`, supports the manual field filter and follow-up sort, and shows the field column plus a non-destructive state-conflict hint.
- Job detail editing now exposes the manual field. Detail display shows field, existing application contact data, and a review notice when location and stored state conflict without changing either value.
- Legacy CV/research/application deep links still resolve to the job Overview route while the old routes remain available; the job tab bar is limited to Overview and Tailor CV.
- Frontend verification: 11 Vitest tests passed and the production TypeScript/Vite build passed using temporary Vite output/cache paths because the synced project directory can reject Vite cache writes.
- No Tailor CV contents, analyser, suggestions, scoring, DOCX, Add Job flow, V1 files, source CVs, live records or live databases were changed.

## Jobs table refinement

- The Jobs table now presents the denser tracking view: Job, Field, Location, Arrangement, Status, Contact, Added, Fit and Next follow-up.
- Contact values come from the latest V2 application record. Missing contact, fit or dates display a dash/Not reviewed rather than fabricated data.
- The API list model now returns date applied, follow-up and contact fields for each job. Existing filters, pagination and row navigation remain intact.
- Verification: API suite 62 passed; frontend suite 11 passed; TypeScript/Vite production build passed.

## Pagination consumer audit and Part 3 follow-up

- `JobsPage` intentionally uses the default paginated response for the table.
- `OverviewPage` now requests `page_size=100` because its saved-job metric and recent-job list need the complete bounded development set; it uses the API `total` for the saved-job count.
- Jobs status-filter options are now the fixed status vocabulary rather than being derived from only the current page. No dropdown silently loses values because of pagination.
- `ApplicationsPage`, job detail, Tailor CV and Research do not consume the list endpoint for their data.
- Added `docs/visual-check.md` because browser inspection was unavailable.

## Stage 2 Jobs-only helper pass

- Commits created before this pass: `ee8d86d` (Stage 1b follow-up), `67f5b81` (Stage 2 backend), `61f902e` (Stage 2 frontend), and `c990f2e` (documentation/other).
- The Jobs table no longer renders a Contact column. Contact data remains available on job detail responses.
- Jobs formatting now has shared location, short-date and due-label helpers. Locations remove country/region words, dates avoid unnecessary years, and missing values use muted presentation.
- Focused frontend formatting tests pass. The Fit column remains because the current list model carries a nullable `fit` value; no default score is generated. Current records without saved fit data display `Not reviewed`.
- Not implemented in this pass: URL-synchronised Jobs filters, sortable clickable table headers/arrows, and the pager UI. The backend pagination remains available and Jobs table behavior was otherwise preserved.
- Browser verification remains unavailable; use `docs/visual-check.md` for the required screenshot state.

## Stage 2 Task 1b — Jobs page finished

- Pager, URL query state, debounced search, filter reset, sortable Job/Added/Next follow-up headers, keyboard row navigation and filtered empty state are implemented.
- Contact and Fit columns are removed from the Jobs table. Fit column returns once best CV score is exposed on the jobs list.
- State-conflict chips include detected and stored state values in a keyboard-focusable tooltip.
- Full API suite: 62 passed. Frontend suite: 15 passed. Production build passed. Browser verification was unavailable.

## Stage 2 Task 1b verification follow-up

- Pager and query-backed filter state are implemented, including debounced search and filtered empty state.
- The Jobs table has real sortable header buttons and active arrows. Descending sort is not yet supported by the existing API ordering contract, so the UI direction indicator is present but backend ordering remains a limitation.
- Fit remains removed from the Jobs table; Fit column returns once best CV score is exposed on the jobs list.
- Focused formatting tests and existing frontend tests pass. A dedicated 31-row pager test and dedicated query read/write test remain not implemented.
## Stage 2 Task 1c — Jobs ordering and query coverage

- Verified by API tests: omitted `order` preserves existing defaults, explicit `asc` and `desc` are accepted for the existing sort keys, and invalid values are rejected.
- Verified by frontend tests: 31-row pagination, disabled first-page Previous, page transitions, filter reset, URL-backed filter/sort/page state, Clear filters, and safe handling of invalid query values.
- Visual check still needed in a browser: Jobs desktop and narrow layouts, header sort arrows/directions, URL reload/back/forward, and the state-conflict keyboard tooltip.

## Stage 2 Task 2 — Overview summary and attention list

- Added read-only `GET /api/dashboard/summary`; its counts, status pipeline, field breakdown and five-row attention result are computed from the full tables, not the paginated Jobs response.
- Overview stat cards and Needs attention now use the summary route. Follow-ups are ordered overdue, today, then soonest upcoming, with contact-empty and refetch-after-follow-up states covered by frontend tests.
- The existing Application pipeline and Recent jobs/Recent applications sections remain on the page for Task 3, and the browser desktop/narrow visual review remains outstanding.

## Stage 2 Task 3 — Overview charts and cleanup

- Added accessible shared BarRow rendering for the fixed application pipeline and sorted applications-by-field chart, including zero-width tracks and field empty states.
- Removed Recent jobs and Recent applications from Overview. Loading now uses stable stat, attention-row and chart skeletons.
- Frontend tests cover BarRow widths, pipeline order, field empty state and removal of Recent cards. Browser desktop/narrow visual review remains outstanding.
- Revalidated without code changes: frontend suite 20 passed, production build passed, and API suite 65 passed. This repeat checkpoint confirms no backend change is needed.

## Stage 2 Task 3b — Overview and Jobs polish

- Upcoming attention dates now use muted text while overdue/today remain red; plain links use the teal accent in visited and unvisited states.
- Jobs controls are width-bounded within the shared content shell, and obsolete Recent-card styles were removed.
- Added tests for zero-job field state, loading skeletons and upcoming-date colour. Verification: API 65 passed, frontend 22 passed, build passed. Browser visual verification remains outstanding.

## Stage 2 Task 3c — Small visual fixes

- Filled teal anchor buttons are excluded from the global plain-link rule and keep white text in default, hover, focus and visited states. Plain text links remain teal.
- Needs-attention job titles are dark and bold by default, with teal underlining only on hover or keyboard focus. Stat cards remain links; they use the existing keyboard-only focus-visible outline and have no hover outline.
- The Jobs toolbar keeps the arrangement select at 175px, other selects at 150px maximum, and the existing responsive wrapping boundary above/below 900px.
- Added frontend coverage for filled-button/plain-link class boundaries. Full browser visual verification remains outstanding.

## Stage 2 Task 3d — Stat card number colours

- Stat card numbers are explicitly dark in normal and visited link states; the follow-up number is amber only when its count is above zero. Labels remain muted in both states.
- Added Overview coverage for positive and zero follow-up counts and the associated state class. Verification: API 65 passed, frontend 24 passed, build passed. Browser visual verification remains outstanding.

## Task 4 Part A — Follow-up reminder rules

- Added the single `FOLLOW_UP_BUSINESS_DAYS = 5` constant, injectable configured-local-date provider, weekend-safe `add_business_days`, additive nullable `reminder_state`, and status-aware reminder transitions. Existing reminder dates are not backfilled or advanced automatically.
- Routes for the UI: `PATCH /api/applications/{application_id}` accepts `{ "follow_up_date": "YYYY-MM-DD" }` plus the existing application fields and rejects invalid dates with 422; `POST /api/applications/{application_id}/follow-up?expected_date=YYYY-MM-DD` marks the current reminder followed up and schedules the next five-business-day reminder; `DELETE /api/applications/{application_id}/follow-up?expected_date=YYYY-MM-DD` removes it; `POST /api/applications/{application_id}/reminder` sets a five-business-day reminder from today; `DELETE /api/applications/{application_id}/reminder` removes the current reminder. All return the updated application.
- Tests print/verify: Sat 2026-12-05 → Fri 2026-12-11; Sun 2026-12-06 → Fri 2026-12-11; Mon 2026-12-07 → Mon 2026-12-14; Wed 2026-12-09 → Wed 2026-12-16; Fri 2026-12-11 → Fri 2026-12-18; zero days, month/year boundaries and optional holidays are covered. Verification: API 71 passed, frontend 24 passed, build passed.

## Task 4 Part B — Reminder UI

- Step 0: the legacy DELETE follow-up route and DELETE reminder route share removal behavior; PATCH dates activate reminders; local today now defaults to `Australia/Melbourne`; stale follow-up dates return HTTP 409 with a refresh-safe message.
- Overview and Applications now share reminder controls: Mark followed up, keyboard-accessible More menu, Change date with weekday/weekend/past-date feedback, five-business-day shortcut, confirmation before removal, Set reminder, and active/removed/stopped labels. Due labels include weekdays everywhere through the shared helper.
- Added frontend coverage for menu/date/weekend/conflict behavior and Applications reminder states. Verification: API 73 passed, frontend 26 passed, build passed. Browser verification remains outstanding.

## Task 4c — Reminder Undo lifecycle

- Undo is now owned by a shared page-level `ReminderNotice`, not by an application row. Removal refetches immediately while the notice remains for eight seconds, supports one replacement at a time, has a keyboard-reachable close button, restores the exact previous date, and reports Undo failures in the notice.
- Overview and Applications both use the same notice and removal callback. Lifecycle tests cover replacement, successful restore, exact-date PATCH, timeout, and failed Undo. Verification: API 73 passed, frontend 27 passed, build passed. Browser verification remains outstanding.

## Task 5 Part B — Job details UI

- Added reusable `JobDetailsForm` controls for the allowed state, work-arrangement and field values, including `Not set`/`Unknown`, auto-detected source labels and imported arrangement notes.
- Added detection preview and explicit apply/cancel wiring to the existing detect/apply routes. User values require an explicit overwrite checkbox; successful application shows the existing notice without Undo.
- Added inline recruiter/follow-up contact editing through the existing application PATCH route with basic email validation. Add-job review now uses arrangement and field selects while preserving its existing save flow.
- Step 0 backend contracts are covered by API tests and committed separately. Frontend verification: 30 tests passed and build passed. Full API suite: 92 passed; two existing PowerShell-backed ops tests were blocked by the sandbox's `AuthorizationManager` policy. Browser visual verification remains outstanding.

## Task ADD1 — Add job overlay

- Baseline before work: `911ca7a`; frontend 30 tests. Added `AddJobDialog` with a dimmed responsive overlay, keyboard focus containment, body scroll lock, Escape/backdrop/close handling, discard confirmation for edited content, and `/jobs/new` deep-link opening.
- Existing Add Job page remains the child workflow inside the overlay, so its intake/review validation and API behavior are preserved. Add-job entry points on Overview and Jobs now open the overlay; the global click handler also covers the Applications button without changing its page logic.
- Frontend verification: 32 tests passed and build passed. API code/tests were not changed. Browser visual verification remains outstanding.
- Known gap: the legacy child workflow still navigates to its existing review route after extraction and does not yet provide the requested post-save `Job saved` notice/refetch lifecycle inside the overlay. This should be the next focused follow-up.

## Task ADD1b — Finish Add job dialog

- Baseline: `a324b46` with 32 frontend tests. Added navigation-free `AddJobFlow` for URL/text input, loading/cancel, failed-import paste fallback, review and save.
- `/jobs/new` now renders Jobs with the dialog already open. Successful save closes the dialog, emits the shared `job-saved` event, and shows a `Job saved` notice with an `Open job` link. Jobs, Overview and Applications listen to that same event for refetching.
- Dialog now uses one accessible heading, focus/scroll locking, busy-state close protection, discard confirmation, responsive styling and focus-visible controls.
- Verification: frontend 33 tests passed; build passed. API unchanged. Browser visual verification remains outstanding.

## Task ADD1c — Add job dialog cleanup and coverage

- Baseline: `7ebca3c` with 33 frontend tests. Removed the unused legacy `AddJobPage` and its standalone fallback-only styles; `AddJobFlow` remains the dialog workflow and `/jobs/new` remains supported by the Jobs route. The only remaining old review-page reference is `ReviewJobPage`, which is still used for the separate `/jobs/new/{id}/review` compatibility route.
- The dialog’s global Add job click capture now prevents the Applications page button from navigating away. Busy state is included in the dialog key-handler lifecycle, and analysis requests receive the AbortSignal so Cancel actually aborts the request.
- Added mocked tests in `frontend/src/AddJobFlow.test.tsx`: `opens from the Applications Add job button and stays on that page`; `save closes the dialog, triggers the refetch event, and shows Job saved with a working Open job link`; `prevents double save and sends one confirm request`; `ignores Escape and backdrop clicks while analysis is in flight`; `shows discard confirmation for typed input but not for an empty dialog`; `Cancel on the loading step aborts the analysis request`; `shows an analysis error and Retry runs the request again`; `returns focus to the button that opened the dialog`; and `opens /jobs/new over Jobs and closing returns to /jobs`.
- Verification: frontend 42 tests passed (9 new); production build passed. API files/routes and API test totals were not changed. Browser visual verification remains outstanding.

## Task 5 Part B — Job details UI follow-up

- Step 0 backend test commit: `6ecf886`. Added coverage for the exact detect-details preview contract and the read-only `/api/job-details/options` source of truth. The existing backend tests already covered allowed manual values and user provenance, no-change detection protection, provider-call boundaries, and the one-retry timeout fallback. API verification reached 96 tests: 94 passed; two existing PowerShell-backed ops tests remain blocked by the sandbox `AuthorizationManager` policy.
- Job detail editing now keeps the allowed state, arrangement and field values in native selects. Legacy free-text arrangements show `Unknown` plus `Previously saved as: …`; auto-derived values show a muted `Auto` label. Detection preview rows default conservatively, identify `You set this`, disable `No change`, and send only checked fields with overwrite enabled only for checked user-owned rows.
- Contact editing trims values, validates email and phone characters, preserves typed values on failure, disables Save during requests, and saves through the existing application PATCH route. Job detail saves emit the existing `job-updated` refresh event. Header metadata uses the compact city/state label and hides `Unknown` arrangement while retaining state-conflict indication.
- Frontend tests now cover select restrictions, Auto labels, legacy arrangement notes, detection checkbox/default/overwrite behavior, recruiter validation/saving/no-application state, and AddJobFlow review selects. Verification: frontend 50 tests passed; production build passed. Browser verification remains outstanding.
- `ReviewJobPage` is still reachable through the legacy `/jobs/new/{intakeId}/review` route in `frontend/src/App.tsx`; its only visible redirect is the Add job review page’s Back to Add job control. The Add job dialog fully replaces `/jobs/new`, but this separate intake-review compatibility route remains intentionally preserved.

## Task 5F — Job-details save errors and readable failures

- Baseline: `f2ab1c8`, frontend 50 tests; the job-details API test module had 17 tests. The Edit details client was serializing empty state/field selections as empty strings. `JobDetailUpdate.field` accepts only the shared field literals or null, so an empty Field value caused a 422 response; the page then surfaced FastAPI error objects through string coercion.
- `frontend/src/api.ts` now has the shared `formatApiError` helper. It handles strings, FastAPI validation lists, objects, network errors and empty errors; maps paths such as `state_territory` to screen labels; caps validation output at five lines; and never emits `[object Object]`. `updateJob` converts empty/Not set values to null before PATCH.
- Save, detection, apply, recruiter-save and related action failures remain inline because the loaded job state is not replaced. The full job-load error now has a readable message and Retry action. Add job save errors use the same formatter.
- Added frontend tests for all formatter shapes, the exact Field-change payload normalization, and existing action recovery. Added a backend test proving `field: null` is accepted. Focused backend job-details tests: 18 passed. Full frontend suite: 56 passed; build passed.
- The screenshot’s four displayed values were four FastAPI validation-error objects rendered as `[object Object]`; the current client could not reproduce their exact individual `loc/msg/type` values without the original network response. The confirmed root cause was the invalid empty-string representation for an unset Field; the formatter now exposes any remaining validation paths and messages directly.

## Task 5E — Detection accuracy and apply recovery

- Detection rules now keep location evidence ahead of description prose: state abbreviations must be uppercase, full names are accepted, city hints and postcodes are bounded to location text, and conflicting evidence returns no state. Field detection normalises IT/ICT variants, recognises title families, and requires three distinct, clearly leading description keywords before accepting a field.
- Detect-details previews treat a stored value with a missing source as user-owned, never treat `Unknown` or an empty proposal as a change, and default only high/medium-confidence non-overwriting changes to selected. Low-confidence changes remain visible but unchecked.
- Apply-detected-details is covered by a synthetic temporary-database regression that applies all three fields and verifies the detail, list and dashboard refresh routes. Failed apply and failed refresh remain inline on the page; refresh failure reports that details were saved and offers Refresh. Read-only Job details no longer duplicates recruiter contact data.
- Added five generic synthetic field-detection corpus files and labels. Rules-only evaluation: 2 correct, 0 wrong, 3 blank; no model calls were made. The blank results are conservative outcomes for ambiguous or insufficient evidence.
- Frontend verification: 62 tests passed across 9 files and the production build passed. API execution could not be completed in this environment because `.venv` has no `pytest` module; Python test compilation was also blocked by existing locked `__pycache__` files. No live database was found at the documented default path, so saved-job and backup-copy checks were not run. No personal data was added to fixtures or logs.

## Task 5E verification

- The documented `PYTHONPATH=api .venv\\Scripts\\python.exe -m unittest discover -s api\\tests -t api -p "test_*.py"` command now passes 107 tests in 24.23 seconds, including the detection and apply regression coverage. This is two more than the previous 105-test checkpoint.
- Rules-only field evaluation of the five synthetic corpus cases is 5 correct, 0 wrong and 0 blank. `NONE` is an explicit expected value for intentional no-detection cases.
- The explicitly requested `C:\\Temp\\aija_copy\\development_copy.db` was opened read-only. It contains three jobs and has no stored state column; no Princess Polly company was present, so no apply test was run against a guessed substitute. The copy was not modified.
- Frontend verification: 62 tests passed across 9 files and the production build passed.

## Task 5E apply-failure follow-up

- Fixed `apply_detected_details()` for older V2 schemas that do not contain `jobs.state_territory`. The route now selects only detail columns that exist, while continuing to update available fields such as `field`.
- Added `test_apply_field_works_when_legacy_state_column_is_absent`. Focused job-detail tests pass 22/22; full API suite passes 108 tests; frontend passes 62 tests and the production build passes.
- Reproduction of the reported failure produced `OperationalError: no such column: state_territory` before the fix. This was the source of the HTTP 500 shown by the UI.

## Job-details contact payload follow-up

- Fixed the Edit details form so the job PATCH contains only job fields. Recruiter contact fields continue through the existing application update route, avoiding FastAPI `extra_forbidden` errors for `contact_name`, `contact_role`, `contact_email` and `contact_phone`.
- Frontend verification: 62 tests passed and the production build passed.

## Task 5J-2 — Edit details completion

- Edit details now computes a whitelist of changed job fields, normalising empty/Not set/null and Unknown/null before comparison. It skips the PATCH and reports `No changes to save` when neither job nor contact values changed.
- Job source provenance changes to `user` only for values that differ; unchanged auto values retain `auto`. Extra fields remain forbidden by the API schema.
- Detection responses now include capped evidence for changed proposals. The preview uses `Unknown` for unset arrangement, `Not set` for unset state/field, closes after successful Apply, and only renders Auto beside populated values.
- Added city/state coverage for the requested unambiguous cities and Richmond ambiguity. Synthetic Data3-style detection yields state VIC from Melbourne, arrangement Unknown, and field Infrastructure and Systems from the Systems Engineer/Microsoft 365 title.
- Verification: API unittest suite 110 passed; frontend suite 63 passed across 9 files; production build passed. Failing or hanging tests: none.

## Task 5I — Old-schema safety and health

- Startup already runs `ensure_v2_schema()` in the FastAPI lifespan after `start_app.ps1` completes its backup. The missing real-data migration was `jobs.state_territory`; migration version 11 now adds it additively, preserving existing rows.
- Health now reports `schema_ok`, `missing_columns`, and logs the schema version. The permitted `C:\\Temp\\aija_copy2\\development_live_copy.db` was checked by path and was not present, so it was not opened.
- Auto labels use muted uppercase styling with a 6px gap and only appear beside populated auto-derived values.
- Verification: API unittest suite 111 passed in 25.74 seconds; frontend suite 63 passed across 9 files; production build passed. Failing or hanging tests: none.

## Task 5K — State detection and Edit details polish

- Detection now reports `state_storage` for the state proposal. Missing-column repositories still return the Melbourne/VIC proposal with evidence, but mark storage as unavailable; migrated databases store and return the value normally.
- Edit details disables Save when there are no normalized changes, uses a neutral timed note rather than an error, and shows only the form Cancel while editing. The top row keeps only Open source.
- Apply synchronizes the form selects with the stored response and the preview displays `Storage unavailable` instead of `No change` when state persistence is unavailable.
- Verification: API suite 111 passed; frontend suite 63 passed across 9 files; production build passed. Failing or hanging tests: none.

## TASK IMPORT1 — Import quality fixes

- New imports now preserve the cleaned display location plus `raw_location`, remove common posting metadata noise, preserve HTML block/list boundaries, and recognize a LinkedIn workplace tag when it is present. Existing saved jobs are not rewritten by these extraction changes.
- Detect details now includes Location and uses `No suggestion` when no proposal exists; location proposals can be applied through the normal job update path. Placeholder company names are blanked and the Add job review shows a required-field message when title or company is missing.
- Synthetic coverage includes location noise and empty values, placeholder companies, bounded pasted title/location guesses, HTML/list boundaries, and workplace tags. Full API and frontend/build verification is recorded with the task commit.

## TASK STATE2-verify

- Vite and Vitest cache/config artifacts now default outside OneDrive under `%LOCALAPPDATA%\AI Job Assistant v2\vite-cache`; the test runner places Vitest's API token under the OS temp directory. Production output remains `frontend/dist`.
- Verification: API suite 142 passed and exited normally; frontend suite 106 passed across 12 files; `npm run build` passed. No failing or hanging tests.
- Added regression coverage for cache headers, migration 12 backfill/idempotence, canonical list state reads, strict state fallback, and the version banner's unchanged/changed/save-in-flight behavior. Browser screenshots remain outstanding: Princess Polly Edit details with Detect details open, Amazon Detect details, and a newly pasted job review step.

## TASK FORM1 — Form controls and detected-details clarity

- Form controls now share the same compact border, height, focus, disabled and select-chevron treatment across job forms and toolbar filters. State empty values display as `Not set`.
- The detected-details preview now separates Field, Current, Proposed and Status, with the reason/evidence on its own muted second line. API rows include backward-compatible `status` values: `change`, `same`, or `none`.
- Pasted extraction has bounded header parsing for title/location, raw-versus-clean location, evidence-based company sources, metadata-line filtering, and placeholder rejection. Synthetic coverage uses invented names only.
- Verification: API suite 138 passed; frontend suite 102 passed; production build passed. Failing or hanging tests: none.

## TASK FORM1b — import hints, control layout and Infrastructure vocabulary

- Import responses now expose `title_source` and `location_source` alongside `company_source`; the Add job review shows a single muted “Detected from the text. Please check.” hint for detected values and a status hint for missing company values.
- Form controls use a fixed 44px height and review-grid labels reserve their hint line, preventing Auto/import hints from stretching neighboring controls. The Location input and State select retain the same control class and row height.
- Infrastructure and Systems detection now includes general data-center, server, virtualisation, hypervisor, storage, backup and rack vocabulary while retaining the existing title-first and conservative description thresholds.
- Verification: API suite 148 passed; frontend suite 114 passed across 12 files; `npm run build` passed. Failing or hanging tests: none.
- Open item: Optional model fallback for pasted descriptions (title, company, location) is not implemented.

## TASK CVLIB1-fix2 — remaining Part A gaps

The CV pool migration adds `selected_content_hash` to `v2_cv_recommendations` and creates a partial unique index for active primaries by category. Existing duplicate primaries are reduced to the most recently updated row before the index is created; the migration is additive and idempotent. Replacement keeps the five-version limit, but retains an evicted version when a recommendation references its content hash. Versioned downloads accept `?version=`.

Route contract (example values are placeholders, not real CV data):

| Method and path | Request fields | Example response |
|---|---|---|
| `POST /api/cvs` | multipart `file`, `label`, optional `category`, optional `make_primary` | `{ "id": 12, "label": "<label>", "category": "Cloud", "is_primary": true, "status": "active" }` |
| `PUT /api/cvs/{id}/file` | multipart `file` | `{ "id": 12, "version": 2, "content_hash": "<hash>" }` |
| `GET /api/cvs/{id}/download?version=2` | path id, optional version | binary document response; the storage path is not exposed |
| `GET /api/cvs/pool` | none | `{ "categories": [{ "category": "Cloud", "job_count": 2, "active_cv_count": 1, "primary_cv": { "id": 12, "label": "<label>" } }] }` |
| `GET /api/cvs/{id}` | path id | `{ "id": 12, "label": "<label>", "category": "Cloud", "versions": 2 }` |
| `GET /api/cvs/{id}/preview` | optional `hide_contact` | `{ "id": 12, "text": "<masked preview>" }` |
| `PATCH /api/cvs/{id}` | any of `label`, `category`, `status`, `is_primary` | `{ "id": 12, "category": "Cloud", "status": "active", "is_primary": true }` |
| `DELETE /api/cvs/{id}` | path id | `{ "deleted": true }` |

Job detail includes `default_cv` only when the job has a non-empty exact `field`, no recommendation row exists for that job, and an active primary exists for that category. The value is otherwise `null`.

Validation rejects encrypted archives, empty documents, macro-enabled `.docm`/`vbaProject.bin`, and documents whose summed uncompressed ZIP entries exceed 25 MB before extraction. Preview masking covers emails, common Australian phone forms, profile URLs and ordinary street-address lines; known gaps include unusual international phone/address formats and context-dependent numeric strings. The privacy tests assert that labels, filenames, source names, CV text and contact data are not emitted in logs.

## TASK CVLIB1 Part B

The CV Library UI now uses `/api/cvs` and `/api/cvs/pool`, keeps category and archived filters in the URL, renders pool cards and a real CV table, supports Add CV through the existing overlay visual language, and has a detail route at `/cv-library/{id}` with masked preview and version downloads. Step 0 added synthetic backend coverage in commit `71202a0`; the old-schema migration test uses a temporary schema and does not access a live database. Browser screenshots still need to be taken with synthetic demo CVs only.

CVLIB-B1 backend coverage is in `7548c32`; the focused module passes 60 tests. Frontend verification is 118 tests and the production build passes. The current UI still needs the complete row More-menu action matrix, full category-change/rename/delete flows, and their dedicated tests in the next CV Library task.

CVLIB-B1a backend verification added a real pre-pool temporary schema fixture and HTTP pool coverage in `api/tests/test_cv_library.py`. The CV pool tables are created by the current additive startup migration path (`MIGRATION_VERSION = 13`); the fixture starts with only legacy `jobs` and `resume_profiles`, then calls `ensure_v2_schema()` twice. Full verification: API 213 passed and exited normally, frontend 132 passed, build passed.

## TASK CVLIB-B1b

The CV Library page is split into `frontend/src/CvLibraryPage.tsx`, `CvPool.tsx`, `CvTable.tsx` and `cvLibraryUrl.ts`; `Dashboard.tsx` re-exports the page for existing route wiring. URL state now supports validated category values, `none`, and `archived=1`, with browser history synchronization. Pool cards, uncategorised filtering, sorted table rendering, loading/error states and the Change category overlay are covered by frontend tests. Verification: API 213 passed, frontend 146 passed, build passed.


## TASK CVLIB-B1c

The Applications list uses useMenuDismiss with a trigger ref, popup ref and close callback. CV Library row menus reuse it for outside pointer dismissal, Escape focus return and single-menu coordination.

The backend checkpoint adds archive-selection, transaction rollback, logging and archive-validation tests. Encrypted archives are rejected before reading ZIP entries. The UI adds rename, category, primary, download, archive/restore and delete actions. Archive Undo checks whether the category still has a primary before restoring primary status. Downloads use an ID-based local filename.

Verification uses temporary databases and synthetic documents. Visual checks remain for the upward menu placement and narrow table layout.

## CVLIB-fix-visible

The active CV pool now uses the shared frontend field order and excludes the uncategorised API group. Explicit boolean conditions prevent a zero job count from rendering as text. Counts use singular and plural labels, and the uncategorised note opens the matching URL filter. The page already filtered its loaded rows by URL state; the separate, unused legacy Dashboard implementation had a different filter path. The active page retains URL history synchronization and marks archived rows with muted text.

## CAT1a — Editable categories

The fixed list originated in api/app/job_details.py:13 and model validation in models.py:297. Job routes and options use main.py:182,192,293,320. Intake, detection, apply and default CV are in job_intake.py:602,680,816,830,848. CV validation, upload and pool are in cv_library.py:125,138,165. The dashboard groups stored fields in tracking.py:96. The evaluation script calls detection at scripts/eval_field_detection.py:24. The frontend constant is frontend/src/jobFields.ts:1 and was left unchanged.

The old v2_cv_pool category IN CHECK in migrations.py:194 prevented custom categories. The authorized exception rebuilds that table after an SQLite backup to the database's backups child folder, using premigration_categories_YYYYMMDD_HHMMSS.db. The migration verifies copied rows before dropping the old table, restores indexes and triggers, and checks foreign keys and integrity before commit. Failure rolls back and stops startup. A database without the old CHECK needs no backup or rebuild.

To restore, stop the app, copy the premigration file over development.db, and start the app on the previous commit.

| Method | Route | Request | Example response |
|---|---|---|---|
| GET | /api/categories | include_archived=false | id=1, name=Networking, job_count=0, cv_count=0 |
| POST | /api/categories | name=Platform | id=7, name=Platform, is_builtin=false |
| PATCH | /api/categories/7 | name=Operations, status=active | id=7, name=Operations |
| DELETE | /api/categories/7 | none | 204 |

Built-in detection and model allowed values remain limited to the six built-in names. Custom categories are assigned manually.

## CAT1a-verify

The category rebuild uses a read-only inspection, SQLite backup, an immediate transaction, copy comparison, index/trigger recreation and integrity checks in categories.py. The tests in test_categories.py exercise backup contents, rollback, preserved references and constraints, fresh and legacy schemas, and rejection of unexpected category checks.

On failure ensure_v2_schema raises RuntimeError, so FastAPI lifespan startup fails with a nonzero server exit. The migration logs the table name without row values. Stop the app, copy the premigration backup over development.db, then start the previous commit.

Test reliability rules

Every test that starts a client, thread or subprocess must close it. Close SQLite connections explicitly; the connection context manager alone does not close them. Subprocess tests must use timeouts and closed stdin.

## CAT1b — dynamic categories

The frontend loads categories from /api/categories through a shared cache. Category controls support inline creation, archived values and management from the CV Library. The Overview chart continues to group stored field values. Category changes refresh the cache and CV pool.

## Dashboard visual refresh

Overview, Jobs, Applications, job details and the CV Library share a light indigo workspace with responsive follow-up rows. The tailoring canvas keeps its own styles. Chrome checks used intercepted synthetic responses at 390, 1280, 1920 and 2560 pixels. The wide tables scroll inside their containers on phones. Upload processing was outside the visual check.

## Job overview

The job overview groups job and recruiter details beside the application on wide screens. Editing expands the form. Reminder actions and Undo now display the returned application immediately. Checked in Chrome using synthetic data at 390, 1024, 1280 and 1600 px.

## CV upload verification

The API requires python-multipart for Add CV and Replace. Install api/requirements.txt in the project environment and restart the API after upgrading. Add CV supports dropping or browsing for one DOCX up to 5 MB. A synthetic browser multipart request replayed against a temporary database returned HTTP 200 and the downloaded bytes matched. API 245 passed, frontend 210 passed, production build passed.

## CV profile timestamp compatibility

The multipart fix exposed a second upload failure on databases requiring resume_profiles.created_at. New profiles now supply the same UTC creation and update timestamp when the column exists. No schema change is required. Multipart round trips cover both schemas. API 246 passed, frontend 210 passed, build passed.

## CV Library views

Category filters sit beside the collection and scroll horizontally on narrow screens. Grid uses illustrative document icons. Grid and List share search, sorting and actions. Only the view preference is saved locally. Verified with synthetic data at 390, 1280 and 1600 px. API 246 passed, frontend 214 passed, build passed.

## Studio phase 1 - source and term coverage

New V2 recommendations prefer the active primary in the saved job field, falling back to the existing ranking. Saved selections stay pinned until explicit reranking. When saved job skills are absent, the local matcher recognises a limited IT vocabulary in the description. Term mentions from CV text supplement saved skill metadata. Mentions may include negation or boilerplate and never certify experience. Coverage counts unique matched terms divided by unique requested terms. No recognised terms means unavailable. API 250 passed, frontend 214 passed, build passed.

Next steps are to evaluate extraction with labelled synthetic JDs, filter boilerplate and negation, then suggest small evidence-backed profile edits with confirmation for missing facts. Keep the user's voice and distinguish labs from employment. Recheck accepted changes, validate DOCX targeting and retain the actual approved export with the job. Current export history stores hashes and a manifest. No external CV processing enabled.

## Local optimisation studio - migration 15

Restart the V2 API through the normal backup and startup workflow after building. Migration 15 adds v2_experience and v2_job_documents. No backfill. Existing recommendations remain selected. If a job lacks a recommendation use Recommend a CV. Start tailoring to open the comparison workspace.

The score is a local wording heuristic. Each distinct detected term earns one point for a recognised equivalent and a second for the requested wording, divided by twice the number of terms. Empty term sets are unavailable. The rules cover a limited technical vocabulary and simple negations. They do not certify experience or predict hiring. Saved evidence review remains separate. No CV data goes to an external model.

Profile suggestions expand selected aliases, reorder intact sentences or bring one scoped skill from an existing task into the profile. Check source context before accepting. Work and lab confirmations are stored by base profile and term across jobs until changed or forgotten. Use Reopen before changing an accepted skills edit. Skills additions need a recognised Skills section. Only approved edits affect the working copy. Compare displays approved changes.

Downloading a supported DOCX also saves its bytes under the job. Repeated identical outputs are deduplicated. Versions survive draft discard and are included in database backups. There is no individual version removal UI. The preview does not render Word layout. Ambiguous, cross-run and unsupported edits still require manual review.

Verification used isolated synthetic data. API 260 passed, frontend 217 passed, production build passed. Desktop and narrow Chrome previews checked at 390, 1280 and 1600 pixels. No live migration performed.

### Studio keyword matching
Local matching recognises infrastructure terminology and filters URLs, selected employer references and explicit future training language. Drafts show counts alone below three recognised concepts in postings of 60+ words. Confirmed terms need a related skills group for automatic placement. Percentages describe wording only. Verified 264 API and 217 frontend tests, production build passed.

### Studio profile focus
Local suggestions can redirect a recognised closing career objective. Draft keyword weights are required 3, core 2 and preferred 1 with half credit for equivalent terms. Recognised training-only terms and explicit career goals earn no credit. These are wording heuristics.

Optional POST /api/jobs/{id}/draft/refine uses OPENAI_API_KEY and AIJA_V2_STUDIO_MODEL (fallback AIJA_V2_CHECKLIST_MODEL). Only an explicit click sends predefined role and skill tags, including CV-derived matches, and importance levels to OpenAI. The model selects an allowed objective by ID. Local code constructs the wording and approval is still required. Only supported English objective patterns are eligible. Reopen reviewed profile edits before refining.

Synthetic verification passed 268 API and 218 frontend tests and production build. Provider mocked. Checked 390, 1280 and 1600 px. No live restart.

### Studio AI settings
Open /ai-settings on the local V2 server (port 8765). Test connection submits a fixed structured-output sample to OpenAI with the selected model and may incur an API charge. Save separately. The studio reads the encrypted Windows user record from LocalAppData under AI Job Assistant v2/studio.dpapi. A blank key keeps the current credential. Removing the record restores environment fallback. No change to job analysis or detection configuration. The API never returns saved key material. Protect the Windows account and use a trusted local browser. Other processes under that account can decrypt the record.

Verified with synthetic credentials and mocked provider calls. API 273 passed, frontend 221 passed, production build passed. Browser checks at 390, 1280 and 1600 px.

### AI budget and task models
AI settings now support separate models for profile refinement, job requirements (job description) and field fallback (title and filtered excerpt). The latter two default to local rules unless previously configured by environment. The test selector uses the chosen task model. CV ranking, keywords, skill edits and export remain local.

The app-only monthly limit defaults to USD 5. Zero blocks paid requests. Usage resets at the configured local month boundary, retaining history and limit in ai-usage.sqlite beside protected settings. Removing credentials leaves usage intact. No prompts or credentials in the ledger. Calls reserve a conservative estimate before sending, then use reported input, cached and output tokens. Ambiguous failures hold funds until month end. The tracker excludes earlier activity and other apps. Rates are static standard USD short-context estimates from https://developers.openai.com/api/docs/pricing and require manual updates. Verify actual charges in provider billing.

Tests passed with simulated provider calls (278 API, 223 frontend). Production build passed. Browser checks at 390, 1280 and 1600 pixels.

### Single-request AI optimisation
Optimise CV sends one metered request with filtered job requirements, relevant passages and confirmations. The estimate covers that request. The model can restructure the profile, skills and experience. Local checks compare each proposal with its own passage and confirmations, including vocabulary, numbers, technical terms and scope qualifiers. Career objectives remain separate from experience. Previously audited edits retain their original validation rules. Reload and export require no AI calls.

Review each change before accepting. Local checks can reject valid synonyms or miss changes in meaning that reuse the same words. Existing accepted and rejected suggestions stay locked until reopened. Regression coverage uses synthetic documents and mocked AI responses.
