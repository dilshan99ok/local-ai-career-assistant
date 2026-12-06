# Stage 2 visual check

Browser inspection was not available during this pass. Capture these states with the V2 API and frontend running against an isolated development database:

- Overview with an overdue follow-up, a follow-up due today, and an application with no contact.
- Jobs with search, state, field and status filters; a state-conflict row; contact details; and a follow-up date.
- Job Overview with a saved CV review/recommendation and with analysis/review unavailable.
- Job Overview with an application/contact and without an application.
- Jobs at a narrow viewport, checking horizontal table scrolling and readable contact/follow-up values.

Use existing synthetic fixtures/tests where possible. If no demo data is available, create disposable SQLite data using the test fixture helpers or a copied development database outside the application data directory. Do not point the API at the live V1 database or modify real saved records.
