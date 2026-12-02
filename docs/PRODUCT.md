# Product

## Implemented foundation

V2 currently provides one read-only screen backed by an isolated copy of the v1 database. It displays:

- Saved job title, company, location, and application status.
- The exact CV selected by the saved v1 recommendation.
- Required-criterion evidence and deterministic skill-term coverage as separate measures.
- The saved recommendation explanation.
- Read-only extracted CV sections.
- Clear missing, unavailable, and stale-data states.

The foundation does not edit or generate CV content.

## Planned product

V2 will preserve v1's job intake, company research, job profiles, CV-pool recommendation, evidence review, improvement planning, and application tracking. Its main improvement is an interactive tailoring studio that:

1. Starts from an uploaded source CV.
2. Proposes a small number of evidence-backed changes at exact locations.
3. Lets the user accept, edit, or reject each proposal.
4. Applies accepted changes only to a job-specific copy.
5. Rechecks the saved version against the job.
6. Preserves DOCX formatting where targeted editing is safe and identifies manual-only edits clearly.

## Product rules

- The source CV remains unchanged.
- No suggestion may add an unsupported duty, duration, result, qualification, frequency, or environment.
- Term coverage is not criterion evidence.
- Scores are descriptive measures, not hiring predictions.
- A generic regenerated DOCX is not an acceptable substitute for preserving the source document.
