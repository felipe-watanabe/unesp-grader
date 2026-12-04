# Streamlit Thin Client Specification

## Problem Statement

Users need a web interface to upload a student answer, provide the question statement in whatever form they have, optionally upload an answer key, review the transcription, and read the step-by-step grade. The UI must remain a thin HTTP client so it can later be replaced by a Flutter or Tauri client, and it must be entirely in pt-BR.

## Goals

- [ ] Drive the question-grading flow over HTTP to `API_BASE_URL` with zero imports from backend packages.
- [ ] Accept the question statement as text, an uploaded PDF/image, or embedded in the student answer, and make the answer key optional.
- [ ] Render a fully pt-BR interface for question grading, with essay grading as a future mode.

## Out of Scope

| Feature | Reason |
| --- | --- |
| Essay mode for now | Future feature; question grading is the current MVP |
| Native mobile clients | Future; only the boundary is prepared |
| Offline operation | The UI always requires the local API |
| User accounts / auth | Local single-user app |

## Assumptions & Open Questions

| Assumption / decision | Chosen default | Rationale | Confirmed? |
| --- | --- | --- | --- |
| HTTP client | `httpx` | Mandated by the initial spec | y |
| Import boundary enforcement | An architectural test asserts `src/ui/` has zero imports from backend packages | Mandated by the initial spec | y |
| Editable transcription state | Streamlit session state holds in-memory line edits before submission | Human-in-the-loop OCR corrections need edit-before-grade | y |
| Enunciado input | Text box, a PDF/image uploader, or a checkbox marking it embedded in the student answer | The question statement may already be in the answer document | y |
| Answer-key input | Optional PDF/image uploader; omitted means the grader derives the answer with AI | The user asked to use AI capabilities when no key is provided | y |

**Open questions:** none - all resolved or logged above.

## User Stories

### P1: Question-grading flow ⭐ MVP

**User Story**: As a grader, I want to upload a student answer, provide the question statement in whatever form I have, optionally upload an answer key, edit the transcription, get the step-by-step grade, and download a report so I can grade a question end to end.

**Why P1**: This is the demo-able vertical slice the user sees.

**Acceptance Criteria**:

1. The system SHALL connect exclusively to `API_BASE_URL` (default `http://127.0.0.1:8000/api/v1`) via httpx.
2. The system SHALL render every user-facing string in pt-BR.
3. WHEN a user uploads a student answer as a PDF or image THEN the system SHALL call the transcribe endpoint and display an editable line-by-line transcription, and SHALL offer a checkbox to mark that the question statement is already in the document.
4. The system SHALL let the user provide the enunciado by typing or pasting text, uploading a PDF or image, or marking it as embedded in the student answer, and SHALL let the user enter the question's maximum point value.
5. WHEN the user submits with an uploaded answer key THEN the system SHALL call the question-evaluate endpoint with that key and display the step-by-step feedback, partial credit, and score.
6. IF no answer key is uploaded THEN the system SHALL call the question-evaluate endpoint without a key so the grader derives the correct answer, and SHALL display the derived answer alongside the feedback.
7. The system SHALL provide a download button that hits `/api/v1/history/{record_id}/export` for the report.

**Independent Test**: Run the full question flow through the UI with each enunciado mode and with and without an answer key; confirm transcription, grading, and download work without touching the backend directly.

### P1: Architectural import boundary ⭐ MVP

**User Story**: As an architect, I want the UI to be provably decoupled so a future client can replace it without rewriting business logic.

**Why P1**: This is a hard architectural guarantee, not a feature.

**Acceptance Criteria**:

1. The system SHALL ensure no module under `src/ui/` imports from `src/core/`, `src/gateway/`, `src/vision/`, `src/pipeline/`, `src/db/`, or `src/export/`.

**Independent Test**: A test walks `src/ui/` imports and asserts none resolve to backend packages.

### P2: Essay mode, history, and model overrides

**User Story**: As a grader, I want essay mode, history browsing, and model overrides so I can handle more workflows from one screen.

**Why P2**: Future/extended features beyond the question-grading MVP.

**Acceptance Criteria**:

1. WHEN the user selects Essay mode THEN the system SHALL accept a student answer and `proposta_texto` and call the essay-evaluate endpoint.
2. WHEN the user selects a history record THEN the system SHALL retrieve and display its transcription and results.
3. The system SHALL send model overrides as request parameters.

**Independent Test**: Switch to Essay mode, evaluate, then retrieve the session from history.

## Edge Cases

- IF the backend is unreachable THEN the system SHALL show a pt-BR connection error with the health-badge state, not a traceback.
- IF a transcription line is edited to empty THEN the system SHALL exclude it from the submission payload.
- IF the user selects both an uploaded answer key and no-key mode THEN the system SHALL prefer the uploaded answer key.

## Requirement Traceability

| Requirement ID | Story | Phase | Status |
| --- | --- | --- | --- |
| UI-01 | P1: Question-grading flow | - | Pending |
| UI-02 | P1: Question-grading flow | - | Pending |
| UI-03 | P1: Question-grading flow | - | Pending |
| UI-04 | P1: Question-grading flow | - | Pending |
| UI-05 | P1: Question-grading flow | - | Pending |
| UI-06 | P1: Question-grading flow | - | Pending |
| UI-07 | P1: Question-grading flow | - | Pending |
| UI-08 | P1: Architectural import boundary | - | Pending |
| UI-09 | P2: Essay mode, history, and model overrides | - | Pending |
| UI-10 | P2: Essay mode, history, and model overrides | - | Pending |
| UI-11 | P2: Essay mode, history, and model overrides | - | Pending |

**Coverage:** 11 total, 0 mapped to tasks, 11 unmapped ⚠️

## Success Criteria

- [ ] The full question flow completes through the UI with no direct backend interaction.
- [ ] The import-boundary test passes with zero violations.
- [ ] No English string appears in any user-facing UI element.
