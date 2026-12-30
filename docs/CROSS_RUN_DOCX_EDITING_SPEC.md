# Cross-run DOCX editing and visual verification

## Status

Implemented for unique plain main-body passages that can be located on one rendered line. Other cross-run edits remain blocked. This includes wrapped paragraphs and complex structures. A changed span can cross runs with different formatting. Replacement text takes the first affected run's formatting, so check the edited wording in Word.

Install api/requirements.txt in the V2 environment. The Windows worker requires Microsoft Word 16.0.20625.20254, PyMuPDF 1.26.5 and the same fonts for both renders. Use Check Word layout on an accepted draft. The local worker opens temporary copies read-only with macros disabled and exports PDFs. The check compares page counts (up to 20), sizes, rotation, font inventories and 144 dpi pixels. It allows 0.5 pt positional tolerance and masks the union of old and new text rectangles with a 1 pt margin. All pixels outside those masks must match. The check cannot guarantee typography inside a mask. Comparison failures write a text report under %LOCALAPPDATA%/AI Job Assistant v2/logs/layout-check.txt. Temporary page images and PDFs are removed. Success is cached by both file hashes in memory and recorded in the export manifest. Recheck after a restart or an edit. Other Word builds require revalidation.

## Goal

Allow one approved wording change to span multiple adjacent Word text runs without rebuilding the document or changing unrelated content, formatting, pagination, headers, footers, lists, tables, fields, or page setup.

## Product constraints

- The uploaded source DOCX is immutable.
- Only an accepted, evidence-backed edit at an exact source location may be applied.
- The output must be a patched copy of the source package, never a generic regenerated CV.
- A failed or inconclusive structural or visual check blocks download and explains the limitation.
- Term presence alone must never authorize a stronger claim.

## Initial supported scope

A cross-run edit is eligible only when:

1. The exact source paragraph occurs once in `word/document.xml`.
2. The changed span intersects two or more adjacent ordinary `w:t` nodes within one paragraph.
3. Every intersected text node belongs to a standard `w:r` and is outside tables, text boxes, fields, hyperlinks, tracked changes, content controls, drawings, headers and footers.
4. The edit does not insert a paragraph, line break, tab, field, image, list item, or other structure.
5. The replacement can be distributed without deleting or cloning run properties.

Everything else remains manual-only.

## Target model

Replace the current single-node target with a versioned target manifest containing:

- package part and paragraph index;
- paragraph text SHA-256 and paragraph-property SHA-256;
- ordered run/text-node segments with original text, local offsets, and run-property SHA-256;
- replacement text and approved-text SHA-256;
- source DOCX SHA-256, suggestion ID, criterion ID, and target-schema version.

The manifest is created during inspection, revalidated immediately before export, and saved with the export record.

## Patch algorithm

1. Parse OOXML with a namespace-aware XML library; do not patch cross-run content with regular expressions.
2. Resolve the unique paragraph and verify all stored hashes.
3. Compute the minimal changed span between original and approved wording.
4. Map that span to an ordered set of adjacent text nodes.
5. Keep text before the span in the first affected node and text after the span in the last affected node.
6. Put the replacement into the first affected node. Empty only the replaced portions of later affected nodes; keep their runs and run properties in place.
7. Preserve `xml:space="preserve"` where leading or trailing whitespace requires it.
8. Serialize only `word/document.xml`; retain every other ZIP entry and its metadata.
9. Reopen the output, extract text, and verify that exactly the approved textual change occurred.

If the algorithm cannot prove those conditions, it returns `unsupported` without producing a downloadable file.

## Structural verification gate

The output must satisfy all of the following:

- valid ZIP and valid OOXML XML;
- identical package-part names;
- only approved document parts changed;
- identical paragraph properties, section properties, numbering references, styles, relationships, headers and footers;
- identical run-property XML for all existing runs;
- unchanged source BLOB and source SHA-256;
- text diff contains only the approved replacement;
- output manifest identifies every changed text node.

## Visual verification gate

Use a repository-documented, reproducible renderer available in CI and local development. Pin its version. Render source and output to PDF and page PNGs using the same environment.

Required checks:

- equal page count;
- equal page dimensions and orientation;
- no clipped or missing text;
- no unexpected font substitution;
- unchanged headers, footers, bullets, alignment and paragraph spacing outside the edited line;
- image-diff masks limited to the expected edited text region, with recorded thresholds;
- a human-readable comparison artifact for failed cases.

Renderer absence, render failure, page-count change, or a diff outside the permitted region blocks download. Structural checks alone are not sufficient to enable cross-run export.

## Test fixtures

Include disposable DOCX fixtures for:

- two adjacent runs with different bold/italic/color properties;
- a replacement beginning or ending at a run boundary;
- leading/trailing spaces requiring `xml:space`;
- three-run text with an empty middle run;
- duplicate paragraphs;
- tables, hyperlinks, fields, text boxes, tracked changes and content controls;
- bullets and numbered paragraphs;
- headers, footers and multi-section page setup;
- a long CV where the edit could alter pagination;
- the representative styled CV case that currently reports a cross-run limitation.

Tests must assert both supported success and safe rejection.

## UI behaviour

- Before verification: show `Cross-run DOCX edit not yet supported` and keep download disabled.
- After implementation but before all gates pass: show the specific failed structural or visual check and keep download disabled.
- Only a fully verified target may show `DOCX-ready`.
- Never silently fall back to a regenerated document.

## Acceptance criteria

- Unit tests cover target discovery, offset mapping, whitespace, run-property preservation and unsupported structures.
- Integration tests prove source immutability, exact text diff, package integrity, manifest persistence and idempotent export.
- Rendered comparisons pass for all supported fixtures at the pinned renderer version.
- At least one real styled source CV passes structural, extraction, page-count and visual checks.
- Existing single-run tests, frontend tests, v1 regression tests and database-integrity checks still pass.
- Unsupported edits remain blocked in both API and UI until all criteria above pass.

## Rollout

1. Add read-only cross-run inspection and diagnostics.
2. Add the namespace-aware patcher behind a disabled feature flag.
3. Add structural and extraction tests.
4. Add the pinned rendering pipeline and visual-diff artifacts.
5. Verify representative real documents.
6. Enable only the exact target classes that passed every gate; leave all others blocked.
