# Current state

### UI polish

AI settings groups model choices and puts data use and example costs in one disclosure. Tailor CV keeps download status beside the controls. Company research and Cover Letter Studio use shorter guidance. CV details hide repeated category labels and clear the preview when contact visibility changes.

Production build and all 254 frontend tests passed. Reviewed eleven pages in Chrome at desktop and phone widths. Fixed overflow in the saved letter version selector. Checked the Jobs toolbar at nine widths from 320 to 1440 pixels and verified that clearing an empty search restores results. The results table supports keyboard scrolling on narrow screens. No backend, schema or generation changes. No paid requests.

### Final review and local Word checks

Open /jobs/{job_id}/review to compare active CVs, choose the source for this job, review a saved export or accepted working copy, check required passages and open saved letter versions with current research. The default is the latest saved export when present. Working copy checks never change the download. Wording and context warnings require human review. Work rights filters match mentions, including restrictions and preferences, before pagination.

Check Word layout runs locally on demand. Cross-run downloads require successful verification of the exact source and approved output. The gate currently supports unique, single-line main-body edits only. Existing single-run export remains available independently. See CROSS_RUN_DOCX_EDITING_SPEC.md for limits. No schema change.

338 backend, 253 frontend and 254 isolated V1 tests passed. Production build passed. Verified two-page renders on two styled source copies, CV switching and draft restoration on a disposable database, healthy restart after verified backup, and browser checks at 390 and 1440 px. No paid requests. Interview preparation remains out of scope.

### Cover letter greetings and titles

Named contacts take precedence over generic greetings. Common department labels use Hiring Manager or Recruitment Team. The letter brief strips separated Australian location suffixes and flags the specific “Filed Eng” spelling for review without editing the job. The prompt favours direct examples and ranks CV matches by focused topics within the existing three-example limit. Greeting and title checks are heuristic. All 330 backend tests passed. Verified a database backup, healthy restart and both Podium and Unisys briefs with two selected findings each. No paid generation.

### Professional cover letter wording

The generator asks for short sentences in plain Australian English. It connects one selected finding to motivation, uses an example with related experience where supported and closes with a distinct benefit. The 170–230 word target allows shorter letters when evidence is limited. The local closing distinguishes direct employers from recruiters. All 328 backend tests passed, including 35 focused tests. Verified the database backup and healthy restart. No paid generation was run for this wording change.

### Conversational cover letters

The app adds the greeting, role-specific opening, invitation to chat and plain-text name locally. If the recommended CV has no recognisable applicant name, the editor asks the user to add it. The single AI request asks for a conversational introduction, a selected research point when available, and one supported example showing how the applicant could help the team. Verified 327 backend tests, 251 frontend tests, a production build, synthetic browser checks and a healthy restart after backup. Checked local composition against a saved brief without a paid generation.

### Letter response validation

Recognised support tiers and product versions in explicit references to advertised work are checked separately from applicant numbers. The app removes redundant greetings and sign-offs and distinguishes privacy, format, unsupported number and provider errors. These are heuristic checks. Original rejected text is unavailable. Verified 326 backend tests, a backup and healthy restart, and a synthetic paragraph against the live local job brief. No paid retry.

### Website lookup and source capture

Lookup accepts an official search citation on the same host, normalising www and page paths. If the model returns an empty URL, a unique cited brand domain may be suggested for review. Add a source can confirm a homepage for an employer with no website or read visible text from a public HTTPS page without AI. Review the extracted passage and first-sentence finding before saving. Redirects and JavaScript-only sites may require a direct link or manual entry.

Verified 325 backend tests, 251 frontend tests, production build, desktop and narrow layouts, live public page extraction and healthy V2 restart with verified backup. Search responses were simulated. No schema change.

### Role insights and Cover Letter Studio

Confirmed undisclosed clients show local ad priorities, labelled excerpts from the recommended CV and a writing prompt under Company research. The job’s Cover letter tab supports manual editing, explicit version saves, previous versions and DOCX export. Migration 18 adds v2_letters. A changed brief flags older letters. Recheck prior versions before reuse.

Generate draft uses one metered request with the CV optimisation model and separate letter usage. Review filtered inputs before sending. Only current selected research can be sent, with none for undisclosed clients. Privacy and unsupported-number checks are heuristic. Check claims and add a signature before saving. Manual editing works without AI. Letter generation was tested with a mocked provider, without a live paid call.

Verified 323 backend and 249 frontend tests, production build, synthetic desktop and narrow screens, verified pre-migration backup, migration 17 to 18, health and read-only role and letter checks.

### Advertiser identification

After a refresh the detector also checks previous findings still selected for the same job and employer. These older selections cannot influence other jobs. Explicit listing decisions still win. Verified the regression with synthetic data, all 321 backend tests, a backup integrity check and read-only checks of both live endpoints after restart.

The shared job header opens the listing type editor in Company research. Local suggestions use the ad, advertiser name, saved contact role and active research for a matching business name. Names and wording can be ambiguous. Confirm the listing type before relying on it. Migration 17 keeps explicit choices per job and flags conflicting older direct listings for review. Switching employer clears that job’s notes and selections.

The Cover Letter Studio brief carries recipient, employer and writing guidance. It excludes disputed research and leaves undisclosed clients unnamed. No paid call is needed for classification.

Verified 320 API and 246 frontend tests, production build, synthetic desktop and 390 px navigation, V2 backup integrity, migration 16 to 17 and healthy restart.

### Shared job navigation
Overview, Company research and Tailor CV share one persistent job banner and a common content width. Ordinary tab clicks update the URL and switch the panel in place. Modified clicks retain native link behaviour. Application and recruiter edits now use the unsaved changes prompt too.

All 242 frontend tests and the production build passed. Synthetic Chrome checks at 390, 1224 and 1884 pixels showed unchanged tab positions through all three views and browser Back. All three local routes served the updated build. No API or database change was required.

### Employer website discovery
Matching email domains from the saved contact or job description can supply an editable website suggestion without a paid lookup. Confirm that the site belongs to the intended employer. A recruiter may represent another organisation. Continuing without a site keeps manual findings local to the job until a domain is confirmed. Confirming a domain for the same employer keeps notes and shares its manual findings with linked jobs.

Verified 317 API tests, 244 frontend tests, production build and narrow and desktop Chrome layouts. A verified backup preceded restart. A read-only check of the reported listing confirmed the live endpoint returned the matching domain without the contact address. No paid lookup was run.

Opening Company research suggests a website from previously confirmed employer names or matching job links and description URLs. Check the domain before saving. Conflicting local matches require review. The employer field remains editable and changing the name clears the suggestion.

With a research model saved, Find website runs one metered web lookup using only the public employer name. The suggested domain must come from a returned source. Common job boards and social platforms are excluded. This is a suggestion, and confirmation is still required. Manual entry remains available. No schema changes.

Verified with 314 backend tests, 240 frontend tests, a production build and Chrome checks at 390 and 1240 pixels. The provider was simulated. A verified backup preceded the healthy V2 restart.

### Company research and cover letter preparation
Jobs now have a Company research tab. Confirm a public employer name and HTTPS site, identify a known agency client or skip an undisclosed client. The same confirmed name and domain share findings. Switching employers clears that job’s selections and personal notes. Previous imported research remains read-only.

Web research is optional. Select a Company research model in AI settings and save. Testing the connection checks the model only. Research company and Refresh research use the app's monthly budget, including a web tool fee and an allowance for search tokens. Search sends the employer name and domain. Source verification retrieves public HTTPS pages from that domain or its subdomains. A matching passage establishes provenance but the applicant should check the summary. Redirects, dynamic content and inaccessible pages can prevent verification. Use Add source for manual excerpts.

Review searches older than 30 days. Selected older findings survive refresh with a warning if absent from the new results. Shared edits clear approvals. The local brief connects selected passages to job topics, recommended CV section references and lab or work confirmations. It includes two personal notes and writing guidance. Letter generation and export are separate future work.

Migration 16 adds five V2 research and letter preparation tables. Existing databases require a verified SQLite backup in the adjacent backups directory before migration. The local restart verified version 15 in the backup and 16 in the running database. Both passed integrity checks. Health and the served frontend bundle passed.

Verification used 311 API tests, 237 frontend tests, a production build and synthetic Chrome checks at desktop and narrow widths. Provider responses were simulated. Live paid search and employer site availability remain unverified.

### Tailoring review polish
Confirmed skills use one local sentence after the existing skills line, with workplace and lab contexts kept separate. Previously reviewed suggestions retain their wording. New pending suggestions skip punctuation changes and simple word rearrangements. This is a wording filter and cannot assess every change in meaning. Optimisation still uses one metered call.

Expandable cards show removed and added words with strike-through and underline. Very long comparisons fall back to plain text to bound memory use. The editor and DOCX export use plain wording. Restart V2 for backend changes and refresh the dashboard for the new cards.

Synthetic verification passed with 293 API tests, 227 frontend tests and a production build. Offline Chrome checks covered card expansion, highlights and overflow at 390, 1188 and 1600 pixels.

### Expandable tailoring suggestions
The first pending change opens by default. Each header toggles independently and preserves in-progress edits while collapsed. Frontend verification passed with 224 tests and a production build. Offline Chrome checks used synthetic data at a 390px content width and two desktop widths.


Optimisation preserves the original profile body when only the proposed objective passes validation. Skills integration is reconstructed locally from scoped confirmations, even when the model returns an empty list.

Optimise CV with AI is an explicit, metered action. It sends filtered job excerpts, selected Profile, Skills and Experience passages and scoped confirmations to OpenAI. Filtering uses heuristics and can miss identifiers. The model may rearrange standalone sentences, make bounded paraphrases, integrate confirmed skills and retarget a closing career objective. Unsupported rewrites are dropped. Suggestions remain pending until approved. Reviewed targets are excluded until reopened.

Studio keyword alignment includes objective wording. Evidence checks still exclude career goals. Confirmed infrastructure skills can share a Systems line with separate lab and workplace context. Connection tests prompt users to save unsaved settings. Verified 279 API tests, 223 frontend tests and production build.

## Implemented

- Form1 adds shared form-control styling, explicit detected-detail statuses and separate reason/evidence lines, plus conservative pasted-description header extraction for title, location and company evidence. Empty state values use `Not set`, and synthetic/API/frontend coverage is current.

- Overview is now a job-search home page with linked saved-job, active-application, interview and due-follow-up metrics, prioritized follow-up actions, an application pipeline, and recent jobs/applications. It uses the configured `Australia/Sydney` timezone by default, treats due dates lexically as local calendar dates, and labels the due date as `Follow up today` before switching to `Overdue` on the next local day. New V2 applications receive a generated reminder five business days after the submitted date, excluding the submission day and weekends. Existing reminder dates remain unchanged because their generation source cannot be proven from legacy records.

- Jobs now renders saved jobs in a keyboard-accessible, responsive table with combined location/state, arrangement, status chips, result counts, and existing filter/scroll persistence. Shared light-theme tokens use a neutral page surface, white cards, readable dark text, restrained teal accents, and a centered 1120px content width.

- Add Job review now accepts optional recruiter/follow-up contact name, role, email and phone fields. Values persist with the intake and are copied to the created V2 application on confirmation; blank contact fields remain valid.

- Job confirmation now returns safe stage-specific diagnostics for tracking, contact persistence, analysis, and CV recommendation failures, while writing the detailed exception only to the API log.

- Fixed repeated Add Job confirmation failures caused by the unique `jobs.source_file` constraint. Confirmed intakes now use `v2-job-intake-{intake_id}` provenance values, while repeated confirmation of the same intake remains idempotent.

- Job detail now uses a compact Open source action instead of rendering the full URL in the metadata grid. Analysis recovers sentence-level evidence when a platform extractor has flattened a long posting into one line, without rewriting the saved description.

- Stage 1 extraction groundwork is documented in `docs/stage1-notes.md`: criteria now carry nullable section/type/confidence/source-block metadata and long or multi-heading passages are conservatively gated. The complete mockup-matching UI and split/ignore/manual review actions remain outstanding.

- The shared dashboard shell includes job overview, CV review, tailoring, research and the job’s application. The job header reads saved job metadata, including tracking status. The legacy Studio URL also exposes the navigation. Jobs filters and sort persist for the browser tab.

- Task 4 Part A reminder rules now use five business days, date-only configured-local dates, injectable date providers, reminder states, status stop/clear behavior, reversible set/remove actions, and validated custom reminder dates. Existing reminder dates are preserved without backfill.

- Task 4 Part B adds shared reminder controls to Overview and Applications, including weekday due labels, change-date and set/remove actions, stale-date conflict refreshes, and explicit active/removed/stopped states.

- Separate sibling Git repository with React + TypeScript and FastAPI.
- Independent environment-based configuration.
- Guard that refuses the live v1 database path.
- SQLite backup script for an isolated development copy.
- Query-only v1 compatibility adapter with no Streamlit dependency.
- Read-only API for one saved job, its explicit recommended CV, separate measures, explanation, and CV sections.
- V2-owned migration for job/source-hash-scoped tailoring drafts and proposal decisions.
- Exact-passage proposal targeting with explicit ready-to-review, optional-input, and ambiguous states.
- Prioritized generation from all saved assessments: up to six non-duplicate opportunities, including bounded clarity rewrites for partial evidence without upgrading the assessment or adding facts.
- Versioned role-independent tailoring instructions and a per-draft generation context containing the actual saved job description, selected CV, criteria, assessments, evidence passages and job-derived terms.
- Priority ranking from the current job's own required/preferred labels and evidence states, with no job-family or technology branches.
- Accept, constrained edit, reject, reopen, source comparison, and draft discard actions.
- Responsive two-pane workspace with a document-style preview; it stacks on narrow screens.
- Wider desktop workspace with an independently scrolling long-CV preview.
- Suggestion-quality guardrails that reject cosmetic/rearrangement-only changes and avoid treating a present term as proof of experience depth.
- Append-only suggestion history for user decisions and legacy revalidation, with a visible reason when an older accepted/generated suggestion is reset for review.
- Safe in-place DOCX export for unique, single-run main-document edits, with source/output hashes and an export manifest.
- Tailored DOCX download is idle on page load, reports unsupported/unavailable edits without a spinner, and shows a busy state only while a user-started export request is active. Reloading or unmounting aborts an in-flight browser request; success and failure both clear progress.
- API and frontend tests for source immutability, draft isolation, unsafe edits, ambiguous targets, persistence, and display behavior.
- Shared React app shell and path-based navigation for the jobs list, Add Job, review, saved-job detail and existing tailoring studio.
- Readable saved-job list with application status and responsive desktop/narrow layouts.
- Persistent `v2_job_intakes` records for URL or pasted-description intake, including retained source URL, fallback text, extraction state, editable review fields and idempotent confirmation.
- Unified Add Job flow: URL retrieval or pasted text converges on the same editable review and explicit confirmation step; failed URL retrieval keeps the intake and URL while offering paste fallback.
- Bounded URL retrieval with HTTP/HTTPS-only input, credential rejection, public-address validation before each request and redirect, private/loopback/link-local/reserved blocking, redirect/timeout/response-size limits, and no browser cookies or authorization headers.
- Minimal saved-job detail page so a newly confirmed job can be reopened without requiring a CV recommendation.
- Saved-job details and Milestone 1 role-independent analysis: criteria are classified as required, preferred, or unclear; locations preserve city/state/country/arrangement and source wording; work-rights findings distinguish citizenship, PR, combined citizenship-or-PR, general work rights, sponsorship, security clearance, and unstated/ambiguous language. Detail and analysis corrections are persisted in the v2-owned analysis table and survive reload/reanalysis.
- API reads now have a 10-second request timeout. A stalled or unavailable API produces a retryable error instead of leaving the jobs or tailoring page on an indefinite spinner.
- V2-owned application tracking migration slice: existing copied-V1 applications are mirrored into `v2_applications`, with V2-owned status events and follow-up events. The API now supports application search/status/sort, scoped deletion, status/contact updates, follow-up history, seven-day rescheduling and reminder removal with idempotent expected-date checks.
- Shared navigation now exposes Overview, Jobs, Applications and CV Library routes. Overview and Applications render responsive tracking rows with optional contact fields, actionable email/phone links, and concise follow-up actions. Job details expose contextual Overview/Review CV/Tailor CV/Research/Application navigation and collapse the full job description by default.
- Jobs now support server-backed search, state/territory, work-arrangement and application-status filters, sorting, clear filters, result counts, and visible location metadata.
- CV Library now has a metadata-only read route and responsive list; source CV text and document BLOBs are not returned.
- Employer Research now has a contextual read-only route that displays the confirmed official URL and saved finding provenance/source passages when V1 research records exist.
- Applications now have a detail editor for status, optional contact name/role/email/phone, notes, and the existing seven-day follow-up/reminder actions.
- Confirming a reviewed Add Job intake now also creates one V2-owned application-tracking row, matching V1's reviewed-save behavior. The creation is idempotent, starts with the existing `Applied` status, and records an initial status-history event without writing the copied V1 application table.
- New confirmed jobs now receive a V2-owned deterministic CV-pool recommendation after job analysis. It ranks every available source CV using required-criterion evidence signals plus separate job-term coverage, saves the selected profile per job, and feeds the existing Review CV and Tailoring Studio surfaces without changing source CVs. A recommendation can be explicitly rerun through the API.

## Planned, not implemented

- Broader DOCX targeting for wrapped passages, tables, text boxes, fields, headers or footers.
- AI generation of new proposals or user-answer workflows for missing evidence.
- Live-data migration.

## Known limitations

- The API reads the current v1 schema from a copied database; future v1 schema changes may require adapter updates.
- Term normalization is a small compatibility port and must be kept in sync deliberately.
- CV sections and the browser preview come from v1 extracted text, not a visual DOCX rendering.
- Current proposals are deterministic, conservative adaptations of saved assessments, exact evidence passages and safe wording patterns; this slice does not call an AI model.
- Optional follow-up questions are displayed but do not yet have an answer field or regeneration workflow.
- User edits may only rearrange or clarify factual words already present in the verified source passage.
- DOCX export is deliberately unavailable for duplicate passages, cross-run changes, tables, text boxes, fields, headers, footers, and other unsupported structures.
- Visual rendering was not completed in the bundled verification runtime because LibreOffice is unavailable; structural OOXML fidelity is verified, but page-level visual equivalence is not yet claimed.
- Staleness detection is conservative and does not recompute v1's complete recommendation fingerprint.
- The Milestone 1 parser is deterministic and conservative rather than model-backed. Ambiguous or unusually structured wording remains visible for review; it does not infer a state, eligibility status, or requirement strength.
- URL extraction currently uses structured JobPosting JSON-LD and conservative labelled-text fallbacks; blocked, script-rendered or unusually structured sites may require the preserved paste fallback.
- The frontend cannot start the API or Vite server itself; both local services must be running for the dashboard to load. The UI now reports that dependency clearly after the timeout.
- The V2 application mirror is seeded from the copied V1 `applications` table during schema setup. It is intentionally not a live synchronization mechanism; cutover import remains a separate planned operation.
- Job list filters include work-rights mentions from the saved posting.

## Verification status

- API: 44 focused tests pass, including saved-data/tailoring behavior, URL intake safeguards, role-independent analysis, persisted corrections, V2 application tracking, and deterministic CV recommendation persistence and reruns.
- Frontend: 9 previously focused interaction tests pass, including tailoring and Add Job flows. A new saved CV recommendation-route test is present; the current Vitest invocation is blocked by OneDrive/sandbox `EPERM` while Vite/Vitest tries to create its temporary config/token files.
- Frontend production build passed with Vite 8.4.0; `npm audit --audit-level=high` reported 0 vulnerabilities.
- Isolated development database: the initial SQLite backup passed integrity, foreign-key and manifest-hash checks. The development copy now intentionally differs from that original hash because it contains v2-owned draft tables. A post-feature comparison confirmed that the copied source-profile IDs and SHA-256 hashes of every source CV text/file still equal the verified backup; both databases pass `PRAGMA integrity_check` and `foreign_key_check`.
- Real DOCX package check: source SHA-256 `c0cb837081e2cd97d46f75b2bb418fd3b9d78665dd87b9518a2500680aaf2d34`; a localized test edit changed only `word/document.xml`, preserved the package part list and all paragraph/run property XML, and left the source hash unchanged. The actual DNS paragraph spans two styled runs, so the current exporter correctly reports a cross-run edit as unsupported.
- Real selected-job generation and browser check: a disposable copy of the current job/CV produced five prioritized cards without hardcoded job content: three ready-to-review rewrites (Microsoft 365 administration, an Entra ID lab, and simulated VPN tickets) and two optional-input gaps (DNS and endpoint management). The VPN assessment remains partial and the proposal retains `Simulated`; unsupported missing criteria produce no claim. Accept, bounded edit and reject actions returned `200`, and all three decisions remained visible after reload.
- Cross-role synthetic evaluation: the same policy and generator produced a bounded, exact-location suggestion for networking, cloud, systems administration, IT support and an uncategorized museum-collections role. A separate case confirmed that a required partial-evidence opportunity ranks ahead of a preferred direct-evidence opportunity without any role-specific branch.
- Live v2 check: the unavailable DOCX button is idle (`aria-busy=false`, `cursor: not-allowed`) and opening/reloading issues only studio/draft reads, never an export request. A disposable supported-edit workflow produced one user-started `200` DOCX download, returned the button to idle, remained idle and available after reload, and left the source DOCX SHA-256 unchanged. The wider desktop layout was balanced, and the page stacked cleanly at 430px.
- V1 regression: all 254 existing unit tests passed against a disposable database, and the untouched Streamlit app returned `ok` from its health endpoint on port 8512 using another disposable database.
- Desktop and a 430px viewport were inspected. The review and preview stack into one readable column at the narrow breakpoint.
- Add Job browser verification used an isolated synthetic database and test-only fetcher. A successful URL populated editable details, saved once, appeared in the jobs list and reopened. A failed URL retained `https://blocked.example.test/job/42`, accepted pasted text in the same intake, saved and reopened. The list and Add Job form were visually checked at desktop and 390×844 without clipped controls.
- Loading-failure verification: with ports 5174/8765/8766 unavailable, the prior page could remain on `Loading jobs`; the new 10-second timeout shows `The v2 API did not respond. Check that the API is running, then try again.` with `Try again`. After starting the isolated API on 8766 and Vite frontend on 5174, the browser loaded the saved job list successfully.
- Documentation review: `docs/UI_GUIDELINES.md` now defines the canonical project-wide writing, density, progressive-disclosure, state, responsive and accessibility standards. `docs/DASHBOARD_WORKFLOW_SPEC.md` maps the full proposed journey, reuse boundaries, missing contracts, fallback behavior and seven implementation slices. This is specification work only; no route, model, schema or UI behavior was added by that task.
- Migration implementation checkpoint: jobs list filtering, metadata-only CV Library, read-only employer research provenance, and application detail/contact editing are verified by 35 API tests and frontend type checks. No V1 files or live V1 data were changed.
- Frontend production bundle also succeeds when Vite is directed to an isolated temporary output directory with the runner config loader. The normal Vitest/Vite paths remain blocked by EPERM while OneDrive/sandbox-managed `.vite-temp`, `.vitest`, and `dist` paths are locked; browser smoke verification for these latest routes is therefore still pending.

## Next task

### Latest focused fix: readable job intake and description boundaries

Implemented in the current working tree: V2 HTML intake now uses description-scoped markers and V1-derived page-chrome exclusions, stops at clear recommended-job boundaries, preserves legitimate structured “About Us” content, and retains multiple structured locations. Ambiguous boundaries are marked `needs_review`; the raw extraction remains visible and saving requires an explicit review acknowledgement. Existing saved jobs are not rewritten or cleaned automatically. The Jobs page keeps only the `Jobs` heading, source URLs remain separate from descriptions, and descriptions render in bounded, scrollable solid panels. The light-theme pass uses neutral backgrounds, white cards, dark text, readable status labels, and restrained teal accents.

Verified with synthetic target-plus-recommendations, structured multi-location/About Us, and ambiguous-boundary fixtures. The V1 repository was read-only and no live database, source CV, or saved record was accessed or modified. Browser visual verification remains unavailable when the synced V2 frontend cannot start because Vite/Vitest cache writes receive `EPERM`.

The saved-job detail refinement is implemented in the working tree: criteria expose concise summaries while preserving one exact source quotation; the detail page keeps requirements, header metadata and the collapsible bounded description without repeated location/work-rights sections; intake review shows stated work-rights findings without guessing unstated restrictions; sponsorship is compact when present; and legacy contaminated descriptions can be compared and explicitly accepted without changing the saved original first. Description-correction review is V2-owned. V1 and user data remain untouched.

The saved-job detail loader now renders the job and analysis independently of optional legacy-correction metadata. A missing, slow, or unavailable correction endpoint cannot hold the page on `Loading job details`.

The saved-job requirements duplication fix is implemented in the working tree. Fresh analyses now derive concise summaries from generic boilerplate-only transformations while retaining the original JD passage and classification. Legacy analysis records are not rewritten on GET: missing/non-concise summaries and source passages that do not match the saved JD are marked for review in the API/UI. The existing explicit `Reanalyse` action refreshes derived summaries and preserves user analysis corrections stored in `analysis_overrides_json`; it does not modify the saved JD or erase analysis fields. Unmatched source evidence is hidden from the source disclosure with a review message rather than presented as a current JD quote.

The Applications page loading path now owns and cancels its active request. Filter changes and retries abort obsolete requests, late responses cannot overwrite current state, and the shared API timeout produces the existing retryable error instead of an indefinite spinner. This fixes the recurring stuck `Loading applications` state without changing application data or API behavior.

The saved-job Reanalyse action now uses a five-second API deadline, shows `Reanalysing…` while active, and renders the request error inside the analysis card as well as the page error area. An unavailable or hung API therefore cannot make the control appear inert. A legacy description-cleanup candidate no longer blocks reanalysis: the saved original is analysed and the cleanup remains a separate explicit review flow.

The Reanalyse no-op appearance is fixed in the working tree. Generic summary generation now handles common role-independent forms such as “Experience supporting…”, “Knowledge of… practices”, “Familiarity with…”, and trailing requirement-strength boilerplate, so a successful refresh produces a visible concise summary while retaining the exact source quote and badge. The runtime investigation also confirmed that a stale API process holding the development SQLite database could make the POST appear frozen; the browser must use one clean V2 API/frontend pair. The source development database was not changed during verification; isolated SQLite backup copies were used.

Read-only parity audit: [`docs/V1_V2_PARITY_AUDIT.md`](V1_V2_PARITY_AUDIT.md). This is an audit document only; it does not represent implemented product work.

Read-only migration planning: [`docs/V1_TO_V2_MIGRATION_PLAN.md`](V1_TO_V2_MIGRATION_PLAN.md). This is a source-traced plan only; no V1-to-V2 user-data migration, schema cutover, or application migration has been implemented or run. V1 files and data remain unchanged.

Implement the next dashboard slice from `docs/DASHBOARD_WORKFLOW_SPEC.md`: add the explicit saved-CV recommendation and separate keyword/evidence measures to the saved-job detail without coupling recommendation logic to page rendering. Cross-run DOCX work remains separately blocked by `docs/CROSS_RUN_DOCX_EDITING_SPEC.md`.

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

Open `http://localhost:5173/jobs`, add a job by URL or pasted text, review its fields, confirm it, then verify it appears in the list and reopens. On the saved-job detail, run `Analyse job`, inspect source quotations, edit a detail or finding, save, reload, and verify the correction remains. The existing studio remains available at `/jobs/{job_id}/tailor` and at the legacy `/?job={job_id}` URL.

If the page shows the loading state for more than 10 seconds, use the displayed `Try again` action after checking that the API and frontend commands above are running.

Requirement extraction now retains short candidate titles, distinguishes stated expectations from explicit priority and recognises preference wording. Reanalysis archives the previous analysis JSON and its overrides in V2. Ambiguous URL extraction offers paste fallback before analysis. The local parser still has no runtime model provider.

The optional OpenAI Responses checklist adapter runs when AIJA_V2_CHECKLIST_MODEL is set (e.g. gpt-6.2-astra) and OPENAI_API_KEY is configured for the API process. Only numbered saved-JD lines are submitted. Structured output selects source lines by ID. The saved analysis records provider-reported model, response ID, policy and output limit. Default operation is local. Provider errors surface for retry without replacing prior analysis. New deterministic CV recommendations use term overlap for ranking and leave criterion evidence unavailable pending a substantive assessment. Synthetic tests exercise adapter validation; live provider quality and latency have not been measured.

December 5 verification used disposable SQLite fixtures, including legacy overrides and structured-output validation. A matching live LinkedIn page or paid model call was not used. Restart the V2 API after applying these changes. For imported jobs with a confirmed clean posting, use Reanalyse on the job detail page; review a proposed description correction first if recommended jobs were included.

The requirements regression was checked in headless Chrome on an isolated synthetic job at 1280px and 390px, and the frontend component suite passed all 11 tests. Local grouping merges equivalent normalized titles within the same priority. Semantic grouping uses the configured provider. Partial lexical matches affect CV ranking only.

Metadata execution audit: URL intake uses deterministic HTML/structured-data parsing and makes no model request. The first-description-line title fallback was removed. Explicit hiring sentences can supply a missing title; an unambiguous named About heading can supply a missing employer. Internal intake diagnostics identify this fallback. Requirements logs identify local versus configured model execution and failures without raw content or credentials. The LinkedIn reproduction URL returned HTTP 429; the supplied Revizto text is covered by an isolated regression test.
- Save confirmation now reports a save-specific fallback when the API returns a non-JSON error; it no longer mislabels that failure as a tailoring-draft update. API confirmation and frontend regression checks pass.
- Requirements analysis now has a corpus evaluation handoff in [`docs/HANDOFF.md`](HANDOFF.md). The current corpus is incomplete and has no hand labels or holdouts; no Stage 1c work has begun.
- Stage 2 Part 1 backend support and the initial Overview/Jobs/job-detail UI pass are implemented in the current working tree. Jobs supports paginated totals and manual field filtering; job detail exposes field/contact/state-conflict review. Frontend tests and build pass. Tailor CV contents and other out-of-scope workflows remain unchanged.
- The Jobs table now includes contact, added date, fit and next follow-up columns. Contact and dates are sourced from V2 application records; unavailable values remain explicitly unavailable. API and frontend verification pass.

## TASK STATE2

- Added cache policy headers: API `no-store`, SPA HTML/client routes `no-cache`, and `/assets/` immutable caching. Production builds poll `/api/health` every 60 seconds and on focus, showing a non-blocking reload banner when the version changes.
- Canonical job state is now read from `jobs.state_territory` across list/detail paths. Location evidence has priority over unrelated prose; description fallback is strict. Migration 12 backfills empty canonical state values from recognized legacy state columns without overwriting existing values.

## TASK STATE2 verification

- Frontend test/build caches are configured outside the synced checkout; `frontend/dist` remains the build output. The frontend suite passes 106 tests and the production build passes.
- API verification passes 142 tests. Added explicit tests for cache headers, state migration safety, canonical state reads, strict description fallback, and version polling.

## TASK FORM1b verification

- Import review now receives title/location provenance and renders mutually exclusive detection hints. Controls reserve a fixed 44px line plus hint space, and Infrastructure and Systems has broader general-purpose keywords.
- Verification: API 148 tests passed; frontend 114 tests passed; production build passed. Browser screenshots remain outstanding for Add job review hints and Edit details with a State AUTO label.

## TASK CVLIB1 Part A

- Added additive CV pool/version tables, synthetic DOCX validation and parsing, category/primary/status metadata, read-only list/pool/detail/preview/download routes, upload/update/delete routes, and read-only `default_cv` on job detail.
- Existing `resume_profiles` values are preserved and legacy profiles are mirrored into the pool. Archived profiles are excluded from recommendation ranking. Uploaded bytes are kept outside the repository and logs contain only action metadata.
- Verification: API 156 tests passed; frontend 116 tests passed; production build passed. Part B UI work has not started.

## CV Library actions

CV Library rows provide a shared-dismiss action menu, rename and delete dialogs, primary selection, original download, and archive/restore with a timed Undo notice.

CV Library pool cards use the shared field order, omit the Not set group, and display correctly pluralised counts. Category filters synchronize with the URL.

Category management now uses v2_categories. The authorized CV pool migration backs up and transactionally removes the legacy fixed-name constraint.

CAT1a verification adds migration backup, rollback, index, trigger and old-schema tests. Full API verification completed twice in subprocesses with exit code 0.

- Category selection and management now use the shared category API cache.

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
