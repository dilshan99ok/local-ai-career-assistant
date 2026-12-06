# V1 → V2 migration plan

**Status:** planning only. No application code, schema, database, CV, document, or V1 file was changed for this plan.

**Evidence base:** V1 source and schema definitions in `C:\Users\dilsh\OneDrive\Documents\Personal docs\Projects\Local AI assistant`, V2 source and documents in this repository, and `docs/V1_V2_PARITY_AUDIT.md`. Live databases, uploaded CVs, generated documents, and other user data were not opened or queried.

V1 remains the production reference. V2 is the React + Python API migration target, not a greenfield replacement.

## Recommendation

Keep V1 and V2 databases separate. Build V2-owned tables and framework-neutral services, using the current V1 compatibility adapter only for read-only development and comparison. At cutover, import from a verified SQLite backup into V2 staging and then V2-owned tables. Do not make FastAPI write V1 tables and do not rename the V1 database in place.

The two concerns are separate:

1. **Schema/application migration:** implement V2 contracts, routes, repositories, services and UI slices.
2. **User-data migration:** one-time backup-based export, transform, validated import, reconciliation and cutover.

Rollback is an application/database pointer rollback to V1, not an in-place reverse migration.

## Agreed V2 product shape

Primary navigation: **Overview, Jobs, Applications, CV Library**. Within a job: **Overview, Tailor CV, Research, Application**. Use the accepted light theme, concise copy and progressive disclosure from `docs/UI_GUIDELINES.md`. Preserve behavior and provenance even where the UI changes.

Recommended service boundaries, independent of React and Streamlit:

- `job_intake`: URL/paste acquisition, extraction, review and confirmation.
- `job_analysis`: criteria, locations, work arrangement, work-rights evidence and overrides.
- `application_service`: application CRUD, status/history, contacts and scoped deletion.
- `follow_up_service`: reminder projection and idempotent events.
- `cv_source_service`: immutable CV metadata, text, hashes and restricted document access.
- `recommendation_service`: CV ranking, explanation and separate term/evidence measures.
- `review_service`: stable criterion assessments and improvement actions.
- `tailoring_service`: role-independent proposals, job-specific versions and history.
- `research_service`: official-site confirmation, public retrieval, provenance and filtering.
- `docx_service`: capability detection, targeted editing and fail-closed export.

React must call resource-oriented API contracts; it must not reproduce `st.session_state` behavior.

## Workflow parity map

Status: **reusable** = pure behavior can be reused; **needs extraction** = embedded in Streamlit/database orchestration; **needs adaptation** = behavior exists but its contract or persistence must change; **missing** = no V2 counterpart; **unclear** = source does not establish a complete behavior.

| V1 behavior and source | V1 records/fields | V2 counterpart | State / acceptance |
|---|---|---|---|
| Overview metrics, quick actions, due follow-ups, charts and recent jobs in `App/app_pages/dashboard_page.py` | `applications.current_status`, `follow_up_date`, jobs, `job_skills`, dates/domains | No Overview route; `frontend/src/Dashboard.tsx` currently has Jobs | **Missing.** Add aggregate API and verify counts, due ordering and concise non-duplicated copy. |
| Sidebar navigation in `App/dashboard.py`, `App/app_utils/navigation.py` | Streamlit route/session state | V2 path navigation in `frontend/src/App.tsx`; Jobs only | **Needs adaptation.** Add agreed primary/contextual navigation and refresh/deep-link tests. |
| Jobs/opportunities list in `applications_page.py`, `opportunities_page.py` | `jobs`, `applications`, `state_territory`, `eligibility_status`, `current_status`, domain/date fields | `GET /api/jobs`, `JobListResponse`, `JobsPage` | **Needs adaptation.** Add search, filters, sort, counts, clear-filters and narrow-screen behavior. |
| Applications list/edit in `applications_page.py` | Full `applications` row linked to `jobs` | No V2 application route/model | **Missing.** Add list/detail and preserve application-level snapshots. |
| Status changes in `database.py::record_status_change`, `update_application_status` | `applications.current_status`; `application_status_history` | None | **Needs extraction.** Add append-only events and idempotent updates; status changes must not rerun analysis. |
| Deletion in `database.py::delete_application`, `render_delete_confirmation` | Application-specific records; research archive; cascaded status/follow-up/submission rows | None | **Missing.** Add named confirmation and scoped delete. Verify other applications, shared CVs and shared research survive. |
| URL/paste intake in `applications_page.py`, `Scripts/job_url.py`, `Scripts/ai_helper.py` | `jobs.source_url`, `raw_description`, extracted fields; application mirrors | `POST/PATCH /api/job-intakes`, `SafeUrlFetcher`, `JobIntakeRepository`, Add/Review pages | **Present but incomplete.** Keep HTTP(S)/public-address safeguards, persisted fallback and explicit confirmation; expand review fields. |
| URL failure fallback | Pending Streamlit state; V2 `v2_job_intakes` with source URL/text and failure state | V2 intake routes/UI | **Reusable.** Failed URL must retain its URL and intake ID, accept paste, and avoid duplicate save. |
| Extracted review | Company/title/domain/location/state/eligibility/salary/mode/skills/tools/certs/responsibilities/tracking in `applications_page.py` | V2 intake update currently has title/company/location/mode/description; detail update has basic fields | **Needs adaptation.** Add structured criteria, eligibility, location and provenance before save. |
| JD extraction/cleaning in `Scripts/ai_helper.py`, `Scripts/ai_provider.py` | `jobs.raw_description`, `job_items`, `job_skills`, `job_certifications`, eligibility JSON/status/evidence/source | `job_analysis.py`, `v2_job_analysis`, analysis routes/models | **Needs adaptation.** Reuse quote validation/normalization without Streamlit; keep stable criterion IDs and role independence. |
| Location/state/work arrangement in `Scripts/job_metadata.py` and DB fields | `location`, `state_territory`, `location_override`, `work_mode` on jobs and applications | V2 detail fields, analysis locations/arrangement and overrides | **Needs adaptation.** Preserve original text, city/state/country/arrangement, exact quote and override provenance; never infer ambiguous states. |
| Eligibility during intake/detail | `eligibility_status`, evidence/source/details/override on jobs/applications | V2 work-rights analysis only after save; no pre-save gate | **Missing.** Analyze before confirmation; distinguish citizenship, PR, either, general rights, sponsorship, preferred, ambiguous and unstated. Show passage and require review for mandatory citizenship/PR. |
| CV import/library in `resume_page.py`, `Scripts/resume_import.py` | `resume_profiles` text/metadata, optional `source_file` BLOB, details/report | V2 reads selected profile through `V1SnapshotRepository`; no library UI | **Needs adaptation.** Add non-BLOB list/detail, immutable source identity and controlled document access. |
| Recommendation in `Scripts/application_review.py`, `Scripts/resume_recommendation.py` | `job_resume_recommendations` and history: profile ID, context hash, result JSON, timestamps | `/api/jobs/{id}/studio` reads explicit selected profile and measures | **Partial.** Add explicit chooser/recommendation route; never silently substitute a CV; preserve explanation and stale state. |
| Evidence review/improvement plan in `criterion_review.py`, `ats_review.py`, `improvement_view.py`, `external_cv_workflow.py` | `job_cv_checklists`, recommendation assessments/history, `cv_improvement_status`, uploaded reviews | V2 studio consumes saved review; no plan parity route | **Needs adaptation.** Add stable-ID criterion read model and persistent Done/Dismissed state without score changes. |
| Tailoring in `tailoring_studio_ui.py` and `Scripts/tailoring.py` | V1 text/version and suggestion workflow | `tailoring.py`, `tailoring_policy.py`, `v2_tailoring_*`, React studio | **Present, needs hardening.** Preserve evidence-backed role-independent suggestions, history on reset, source immutability and job isolation; add recheck. |
| DOCX export in `resume_export.py` and tailoring UI | V1 rebuilds DOCX with an app template; arbitrary source styling is not preserved | V2 `docx_export.py`, draft download route | **Partial.** Keep fail-closed single-run support; block cross-run/table/text-box/field/header/footer targets; add visual verification. |
| Employer research and statements in `company_research_ui.py`, `Scripts/company_research.py`, `cover_letter_research.py`, `cover_letter_statements.py` | `company_research`, pages, findings, `cover_letter_versions`, `application_messages` | None | **Missing.** Extract safe retrieval, official-domain confirmation, filtering, provenance, selection persistence and statement mapping. |
| Contacts | `applications.contact_name`, `contact_role`, `contact_email`, `contact_number` | None | **Missing.** One optional contact per application; missing details must not block reminders; email/phone links only when present. |
| Follow-ups/worklist in `dashboard_page.py`, `database.py` | `applications.follow_up_date`; `follow_up_events` with event type, scheduled/completed dates, note and created time | None | **Missing.** Preserve Mark followed up = seven days from follow-up date; Remove reminder = reminder only; expected-date/idempotent updates and overdue ordering. |
| CV versions/submissions | `resume_versions`, `draft_checks`, `application_cv_submissions`, `uploaded_cv_reviews` | V2 tailoring draft/export only | **Needs adaptation.** Import source hashes and historical artifacts with explicit legacy-fidelity labels; do not imply V1 rebuilt DOCX preserves layout. |
| Skills/market overview in `skills_page.py` | Aggregates over skills, certifications, profiles and review gaps | None | **Needs decision.** Not required for first release; if retained, use a separate aggregate API. |

## Data migration design

### V2 ownership

V2 should own mapped tables. V1 schema setup and incremental changes are centralized in `App/app_utils/database.py`; its JSON shapes, compatibility columns, shared/application snapshots and document BLOBs are not a stable API boundary. Direct FastAPI writes would couple V2 to Streamlit assumptions and make rollback unsafe.

Every imported row should carry `(source_system, source_table, source_id, import_run_id)`. Generate V2 primary keys; retain V1 IDs only as provenance. Never key records by display text or list position.

### Mapping

| V1 source | Proposed V2 target and treatment |
|---|---|
| `jobs` | `jobs` plus `job_sources`: title/company/domain/recruiter/client metadata, raw description, URL, original location, state, salary, mode, content hash, extraction metadata and timestamps. Keep raw/reviewed values separate. |
| `applications` | `applications`: job link, title/company snapshot, applied date, status, notes, source/location/state/mode, eligibility, document status, outcome fields and one optional contact. |
| `application_status_history` | `application_status_events`: status, timestamp, note and source ID; validate latest event versus current status, flag inconsistencies. |
| `follow_up_events` and `applications.follow_up_date` | `follow_up_events` plus current reminder projection. Copy every event; derive/validate current reminder; preserve cleared state. |
| `resume_profiles` | `cv_sources` plus restricted `cv_source_documents`: text, metadata, details/report, source filename/type, timestamps and SHA-256. Copy BLOB bytes only into controlled migration storage; missing bytes remain unavailable. |
| `resume_versions` | `cv_versions`: source profile, target job, source version, text, summary, time. Label V1 rebuilt exports as legacy/generated, not layout-preserving. |
| `job_resume_recommendations` and history | `cv_recommendations` and history: selected profile, context hash, validated result, explanation, saved/archived times. Preserve raw legacy JSON only in an audit/quarantine store. |
| `job_cv_checklists` and recommendation assessments | `job_review_checklists`, `criterion_assessments`, history: stable criterion IDs, job quote, CV quote/location, assessment and review identity. Invalid records are quarantined, not dropped. |
| `cv_improvement_status` | `review_action_states`: map to stable criterion/action IDs; task state remains separate from measured assessment. |
| `company_research*` | `research_workspaces`, `research_sources`, `research_findings`, `research_selections`: official URL state, page provenance, passage, category, approved use and status. Revalidate noisy/foreign-employer passages. |
| `cover_letter_versions`, `application_messages` | `letter_drafts`, `statement_sets`: preserve existing text, history, source/job mappings; never regenerate or overwrite. |
| `draft_checks`, `uploaded_cv_reviews`, `application_cv_submissions` | `cv_review_runs`, `submitted_cv_artifacts`: copy file/text hashes, result, checklist identity, links and timestamps; retain bytes only under approved policy. |
| `job_items`, `job_skills`, `job_certifications` | `job_terms`, `job_certifications`: retain raw values, normalized values, source evidence, requirement level and confidence. Terms remain distinct from criterion evidence. |
| `employer_research_archive` | `research_archive`: preserve former application ID, job, record type, JSON and archive time subject to approved retention policy. |

### Integrity, time and idempotency

- Use new V2 keys plus unique source-provenance keys.
- Preserve raw timestamp text and normalize UTC only when the source timezone is known. V1 uses local `datetime.now()` strings and date-only reminders; do not invent a timezone.
- Recompute SHA-256 for CV bytes, extracted CV text, job descriptions and document artifacts; compare with V1 hashes where available.
- Validate foreign-key totals, orphan counts, unique rows, BLOB byte counts, document hashes, latest statuses, reminder projections and research counts.
- Quarantine malformed JSON, missing profiles/files, invalid eligibility passages and inconsistent histories with a per-row reason.
- Use an import run ID and deterministic source key. A rerun must be a no-op for unchanged rows and must not duplicate events or documents.

### Cutover order and rollback

1. Freeze a documented window; keep V1 read-only.
2. Create and verify a SQLite backup using the backup API: integrity, foreign keys, checksum, table counts and document-BLOB counts.
3. Export from the backup to staging, not by copying an in-use file.
4. Import jobs/CV sources/terms, then applications/contacts/status/follow-ups, then recommendations/reviews/actions, then research/letters/artifacts.
5. Reconcile counts, hashes, foreign keys, selected CV IDs, statuses, dates and sampled rendered records.
6. Run V2 in comparison mode; create a verified V2 snapshot; switch the V2 application pointer.
7. Keep V1 and its backup for rollback. Never delete V1 data in cutover.

Rollback switches the application back to V1 and preserves the V2 import database/report. If V2 changed after cutover, export those changes explicitly before any later merge; do not attempt a blind reverse merge.

## Incremental implementation order and checks

1. **Contracts and fixtures:** domain models, API errors, stable IDs, staging schema and synthetic fixtures. Check that fixtures cover missing/partial/invalid data and no API returns BLOBs or raw model diagnostics.
2. **Navigation/lists:** light shell, primary/contextual routes, Jobs/Applications query contracts, search/filter/sort/count/clear. Check dozens of rows and narrow screens.
3. **Applications/tracking:** detail, status history, contacts, scoped deletion, follow-up events/worklist. Check missing/populated contacts, seven-day reschedule, clear-only semantics, retries/double clicks and shared-record survival.
4. **Intake/eligibility:** complete URL/paste review, structured location, pre-save work-rights findings and correction persistence. Check URL success, failure-to-paste, mandatory citizenship/PR review and no inferred state.
5. **CV library/recommendation:** source list/detail, explicit recommendation, explanation and separate measures. Check selected profile stability and stale state.
6. **Evidence/research:** stable-ID review/plan plus official-site research, provenance, noise filtering and statements. Check exact passages and refresh persistence.
7. **Tailoring/DOCX:** contextual studio, recheck, structural target expansion and rendered verification. Check source immutability, supported export and clear blocking.
8. **Import rehearsal:** backup-based importer, reconciliation, idempotent rerun and rollback drill on disposable data.

## Risks

- **Direct V1 writes:** avoid with V2-owned tables and a query-only adapter.
- **Duplicates:** use source IDs and normalized conflict reports; never silently merge jobs/applications.
- **Lost event history:** import reminders and all follow-up/status events, not only projections.
- **Shared CV deletion:** enforce ownership and test application deletion against shared source profiles.
- **Stale AI review:** preserve source/context/checklist/guidance hashes and explicit stale state.
- **Eligibility/provenance errors:** retain exact quotes and uncertainty; filter related-job/footer noise.
- **DOCX fidelity:** mark V1 rebuilt files as legacy; keep V2 fail-closed for unsupported targets.
- **Timezone ambiguity:** preserve raw values and require a display-timezone decision.
- **Malformed legacy data:** quarantine with reasons, never silently discard.
- **Cutover regression:** compare against V1 export and keep rollback available.

## Four-week estimate

The evidence supports a **four-week foundation and cutover-rehearsal plan**, not full parity in four weeks:

| Week | Supported target |
|---|---|
| 1 | Contracts/fixtures, navigation, list queries and application read model/status history |
| 2 | Contacts, deletion, reminders/worklist and intake/pre-save eligibility |
| 3 | CV library/recommendation, evidence review/plan and research contracts |
| 4 | Tailoring route, DOCX hardening, staging importer, reconciliation and rehearsal |

A defensible full release estimate is **six to eight weeks** for one developer because employer research, application tracking, broad review parity, DOCX fidelity, import rehearsal and accessibility/visual review are currently missing or partial. Four-week full cutover is a stretch target. Production deployment, authentication, monitoring and operational backup are excluded unless separately scoped.

## Decisions requiring approval

1. Import all history or only active/recent records?
2. Retention/visibility of archived research and submitted CV artifacts?
3. Display timezone for historical timestamps and date-only reminders?
4. Duplicate policy for multiple applications to one job and CSV-imported jobs?
5. Treatment of V1 rebuilt DOCX artifacts?
6. Is Skills/market overview in release scope?
7. Keep raw legacy AI JSON in quarantine or normalized fields only?
8. Cutover window, read-only period, rollback retention and acceptance owner?

## Source limitations

Source inspection cannot establish live record totals, actual orphan/duplicate counts, BLOB sizes, malformed-row counts, historical timezone details, or whether every historical application has a linked job/profile/file. Those must be reported by the disposable-backup importer and approved as data-quality exceptions; they are not assumptions in this plan.
