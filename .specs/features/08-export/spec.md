# Report Export Specification

## Problem Statement

A grading result is only useful if it can be shared or archived. The app must generate identical PDF and Markdown reports in pt-BR from any grading session, without depending on platform-specific PDF tooling.

## Goals

- [ ] Generate Markdown and PDF reports in pt-BR from a grading session.
- [ ] Produce PDFs identically across Windows, Ubuntu, and macOS using a pure-Python engine.

## Out of Scope

| Feature | Reason |
| --- | --- |
| Embedding the original image in the PDF | Later enhancement |
| DOCX / other formats | Markdown and PDF cover the need |
| Report templating/custom branding | Fixed layout is sufficient |

## Assumptions & Open Questions

| Assumption / decision | Chosen default | Rationale | Confirmed? |
| --- | --- | --- | --- |
| PDF engine | `fpdf2` in the backend | Pure Python, identical output on all OSes, downloadable by any HTTP client | y |
| Report language | pt-BR | Mandated by the language/localization mandate | y |
| LGPD note | A short data-retention/anonymization note in report headers | Handwritten exams are sensitive personal data under LGPD | y |
| Third-party processing | Exam images and text are sent to the configured gateway provider for transcription/grading | Acknowledged; no additional telemetry; the LGPD header note is the user-facing disclosure | y |

**Open questions:** none - all resolved or logged above.

## User Stories

### P1: Generate PDF and Markdown reports ⭐ MVP

**User Story**: As a grader, I want to download a Markdown or PDF report of a grading session so I can share and archive feedback.

**Why P1**: The MVP vertical slice ends with a downloadable result.

**Acceptance Criteria**:

1. WHEN a report is requested THEN the system SHALL generate a Markdown report in pt-BR with a section per graded question, each containing the question statement, the response, the score, step-by-step rationale, partial credit, and feedback.
2. WHEN a PDF report is requested THEN the system SHALL generate the PDF via fpdf2 with the same content as the Markdown report.
3. The system SHALL include the LGPD data-retention/anonymization note in report headers.

**Independent Test**: Export a completed grading session to both formats and confirm the content matches and the LGPD note appears.

## Edge Cases

- IF a report is requested for a record with no completed evaluation THEN the system SHALL return a clear error.
- IF a character in the transcription is not representable in the PDF font THEN the system SHALL fall back to a safe glyph rather than crash.

## Requirement Traceability

| Requirement ID | Story | Phase | Status |
| --- | --- | --- | --- |
| EXPT-01 | P1: Generate PDF and Markdown reports | - | Pending |
| EXPT-02 | P1: Generate PDF and Markdown reports | - | Pending |
| EXPT-03 | P1: Generate PDF and Markdown reports | - | Pending |

**Coverage:** 3 total, 0 mapped to tasks, 3 unmapped ⚠️

## Success Criteria

- [ ] PDF output is byte-identical across Windows, Ubuntu, and macOS for the same session.
- [ ] Reports are fully pt-BR and carry the LGPD note.
