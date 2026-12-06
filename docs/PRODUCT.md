# Product

## Implemented

V2 provides a focused workspace backed by an isolated copy of the v1 database. It displays:

- Saved job title, company, location, and application status.
- The exact CV selected by the saved v1 recommendation.
- Required-criterion evidence and deterministic skill-term coverage as separate measures.
- The saved recommendation explanation.
- Matched and missing terms in plain language without treating them as evidence.
- A prioritized list of up to six proposals derived from saved review evidence and exact source passages. Useful clarity rewrites can be offered for partial evidence without changing the saved assessment.
- A shared, role-independent tailoring policy applied with the current job description, selected CV, criteria, evidence and job-derived terms. No occupation or technology is assumed by the policy.
- Accept, constrained edit, reject, reopen, source/working-copy comparison, and draft discard actions.
- A document-style working preview with pending and accepted changes highlighted.
- A formatting-preserving DOCX download for accepted edits that map uniquely to one supported source text run.
- Clear missing, unavailable, and stale-data states.
- Saved-job details now include a role-independent analysis surface for criteria, locations, work arrangement, and work-rights wording. Each finding keeps its saved-job-description quotation, and supported corrections are persisted as user-confirmed overrides.
- Jobs can be searched, sorted and filtered by state/territory, work arrangement and application status. The CV Library shows protected source-CV metadata, and job Research shows saved official-source findings with provenance when available.
- Newly confirmed jobs run a V2-owned deterministic CV-pool recommendation and save the selected source CV per job. Evidence signals and keyword coverage remain separate, and the result is available in Review CV and Tailoring Studio.

Draft decisions are scoped to the selected job, recommended source CV, and source-text hash. The source CV is never updated.
When an older generated suggestion no longer passes the current evidence rules, its previous state is preserved in history and the card explains why review is required.

## Planned product

The complete proposed workflow and contracts are defined in `docs/DASHBOARD_WORKFLOW_SPEC.md`; canonical interface and writing rules are in `docs/UI_GUIDELINES.md`.

V2 will preserve v1's job intake, company research, job profiles, CV-pool recommendation, evidence review, improvement planning, and application tracking. Job intake will use one first-class flow with URL and pasted-description methods: URL failures preserve the URL and continue through paste fallback without restarting. Both methods lead to the same review, save and analysis workflow.

Its main improvement is an interactive tailoring studio that:

1. Starts from an uploaded source CV.
2. Proposes a small number of evidence-backed changes at exact locations.
3. Lets the user accept, edit, or reject each proposal. The first slice constrains edits to factual words already present in the verified source passage.
4. Applies accepted changes only to a job-specific copy.
5. Rechecks the saved version against the job. *(Planned.)*
6. Preserves DOCX formatting where targeted editing is safe and identifies manual-only edits clearly. *(Implemented for unique, single-run main-document passages; broader structures remain planned.)*

## Product rules

- The source CV remains unchanged.
- No suggestion may add an unsupported duty, duration, result, qualification, frequency, or environment.
- Term coverage is not criterion evidence.
- Scores are descriptive measures, not hiring predictions.
- A generic regenerated DOCX is not an acceptable substitute for preserving the source document.
- The first migrated recommendation pass is a ranking aid, not a hiring prediction or a replacement for reviewing the underlying CV evidence.
- A keyword already present in the CV does not justify a cosmetic suggestion. Related or partial evidence may support a bounded clarity rewrite when every factual word remains within the verified passage; it does not make the criterion demonstrated. When a stronger rewrite would require a new fact, the app asks an optional, specific follow-up question instead.
- Suggestion priority comes from the current job's own requirement types and evidence, not a hardcoded job family or technology list.
- All screens follow `docs/UI_GUIDELINES.md`: concise decision-focused copy, progressive disclosure, one explanation per concept and a full-screen duplication/accessibility review before completion.
