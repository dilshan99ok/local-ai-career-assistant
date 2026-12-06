# UI guidelines

## Status and scope

Canonical standard for all v2 screens, components and UI copy. Read this document before designing, implementing or reviewing a v2 interface.

## Product character

The interface should feel focused, calm and operational. It helps the user decide what to do next; it is not a report that explains every implementation detail on the main surface.

Use the existing dark visual direction, restrained accent colours, clear hierarchy and responsive layouts. Preserve meaning and accessibility while reducing repetition.

## Information-density rules

1. Show the concise label, current result and next action by default.
2. Before adding text, check whether the same fact is already expressed by a heading, badge, metric, control label or nearby explanation. Keep one instance.
3. Explain a shared concept once at section or page level, not below every related card.
4. Put definitions, methodology, source evidence and technical caveats behind one discoverable help control or disclosure.
5. Keep limitations visible when they change a decision. Move detail behind disclosure; do not remove the limitation or weaken its meaning.
6. Prefer progressive disclosure: summary first, evidence and diagnostics on request.
7. Use direct actions: `Add job`, `Review details`, `Analyse job`, `Start tailoring`, `Mark followed up`, `Remove reminder`.
8. Do not display internal pipeline language, raw model output, hashes or database terminology to the user.

## Page hierarchy

Each page should normally contain:

- one page title and short context line;
- one primary action;
- compact status or summary information;
- the main decision area;
- secondary detail in disclosures, drawers or dedicated subpages.

Avoid multiple banners that describe the same state. Use a single state panel for a blocking warning or failure. A successful routine save should use a brief toast or inline confirmation, not a permanent explanatory banner.

## Writing

- Use plain language and short sentences.
- Name the object and state: `Extraction failed`, `Review needs attention`, `3 follow-ups due`.
- Avoid conversational filler, repeated warnings and promotional language.
- Do not call keyword coverage an ATS score or hiring prediction.
- Keep evidence review and term detection visibly separate.
- Use `Not assessed` for work that has not run, `Unavailable` when it cannot run, and `No requirement found` only when analysis completed without finding one.
- Error messages state what happened, what was preserved and the next available action.

## Help and progressive disclosure

- Use one `About …` disclosure for concepts shared by a section.
- A help icon must have an accessible name, keyboard focus and an associated tooltip or popover.
- Tooltip-only content must not contain an essential action.
- Evidence disclosures show the exact source passage and source label.
- Long technical diagnostics belong in a dedicated diagnostic view, not the normal workflow.

## Measures

Show evidence and keyword measures as distinct peers:

- **Criteria evidenced:** saved criterion assessments supported by CV passages.
- **Terms found:** deterministic term presence only.

Place one `About matching measures` disclosure next to the pair. It should explain once that term presence is not evidence and neither measure predicts hiring outcomes. Do not repeat a disclaimer below each card.

When a measure is unavailable, show `Not assessed` plus the relevant next action. Do not show a zero that could be mistaken for a completed result.

## Tailoring studio example

- Keep the two measure cards concise: label, count and result.
- Replace their separate explanatory sentences with one `About matching measures` disclosure.
- Label the right pane `Content preview` or `Working copy`.
- Put the preview limitation behind an adjacent help control: the browser view shows extracted text and approved wording, not the source DOCX typography or pagination.
- Keep DOCX limitations next to the download state when they affect availability. Never imply that the browser preview matches the source document layout.

## Reusable components

- `AppShell`: global navigation, page landmark and responsive content width.
- `PageHeader`: title, compact context, primary action and optional status.
- `StatusBadge`: restrained semantic states with text, never colour alone.
- `MeasurePair`: evidence and terms plus one shared help disclosure.
- `FilterBar`: labelled filters, removable active filters and one result count.
- `DataTable` / `CardList`: desktop table with a narrow-screen card equivalent.
- `StatePanel`: loading, empty, validation, failure or blocked state with one next action.
- `SourceDisclosure`: exact passage, source and provenance.
- `ActionMenu`: secondary actions; destructive actions are separated and confirmed.
- `ProgressSteps`: short workflow state, not a decorative stepper.
- `AsyncButton`: idle by default; busy only for its own active request; always clears on success, failure or cancellation.
- `HelpDisclosure`: keyboard-accessible shared explanation.

## Forms and validation

- Keep labels visible; placeholders are examples, not labels.
- Validate URLs and required fields before starting work.
- Preserve valid user input after validation, extraction or network failures.
- Put field errors beside the field and a summary at the top only when several fields fail.
- Disable a submit action only when the reason is visible and understandable.
- Never clear an intake draft because extraction failed.

## Loading, empty and failure states

- Loading identifies the object: `Fetching job posting…`, `Analysing requirements…`.
- Show progress only while that request is active; opening a page must not imply background work started.
- Empty states explain what is absent and provide the relevant action.
- Failure states preserve the user's data and offer retry or an alternate path.
- Stale states show what changed and which review must be rerun; they do not silently replace saved decisions.

## Responsive and accessible behavior

- Use semantic headings, landmarks, tables, forms and buttons.
- All functions must work by keyboard with visible focus.
- Associate help, validation and status messages with their controls using accessible names and descriptions.
- Do not rely on hover or colour alone.
- At narrow widths, stack actions and convert dense tables to labelled cards without hiding contact, status or due-date fields.
- Let titles and evidence wrap. Avoid clipped text and horizontal scrolling for the primary workflow.
- Preserve logical focus after dialogs, updates and route changes.

## Completion review

Before calling a UI task complete, inspect the full screen at desktop and narrow widths for duplicated copy, then ask:

- Is any label, status, count, caveat or explanation repeated nearby?
- Is the primary decision obvious?
- Can secondary detail move behind one disclosure?
- Are important limitations still discoverable and understandable?
- Do loading and error states preserve input and offer a next action?
- Are controls keyboard accessible and correctly associated with help or errors?
- Does the screen distinguish criterion evidence from term presence?
- Does any preview or export wording overstate DOCX fidelity?

