# V2 repository instructions

Read this file and `docs/PRODUCT.md`, `docs/ARCHITECTURE.md`, and `docs/CURRENT_STATE.md` at the beginning of every task. Read `docs/UI_GUIDELINES.md` for any UI or user-facing copy task, and `docs/DASHBOARD_WORKFLOW_SPEC.md` for dashboard, job-intake, analysis, research or tracking work. Inspect `git status` before editing.

## Boundaries

- V1 remains the production reference while v2 is developed. Do not modify v1 from this repository.
- Use only an isolated v2 database copied from a verified v1 backup. Never connect v2 to the live v1 database.
- Keep source CVs immutable. Job-specific changes belong to separate versions.
- Do not invent candidate evidence or expose raw model diagnostics, credentials, or document BLOBs through the API.
- Keep keyword term coverage separate from criterion evidence. Neither predicts hiring outcomes.
- Preserve uploaded DOCX formatting for supported targeted edits; fail clearly for unsupported structures.
- Do not commit databases, CV files, credentials, logs, generated documents, `.env` files, or build output.

## Working rules

- Keep Python domain logic independent of React and framework session state.
- Add focused tests for each API and UI behaviour.
- Update `docs/CURRENT_STATE.md` whenever implementation, verification, or limitations change.
- Before completing UI work, review the full desktop and narrow screen for duplicated copy, repeated caveats and inaccessible help as required by `docs/UI_GUIDELINES.md`.
- Do not claim completion until acceptance criteria, focused tests, the relevant full suites, and required UI checks have passed.
- Preserve unrelated work and avoid destructive Git or data operations without explicit authorization.
