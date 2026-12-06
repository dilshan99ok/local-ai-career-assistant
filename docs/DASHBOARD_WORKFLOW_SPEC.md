# V2 dashboard workflow specification

## Status

Proposed product and technical specification. Only the existing tailoring studio and its current API routes are implemented. Route names and models marked **proposed** are not available yet.

This specification follows `docs/UI_GUIDELINES.md`, preserves the role-independent tailoring policy and keeps v1 usable while v2 is developed against its isolated database.

## Verified current v2 baseline

The React frontend currently renders one tailoring studio in `frontend/src/App.tsx`. It reads a numeric `?job=` query parameter and defaults to job 1; there is no router, dashboard or job picker.

Implemented API routes:

| Route | Current use |
|---|---|
| `GET /api/health` | Isolated-database health state. |
| `GET /api/jobs/{job_id}/studio` | One saved job, explicit recommended CV, measures, terms and CV sections. |
| `GET /api/jobs/{job_id}/draft` | Reopen the current job/source-hash draft. |
| `POST /api/jobs/{job_id}/draft` | Create or return that draft. |
| `PATCH /api/jobs/{job_id}/draft/suggestions/{suggestion_id}` | Accept, edit, reject or reopen one suggestion. |
| `DELETE /api/jobs/{job_id}/draft` | Discard only the current job-specific draft. |
| `GET /api/jobs/{job_id}/draft/download` | Export accepted edits when every DOCX target is supported. |

Implemented response models are `JobSummary`, `RecommendedCv`, `Measure`, `KeywordTerm`, `CvSection`, `StudioSnapshot`, `TailoringSuggestion` and `TailoringDraft`. They are intentionally narrow: there is no current list, intake, extraction, complete job-detail, research or tracking write model.

## Product outcome

V2 provides one continuous journey:

```text
Dashboard
  → Add job by URL or pasted description
  → Review extracted details
  → Confirm and save
  → Job details and analysis
  → CV recommendation and evidence review
  → Employer research
  → Tailoring studio
  → Application status and follow-up tracking
```

URL intake is a primary path. Paste is an equal input method and the recovery path when URL extraction fails. Both produce the same review model, saved-job record and analysis workflow.

## Navigation and screen map

| Route | Screen | Primary purpose |
|---|---|---|
| `/jobs` | Dashboard | Scan saved opportunities, applications and due follow-ups. |
| `/jobs/new` | Add job | Start one intake using URL or pasted description. |
| `/job-intakes/:intakeId/review` | Review job details | Correct extracted fields and confirm the saved job. |
| `/jobs/:jobId` | Job details | Review posting, requirements, eligibility and analysis state. |
| `/jobs/:jobId/cv` | CV recommendation | Compare the selected CV, evidence and term coverage. |
| `/jobs/:jobId/research` | Employer research | Review selected official-source findings. |
| `/jobs/:jobId/tailor` | Tailoring studio | Review job-specific, evidence-backed CV wording changes. |
| `/jobs/:jobId/tracking` | Application tracking | Update application status, contacts and reminders. |

On narrow screens, these routes remain separate pages. On desktop, job subpages may use a compact local navigation without loading all content into one long page.

## 1. Dashboard and job/application list

### What the user sees and can do

- Page title, `Add job`, compact due-follow-up count and saved-job count.
- Search and filters for state/territory, application status, eligibility and follow-up state.
- A scan-friendly list: role/company, location, concise eligibility status, application status, evidence measure, terms measure and next follow-up.
- Open a job, update a routine application status or open the tracking page.
- Due and overdue follow-ups appear before future reminders; unscheduled jobs remain discoverable through filters.

Use one result count. Explain measures once through `About matching measures`. Missing contact data does not hide a job.

### Reuse

- `JobSummary` fields: id, title, company, location and application status.
- `Measure` naming and separation from `StudioSnapshot`.
- Existing copied v1 `jobs`, `applications`, `job_resume_recommendations` and follow-up data after a dedicated repository boundary is added.

### Missing contracts

- **Proposed** `GET /api/jobs?query=&status=&state=&eligibility=&follow_up=&page=`.
- **Proposed** `JobListItem`, `JobListResponse`, `FollowUpSummary` and filter enums.
- Stable pagination and sorting contract; server-derived local-date due labels.
- Dashboard repository; current `V1SnapshotRepository` only loads one job.

### States

- Loading: list skeleton and stable filter controls.
- Empty account: `No saved jobs` with `Add job`.
- Empty filter: `No jobs match these filters` with `Clear filters`.
- Partial data: use `Not assessed`, `Not recorded` or `No reminder`; never invent values.
- Failure: retain filters and offer `Retry`.

## 2. Add job by URL or pasted description

### What the user sees and can do

One `Add job` page with two visible methods:

- **Job URL**: URL field and `Fetch and analyse`.
- **Paste job description**: text area and `Analyse description`.

The selected method controls the form but does not create different downstream workflows. Do not hide URL intake behind an advanced action.

### Unified intake state

**Proposed `JobIntake`**:

- `id`, `input_method`, `source_url`, `source_text`;
- `fetch_state`: draft, fetching, fetched, failed;
- `analysis_state`: not_started, analysing, ready, failed;
- `failure_code`, `failure_message`;
- editable extracted fields and provenance;
- created/updated timestamps and an idempotency key.

### Proposed routes

- `POST /api/job-intakes` — create an intake with URL or pasted text.
- `GET /api/job-intakes/{intake_id}` — retrieve progress and preserved input.
- `POST /api/job-intakes/{intake_id}/analyse` — fetch when needed, extract and analyse; idempotent while active.
- `PATCH /api/job-intakes/{intake_id}` — update URL, pasted text or reviewed fields.
- `POST /api/job-intakes/{intake_id}/confirm` — validate and save exactly one job.
- `DELETE /api/job-intakes/{intake_id}` — discard an unconfirmed intake.

Long-running fetch/analysis should return `202` with a stable intake status; the UI polls or uses a later event mechanism. Opening the page never starts analysis automatically.

### URL-to-paste fallback

1. Persist the submitted URL before fetching.
2. On failure, keep the same intake and URL visible.
3. Show the concise failure and actions: `Retry URL` and `Paste job description`.
4. Choosing paste reveals the text area in the same intake. It does not clear or replace `source_url`.
5. Analysis uses the pasted text while retaining URL provenance and the URL failure record.
6. Review and confirmation continue through the same extracted-details screen and saved-job endpoint.

### Validation and failures

- Reject empty, malformed or unsupported URLs before fetching; preserve the field.
- Distinguish access blocked, page unavailable, no posting content and extraction failure.
- Reject empty or implausibly short pasted text with an inline message.
- Prevent duplicate confirm/save through intake idempotency and a unique confirmed-job reference.
- A failed request never creates a partial saved job or loses either input.

## 3. Extracted job details review

### What the user sees and can do

- Editable title, company, original location, structured state/territory, work mode, source URL and posting text.
- Compact extracted requirement groups: required, preferred, responsibilities, terms and eligibility.
- Exact supporting passages behind disclosures.
- Correct extraction errors, then `Save job`.

The page shows provenance (`From URL` or `From pasted description`) once. Avoid repeating confidence text beside every field; only flag low-confidence or conflicting values.

### Reuse

- V1-backed job fields already present in the copied schema: `job_title`, `company`, `raw_description`, `source_url`, `location`, `work_mode`, `domain` and related metadata.
- Existing `criteria_snapshot`, `job_skills` and saved eligibility/location concepts can inform adapters, but v2 needs explicit request/response models.

### Missing contracts

- **Proposed** `JobDetailsDraft`, `RequirementDraft`, `EligibilityDraft`, `FieldProvenance` and validation errors.
- Manual-override fields that routine reanalysis will not silently overwrite.
- Transaction that confirms one intake and saves its reviewed extraction and analysis snapshot as exactly one job.

### States

- Extraction ready with warnings for uncertain fields.
- No reliable location: state/territory `Unknown`, editable by the user.
- Eligibility unclear: `Unclear—review posting` with source passage.
- Save failure: remain on the reviewed form with all edits intact.

## 4. Job details and analysis

### What the user sees and can do

- Title, company, location, work mode, source link and application status.
- Prominent citizenship/PR notice only when explicitly mandatory.
- Requirement groups and exact posting evidence under `View source`.
- Analysis state and direct actions: `Analyse job`, `Reanalyse`, `Choose CV`, `Start tailoring` when available.
- Edit job details or delete the selected application/job through separated destructive actions.

### Reuse

- `JobSummary` and the job portion of `StudioSnapshot`.
- Saved criteria and job-term data already consumed by `repository.py` and `tailoring.py`.
- Existing explicit stale-review warnings.

### Missing contracts

- **Proposed** `GET /api/jobs/{job_id}` and `PATCH /api/jobs/{job_id}`.
- **Proposed** `GET /api/jobs/{job_id}/analysis` and idempotent `POST /api/jobs/{job_id}/analysis`.
- `JobDetail`, `JobAnalysis`, `Criterion`, `EligibilityAssessment`, source passage and manual-override models.
- Safe job/application deletion contract with associated-record summary.

### States

- Not assessed, analysing, ready, stale, failed and partially available.
- Analysis failure keeps the saved job and posting available; `Retry analysis` does not duplicate the job.
- If analysis is stale, show why and preserve earlier review decisions until explicit reanalysis.

## 5. CV selection and recommendation

### What the user sees and can do

- Recommended CV, compact reason and ability to inspect the CV pool.
- Separate `Criteria evidenced` and `Terms found` measures.
- One `About matching measures` disclosure.
- Criterion rows with demonstrated, partial and not-shown status; exact CV evidence on request.
- Select another CV deliberately, then run/save a new review. Never silently substitute a CV.

### Reuse

- `RecommendedCv`, `Measure`, `KeywordTerm`, `CvSection` and most of `StudioSnapshot`.
- `GET /api/jobs/{job_id}/studio` can remain a tailoring-oriented composite while smaller recommendation contracts are introduced.
- Existing staleness and missing-recommendation behavior.

### Missing contracts

- **Proposed** `GET /api/cvs` and `GET /api/cvs/{profile_id}` without BLOBs.
- **Proposed** `GET /api/jobs/{job_id}/cv-review`.
- **Proposed** idempotent `POST /api/jobs/{job_id}/cv-review` with an explicit profile or pool-selection mode.
- `CvListItem`, `CvRecommendationReview`, criterion assessment and review-operation models.

### States

- No CVs: link to future CV import, not an invented recommendation.
- Review not run, running, ready, stale or failed.
- Recommended CV unavailable: block tailoring and ask the user to choose/review again.

## 6. Employer research

### What the user sees and can do

- Confirmed official website and up to three high-value findings first.
- Select findings for later statement guidance; source and exact passage under `Why this fact?`.
- `Change website`, `Refresh research` and manual URL/passage fallback.
- Contact and postal details remain in a separate optional section.

### Reuse

- No current v2 route or model. Reuse requires a new adapter over copied v1 research records; do not copy Streamlit rendering or session state.
- The v1 provenance, selection persistence and content-quality concepts remain product requirements.

### Missing contracts

- **Proposed** `GET /api/jobs/{job_id}/research`.
- **Proposed** `POST /api/jobs/{job_id}/research`, `PATCH /api/jobs/{job_id}/research/findings/{finding_id}` and website confirmation routes.
- `EmployerWebsite`, `ResearchFinding`, `SourcePassage`, selection/version and refresh-result models.
- Noise filtering, official-site verification and conflict rules independent of UI rendering.

### States

- Not researched, discovering site, website confirmation needed, researching, ready, blocked and failed.
- Refresh preserves selected findings and edited statement content.
- Blocked site offers manual URL/passage without losing confirmed data.

## 7. Tailoring studio

### What the user sees and can do

- Job context, recommended source CV, compact matching measures, prioritized suggestions and working/source content view.
- Accept, edit, reject and reopen each suggestion.
- Download only when every accepted edit has a supported DOCX target.

Apply `docs/UI_GUIDELINES.md`: one shared `About matching measures` disclosure and one accessible help control beside `Content preview`. The help explains that the browser view is extracted text, not source-DOCX typography or pagination. Do not repeat those caveats beneath every measure or heading.

### Reuse: implemented

- `GET /api/jobs/{job_id}/studio`.
- `GET|POST|DELETE /api/jobs/{job_id}/draft`.
- `PATCH /api/jobs/{job_id}/draft/suggestions/{suggestion_id}`.
- `GET /api/jobs/{job_id}/draft/download`.
- `StudioSnapshot`, `TailoringDraft`, `TailoringSuggestion`, `CvSection`, `Measure`, `KeywordTerm`.
- Role-independent policy, source-CV immutability and fail-closed DOCX exporter.

### Missing behavior

- Real router and navigation from job details; current page uses `?job=` and defaults to job 1.
- Optional-answer workflow for `Could be stronger with your input`.
- Recheck of accepted working copy against the job.
- Cross-run and other unsupported DOCX targets remain blocked under `docs/CROSS_RUN_DOCX_EDITING_SPEC.md`.

### States

Retain the implemented loading, missing job/recommendation/CV, stale review, empty suggestion, per-action failure and export-unavailable states. Busy state remains request-scoped.

## 8. Application status and follow-up tracking

### What the user sees and can do

- Current application status and dated history.
- Contact name, email and phone from the saved application source; actionable links when recorded.
- Next reminder with overdue, due today or upcoming label using the dashboard's local date.
- `Mark followed up` records an occurrence and sets the next reminder seven days from that date.
- `Remove reminder` removes only the reminder.
- Notes and a separated `Delete application` action with named confirmation and removal summary.

### Reuse

- `JobSummary.application_status` provides a current read-only status.
- Copied v1 application and follow-up records can be adapted after relationships are documented.
- No current v2 tracking write route exists.

### Missing contracts

- **Proposed** `GET /api/jobs/{job_id}/application` and `PATCH /api/applications/{application_id}`.
- **Proposed** `POST /api/applications/{application_id}/follow-ups` with an idempotency key.
- **Proposed** `DELETE /api/applications/{application_id}/reminder`.
- **Proposed** `DELETE /api/applications/{application_id}` with explicit cascade summary.
- `ApplicationDetail`, `ApplicationStatusEvent`, `Contact`, `FollowUpEvent` and `Reminder` models.

### States

- No application yet: `Track application` creates one without rerunning job or CV analysis.
- Missing contact: show `Not recorded`.
- Double click/retry: idempotency prevents duplicate follow-up history.
- Delete succeeds: return to `/jobs`, refresh counts and do not delete shared CVs or unrelated research.

## Shared visual direction

- One dark application shell across list, detail, tracking and studio screens.
- Restrained semantic badges; colour never carries meaning alone.
- Tables for wide list views and labelled cards at narrow widths.
- Compact page headers and consistent local navigation for job subpages.
- Evidence and source passages use the same `SourceDisclosure` component everywhere.
- Long-running operations use the same request-scoped progress and retry pattern.
- Destructive actions are visually separated from routine actions.

## Data and architecture decisions

1. Keep v1 source tables behind adapters until a deliberate live-data migration is designed.
2. Add v2-owned intake/operation tables through normal migrations; never store temporary intake solely in React state.
3. Separate acquisition, extraction, analysis and save states so retrying one stage cannot duplicate another.
4. Preserve original URL and raw input alongside normalized fields and provenance.
5. Use stable IDs and idempotency keys for confirm/save, analysis, follow-up and destructive retries.
6. Keep API domain services independent of React and avoid Streamlit session state.
7. Never expose source CV BLOBs, credentials, raw model diagnostics or unrestricted stored JSON.
8. Keyword detection and criterion evidence remain separate contracts and UI measures.

## Incremental implementation plan

### Slice 1 — App shell and read-only job list

Implement routing, navigation, `GET /api/jobs`, list models and the responsive dashboard using the copied v2 database.

Acceptance criteria:

- Saved jobs render with status, location and separate evidence/term summaries.
- Search, filters, pagination, loading, empty and failure states work together.
- Existing tailoring route remains reachable and unchanged in behavior.
- Desktop and narrow layouts pass accessibility and duplicate-copy review.

### Slice 2 — Unified Add Job vertical slice

Implement persistent `JobIntake`, both URL and paste methods, extraction status, URL-to-paste fallback, review editing and idempotent confirmation. URL and paste ship together.

Acceptance criteria:

- A successful URL reaches review and saves one job.
- Failed URL keeps the URL and accepts pasted text in the same intake.
- Direct paste reaches the identical review/save path.
- Refresh preserves intake input and state.
- Retry or double confirmation cannot duplicate a job.
- Validation and failure messages retain all user input.

### Slice 3 — Job details and analysis

Add job-detail and analysis contracts, requirement/evidence rendering, eligibility notices and manual overrides.

Acceptance criteria:

- Saved posting and extracted fields are editable with provenance.
- Required/preferred and citizenship/PR/work-rights states remain distinct.
- Analysis can be started or retried without resaving the job.
- Stale and failed states preserve previous saved data.

### Slice 4 — CV pool and recommendation

Add CV list/review routes and connect job details to an explicit recommendation flow.

Acceptance criteria:

- The saved selected CV is never silently replaced.
- Evidence and terms are displayed separately with one shared explanation.
- Missing, unavailable, running, stale and failed review states are explicit.
- Starting tailoring uses the reviewed job and exact selected CV.

### Slice 5 — Employer research

Add provenance-preserving research adapters and the progressive research screen.

Acceptance criteria:

- Official-site confirmation and manual fallback work.
- Navigation and posting boilerplate are excluded.
- Selected findings persist through refresh and are not overwritten by research refresh.
- Contacts are optional and never inferred from generic leadership pages.

### Slice 6 — Tracking and follow-ups

Add application, status-history, contact and reminder contracts plus dashboard due ordering.

Acceptance criteria:

- Status changes persist without rerunning analysis.
- Follow-up records once and schedules seven days from the event.
- Repeated requests are idempotent; reminder removal does not imply contact.
- Deleting one application preserves shared CVs, research and other jobs.

### Slice 7 — Studio integration and copy-density pass

Move the implemented studio into the router, introduce shared help/disclosure components and apply the canonical writing standard across completed screens.

Acceptance criteria:

- Current tailoring tests and fail-closed DOCX behavior still pass.
- Matching caveats appear once in `About matching measures`.
- Preview help clearly says it is extracted content, not a layout rendering.
- Full-screen desktop and narrow reviews find no duplicated nearby explanation.

## Minimum automated checks

- API contract tests for every route, state transition, idempotency key and missing-record case.
- Intake integration tests for URL success, fetch failure to paste fallback, direct paste, refresh and duplicate confirmation.
- Repository tests proving source-v1 records and CV BLOBs remain unchanged.
- UI tests for loading, empty, validation, failed, stale and narrow-screen states.
- Accessibility checks for landmarks, labels, focus, disclosures, dialogs and status announcements.
- Existing tailoring, DOCX, frontend and v1 regression suites on disposable databases.

