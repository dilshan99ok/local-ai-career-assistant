# Product

## Implemented

V2 provides a focused workspace backed by an isolated copy of the v1 database. It displays:

- Saved job title, company, location, and application status.
- The exact CV selected by the saved v1 recommendation.
- Required-criterion evidence and deterministic skill-term coverage as separate measures.
- The saved recommendation explanation.
- Matched and missing terms in plain language without treating them as evidence.
- A short list of proposals derived from saved review evidence and exact source passages.
- Accept, constrained edit, reject, reopen, source/working-copy comparison, and draft discard actions.
- A document-style working preview with pending and accepted changes highlighted.
- A formatting-preserving DOCX download for accepted edits that map uniquely to one supported source text run.
- Clear missing, unavailable, and stale-data states.

Draft decisions are scoped to the selected job, recommended source CV, and source-text hash. The source CV is never updated.
When an older generated suggestion no longer passes the current evidence rules, its previous state is preserved in history and the card explains why review is required.

## Planned product

V2 will preserve v1's job intake, company research, job profiles, CV-pool recommendation, evidence review, improvement planning, and application tracking. Its main improvement is an interactive tailoring studio that:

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
- A keyword already present in the CV does not justify a cosmetic suggestion. Related or partial evidence asks for the missing fact instead of drafting a stronger claim.
