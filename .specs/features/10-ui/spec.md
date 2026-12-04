# Streamlit Thin Client Specification

## Problem Statement

Users need a web interface to upload multi-photo documents (response, statement, answer key), confirm which detected questions to grade, edit the response and answer key transcriptions, and read per-question results. The UI must remain a thin HTTP client so it can later be replaced by a Flutter or Tauri client, and it must be entirely in pt-BR.

## Goals

- [ ] Drive the question-grading flow over HTTP to `API_BASE_URL` with zero imports from backend packages.
- [ ] Accept multiple files per document; confirm detected questions; edit the response and answer key; enter per-question `max_score`.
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
| Import boundary enforcement | An architectural test asserts `src/ui/` has zero imports from backend packages (including `src/api`/`src.cli`) | Mandated by the initial spec + user decision | y |
| Editable transcription state | Streamlit session state holds in-memory line edits for both response and answer key before submission | Human-in-the-loop OCR corrections need edit-before-grade | y |
| Document upload | Multi-file uploaders for response, statement, and answer key (PDF or image) | User decision: multi-photo upload | y |
| Question confirmation | A checklist of detected questions (from the statement); the user checks which to grade | User decision | y |
| Enunciado input | Text box, a multi-file PDF/image uploader, or a checkbox marking it embedded in the student answer (embedded re-transcribes the response as `statement` for question detection) | The question statement may already be in the answer document | y |
| Answer-key input | Optional multi-file PDF/image uploader; transcribed and editable; omitted means the grader derives the answer with AI | User decision | y |

**Open questions:** none - all resolved or logged above.

## User Stories

### P1: Question-grading flow ⭐ MVP

**User Story**: As a grader, I want to upload multi-photo documents, confirm the questions to grade, edit the response and answer key, get per-question results, and download a report so I can grade a full question set end to end.

**Why P1**: This is the demo-able vertical slice the user sees.

**Acceptance Criteria**:

1. The system SHALL connect exclusively to `API_BASE_URL` (default `http://127.0.0.1:8000/api/v1`) via httpx.
2. The system SHALL render every user-facing string in pt-BR.
3. WHEN a user uploads one or more files as the response and provides the statement (text, file, or embedded in the response) THEN the system SHALL call the transcribe endpoint and display an editable line-by-line transcription.
4. WHEN the statement yields detected questions THEN the system SHALL display a checklist of questions and SHALL let the user confirm which ones to grade.
5. WHEN a user uploads an answer key THEN the system SHALL display its editable transcription alongside the response transcription.
6. The system SHALL let the user enter a maximum point value (`max_score`) for each confirmed question.
7. WHEN the user submits the confirmed questions THEN the system SHALL call the evaluate endpoint and display per-question step-by-step feedback, partial credit, and score; IF no answer key was uploaded THEN the system SHALL display the AI-derived answer for each question.
8. The system SHALL provide a download button that hits `/api/v1/history/{record_id}/export` for the report.

**Independent Test**: Run the full multi-question flow through the UI and confirm detection, confirmation, editing, per-question grading, and download work without touching the backend directly.

### P1: Architectural import boundary ⭐ MVP

**User Story**: As an architect, I want the UI to be provably decoupled so a future client can replace it without rewriting business logic.

**Why P1**: This is a hard architectural guarantee, not a feature.

**Acceptance Criteria**:

1. The system SHALL ensure no module under `src/ui/` imports from `src/core/`, `src/gateway/`, `src/vision/`, `src/pipeline/`, `src/db/`, `src/export/`, `src/api/`, or `src/cli/`.

**Independent Test**: A test walks `src/ui/` imports and asserts none resolve to backend packages.

### P2: Essay mode and history

**User Story**: As a grader, I want essay mode and history browsing so I can handle more workflows from one screen.

**Why P2**: Future/extended features beyond the question-grading MVP.

**Acceptance Criteria**:

1. WHEN the user selects Essay mode THEN the system SHALL accept a student answer and `proposta_texto` and call the essay-evaluate endpoint.
2. WHEN the user selects a history record THEN the system SHALL retrieve and display its transcription and results.

**Independent Test**: Switch to Essay mode, evaluate, then retrieve a session from history.

## Edge Cases

- IF the backend is unreachable THEN the system SHALL show a pt-BR connection error with the health-badge state, not a traceback.
- IF a transcription line is edited to empty THEN the system SHALL exclude it from the submission payload.
- IF no question is confirmed THEN the system SHALL disable the evaluate action and prompt the user to confirm at least one question.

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
| UI-08 | P1: Question-grading flow | - | Pending |
| UI-09 | P1: Architectural import boundary | - | Pending |
| UI-10 | P2: Essay mode and history | - | Pending |
| UI-11 | P2: Essay mode and history | - | Pending |

**Coverage:** 11 total, 0 mapped to tasks, 11 unmapped ⚠️

## Success Criteria

- [ ] The full multi-question flow completes through the UI with no direct backend interaction.
- [ ] The import-boundary test passes with zero violations.
- [ ] No English string appears in any user-facing UI element.
