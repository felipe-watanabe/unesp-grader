# REST API Contract Specification

## Problem Statement

The UI and any future client need a stable, versioned HTTP interface to the question-grading pipeline. The API must be loopback-bound, restrict CORS to the local UI, accept **multiple** PDF/image uploads for the response, statement, and answer key, transcribe the answer key (editable), detect questions, grade them **per-question**, and expose health, transcription, evaluation, history, and export endpoints.

## Goals

- [ ] Expose versioned REST endpoints under `/api/v1/...` with Pydantic v2 contracts and OpenAPI docs.
- [ ] Bind exclusively to `127.0.0.1`, enforce upload limits, and accept PDF and image documents.
- [ ] Accept multiple files per document; transcribe the answer key; grade a list of questions per-question.

## Out of Scope

| Feature | Reason |
| --- | --- |
| Essay evaluation endpoint for now | Future feature; question grading is the current MVP |
| Authentication / authorization | Local single-user app on loopback |
| Cross-site request protection (CSRF) / DNS-rebinding defense | Loopback bind + CORS allowlist mitigate, but a malicious webpage can still *issue* requests to `127.0.0.1:8000`; accepted residual risk for a local single-user app |
| Rate limiting | Local app; the gateway already applies its own limits |
| Async job queue / SSE | MVP uses blocking sync POSTs with an explicit timeout |

## Assumptions & Open Questions

| Assumption / decision | Chosen default | Rationale | Confirmed? |
| --- | --- | --- | --- |
| Document input | Each document (response, statement, answer key) may be one or more PDF/image uploads, combined in order | User decision: multi-photo upload | y |
| Question input | Evaluation receives a list of confirmed questions, each with a label, `max_score`, response lines, and answer-key lines | User decision: per-question grading, detected from the statement | y |
| Answer-key input | Uploaded (PDF/image, multi-file); transcribed and editable like the response; edited text + image passed to the grader | User decision | y |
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

### P1: Transcription (multi-file, question detection) ⭐ MVP

**User Story**: As the UI, I want to transcribe a response, statement, or answer key from multiple files and get the detected questions so I can build the grading flow.

**Why P1**: The whole flow starts with transcription.

**Acceptance Criteria**:

1. WHEN `POST /api/v1/transcribe` receives one or more files (images or PDFs) and a `document_type` (`response`, `statement`, or `answer_key`) THEN the system SHALL rasterize/normalize them in order, check the SHA-256 cache, run Stage 1 OCR if needed, store the documents and transcription, and return a `TranscriptionResponse`.
2. WHEN the `document_type` is `statement` THEN the response SHALL include the detected questions (labels and text).
3. The system SHALL transcribe the answer key the same way as the response, returning an editable line-by-line transcription.

**Independent Test**: Upload multiple photos as a `statement`; confirm a transcription and a list of detected questions.

### P1: Per-question evaluation ⭐ MVP

**User Story**: As the UI, I want to submit a list of confirmed questions so each is graded separately with its own partial credit.

**Why P1**: This is the core grading endpoint for the current MVP.

**Acceptance Criteria**:

1. WHEN `POST /api/v1/evaluate` receives a list of confirmed questions, each with a label, `max_score`, response lines, answer-key lines, and the document references for the images THEN the system SHALL run Stage 2 per-question, persist the results and document references, and return per-question results.
2. IF a question lacks a `max_score` THEN the system SHALL reject the request with HTTP 400.
3. IF the answer key is provided in an unsupported type THEN the system SHALL reject the request with HTTP 400.

**Independent Test**: Submit two questions; confirm two separate results, each with its own score.

### P1: Report export ⭐ MVP

**User Story**: As the UI, I want an export endpoint so I can download a PDF or Markdown report of a grading session.

**Why P1**: The MVP flow ends with a downloadable result.

**Acceptance Criteria**:

1. WHEN `GET /api/v1/history/{record_id}/export?format=pdf|md` is called THEN the system SHALL stream the generated report in the requested format.

**Independent Test**: After grading, request both `pdf` and `md` formats and confirm valid output.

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

**Independent Test**: Grade questions, then list history and retrieve a record.

## Edge Cases

- IF an upload is not a decodable image or PDF THEN the system SHALL reject it with HTTP 400.
- IF a referenced `record_id` does not exist THEN the system SHALL return HTTP 404.
- IF a statement contains no recognizable enumeration THEN the system SHALL return a single unlabeled question.

## Requirement Traceability

| Requirement ID | Story | Phase | Status |
| --- | --- | --- | --- |
| API-01 | P1: Loopback-bound, safe endpoints | - | Pending |
| API-02 | P1: Loopback-bound, safe endpoints | - | Pending |
| API-03 | P1: Loopback-bound, safe endpoints | - | Pending |
| API-04 | P1: Loopback-bound, safe endpoints | - | Pending |
| API-05 | P1: Loopback-bound, safe endpoints | - | Pending |
| API-06 | P1: Transcription (multi-file, question detection) | - | Pending |
| API-07 | P1: Transcription (multi-file, question detection) | - | Pending |
| API-08 | P1: Transcription (multi-file, question detection) | - | Pending |
| API-09 | P1: Per-question evaluation | - | Pending |
| API-10 | P1: Per-question evaluation | - | Pending |
| API-11 | P1: Per-question evaluation | - | Pending |
| API-12 | P1: Report export | - | Pending |
| API-13 | P2: Essay evaluation (deferred) | - | Pending |
| API-14 | P2: History | - | Pending |

**Coverage:** 14 total, 0 mapped to tasks, 14 unmapped ⚠️

## Success Criteria

- [ ] All endpoints are reachable only on `127.0.0.1:8000` and cross-origin calls from any non-UI origin fail.
- [ ] `/api/v1/health` never leaks a raw key.
- [ ] A statement with multiple questions yields detected questions, and evaluation returns per-question results.
