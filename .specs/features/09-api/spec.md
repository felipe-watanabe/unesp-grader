# REST API Contract Specification

## Problem Statement

The UI and any future client need a stable, versioned HTTP interface to the question-grading pipeline. The API must be loopback-bound, restrict CORS to the local UI, accept PDF or image uploads for the student answer, the question statement, and the answer key, validate uploads, and expose health, transcription, question evaluation, history, and export endpoints.

## Goals

- [ ] Expose versioned REST endpoints under `/api/v1/...` with Pydantic v2 contracts and OpenAPI docs.
- [ ] Bind exclusively to `127.0.0.1`, enforce upload limits, and accept PDF and image documents.
- [ ] Accept the question statement as text, an uploaded document, or an embedded-in-answer flag, and treat the answer key as optional.

## Out of Scope

| Feature | Reason |
| --- | --- |
| Essay evaluation endpoint for now | Future feature; question grading is the current MVP |
| Authentication / authorization | Local single-user app on loopback |
| Rate limiting | Local app; the gateway already applies its own limits |
| Async job queue / SSE | MVP uses blocking sync POSTs with an explicit timeout |

## Assumptions & Open Questions

| Assumption / decision | Chosen default | Rationale | Confirmed? |
| --- | --- | --- | --- |
| Student-answer input | Uploaded as a PDF or image to the transcribe endpoint | The user can upload a photo or a scanned PDF answer | y |
| Enunciado input | Typed text, an uploaded PDF/image, or an embedded-in-answer flag | The question statement may already be in the answer document | y |
| Answer-key input | Optional; uploaded as a PDF or image, or omitted to derive the answer with AI | The user asked to use AI capabilities when no key is provided | y |
| Long-call strategy | Blocking sync POST with an explicit client/server timeout | Stage 2 multimodal calls can exceed typical timeouts | y |
| CORS allowlist | `http://127.0.0.1:8501` and `http://localhost:8501` only | Mandated by the initial spec | y |
| Decompression-bomb guard | `PIL.Image.MAX_IMAGE_PIXELS` plus a dimension cap and max body size | Mandated by the initial spec | y |

**Open questions:** none - all resolved or logged above.

## User Stories

### P1: Loopback-bound, safe endpoints ⭐ MVP

**User Story**: As a client, I want a health endpoint and safe, local-only endpoints so I can drive the pipeline over HTTP.

**Why P1**: This is the boundary the whole architecture rests on.

**Acceptance Criteria**:

1. The system SHALL bind FastAPI to `127.0.0.1:8000` and SHALL NOT bind to `0.0.0.0`.
2. The system SHALL configure CORS to allow only `http://127.0.0.1:8501` and `http://localhost:8501`.
3. WHEN `GET /api/v1/health` is called THEN the system SHALL return service health, the active gateway provider (masked, with zero raw keys), the keyring backend status, and SQLite readiness.
4. IF a request body exceeds the configured maximum THEN the system SHALL reject it with HTTP 413.
5. The system SHALL enforce an image dimension cap and a `PIL.Image.MAX_IMAGE_PIXELS` guard against decompression bombs.

**Independent Test**: From an external origin, confirm CORS is denied; confirm a decompression-bomb image is rejected.

### P1: Transcription (PDF or image) ⭐ MVP

**User Story**: As the UI, I want a transcribe endpoint that accepts a PDF or image student answer so I can get an editable transcription.

**Why P1**: The question-grading flow starts with transcription.

**Acceptance Criteria**:

1. WHEN `POST /api/v1/transcribe` receives a student answer as a PDF or image THEN the system SHALL rasterize it if needed, check the SHA-256 cache, run Stage 1 OCR if needed, store the document reference and transcription, and return a `TranscriptionResponse`.

**Independent Test**: Upload both a photo and a PDF to transcribe and confirm a valid transcription for each.

### P1: Question evaluation with flexible inputs ⭐ MVP

**User Story**: As the UI, I want to submit a transcribed answer with a question statement (text, file, or embedded) and an optional answer key so I can get a step-by-step grade.

**Why P1**: This is the core grading endpoint for the current MVP.

**Acceptance Criteria**:

1. WHEN `POST /api/v1/evaluate/question` receives a `transcription_id`, user-edited `linhas`, a `max_score`, an enunciado provided as typed text, an uploaded PDF/image, or an embedded-in-answer flag, and an optional answer key THEN the system SHALL run Stage 2 evaluation, persist the result and any uploaded document references, and return a `QuestionEvaluationResponse`.
2. IF the enunciado is neither provided nor marked embedded THEN the system SHALL reject the request with HTTP 400.

**Independent Test**: Transcribe a student answer, then POST it with each enunciado mode and with and without an answer key; confirm a valid `QuestionEvaluationResponse` in every case.

### P1: Report export ⭐ MVP

**User Story**: As the UI, I want an export endpoint so I can download a PDF or Markdown report of a grading session.

**Why P1**: The MVP flow ends with a downloadable result.

**Acceptance Criteria**:

1. WHEN `GET /api/v1/history/{record_id}/export?format=pdf|md` is called THEN the system SHALL stream the generated report in the requested format.

**Independent Test**: After grading a question, request both `pdf` and `md` formats and confirm valid output.

### P2: Essay evaluation (deferred)

**User Story**: As the UI, I want an essay-evaluate endpoint so I can grade essays in the future.

**Why P2**: Future feature; question grading ships first.

**Acceptance Criteria**:

1. WHEN `POST /api/v1/evaluate/essay` receives a `transcription_id`, user-edited `linhas`, and `proposta_texto` THEN the system SHALL run Stage 2 Vunesp grading, persist the result, and return an `EssayEvaluationResponse`.

**Independent Test**: Evaluate an essay and confirm a valid response.

### P2: History

**User Story**: As the UI, I want history endpoints so I can revisit past grading sessions.

**Why P2**: Completes the feature set beyond the question-grading MVP.

**Acceptance Criteria**:

1. The system SHALL support `GET /api/v1/history` and `GET /api/v1/history/{record_id}` to list and retrieve past grading sessions.

**Independent Test**: Grade a question, then list history and retrieve the record.

## Edge Cases

- IF an upload is not a decodable image or PDF THEN the system SHALL reject it with HTTP 400.
- IF `transcription_id` does not exist THEN the system SHALL return HTTP 404.
- IF the answer key is provided in an unsupported type THEN the system SHALL reject it with HTTP 400.

## Requirement Traceability

| Requirement ID | Story | Phase | Status |
| --- | --- | --- | --- |
| API-01 | P1: Loopback-bound, safe endpoints | - | Pending |
| API-02 | P1: Loopback-bound, safe endpoints | - | Pending |
| API-03 | P1: Loopback-bound, safe endpoints | - | Pending |
| API-04 | P1: Loopback-bound, safe endpoints | - | Pending |
| API-05 | P1: Loopback-bound, safe endpoints | - | Pending |
| API-06 | P1: Transcription (PDF or image) | - | Pending |
| API-07 | P1: Question evaluation with flexible inputs | - | Pending |
| API-08 | P1: Question evaluation with flexible inputs | - | Pending |
| API-09 | P1: Report export | - | Pending |
| API-10 | P2: Essay evaluation (deferred) | - | Pending |
| API-11 | P2: History | - | Pending |

**Coverage:** 11 total, 0 mapped to tasks, 11 unmapped ⚠️

## Success Criteria

- [ ] All endpoints are reachable only on `127.0.0.1:8000` and cross-origin calls from any non-UI origin fail.
- [ ] `/api/v1/health` never leaks a raw key.
- [ ] The question-grading flow works end to end over HTTP with every enunciado mode and with or without an answer key.
