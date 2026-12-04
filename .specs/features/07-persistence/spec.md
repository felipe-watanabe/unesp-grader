# Persistence & Repository Specification

## Problem Statement

Grading sessions must survive restarts, and re-running Stage 2 on the same answer must not re-bill OCR. The app needs a SQLite store under the user's data directory with a transcription cache keyed to the preprocessed image, plus on-disk storage for the response, statement, and answer-key documents (each possibly multiple PDFs/images), the detected questions, and per-question results.

## Goals

- [ ] Store the database and uploaded documents under `platformdirs.user_data_dir("unesp-grader")`, never the CWD.
- [ ] Cache Stage 1 transcriptions so Stage 2 iteration never re-pays for OCR.
- [ ] Store multi-file documents, detected questions, and per-question results per session.
- [ ] Version the schema from day one for non-destructive migration.

## Out of Scope

| Feature | Reason |
| --- | --- |
| Multi-user concurrent access | Single local user per installation |
| Cloud sync / backup | Local-first by design |
| Cache eviction policy | Cache size is negligible for single-user use |

## Assumptions & Open Questions

| Assumption / decision | Chosen default | Rationale | Confirmed? |
| --- | --- | --- | --- |
| Schema versioning mechanism | `schema_version` pragma | Lighter than Alembic for a single DB | y |
| Async access | `aiosqlite`, or `sqlite3` in a threadpool | Matches the async FastAPI stack | y |
| Journal mode | `PRAGMA journal_mode=WAL` | Mandated by the initial spec | y |
| Cache key | Preprocessed image SHA-256 + `OCR_MODEL` + preprocessor version | Preprocessor changes must invalidate the cache | y |
| Document storage | Response, statement, and answer-key documents, each possibly multiple files, under `.../uploads`; DB stores references/checksums only | User decision: multi-photo upload | y |
| Session shape | A session holds its documents, detected questions, and per-question results | User decision: per-question grading | y |

**Open questions:** none - all resolved or logged above.

## User Stories

### P1: Durable storage and OCR cache ⭐ MVP

**User Story**: As a user, I want grading sessions persisted and OCR cached so I can iterate on grading without re-paying for transcription.

**Why P1**: Persistence and caching are core to the cost and correctness of the grading loop.

**Acceptance Criteria**:

1. The system SHALL store the SQLite database at `platformdirs.user_data_dir("unesp-grader")/unesp_grader.db` with `PRAGMA journal_mode=WAL`.
2. WHEN a transcription is requested THEN the system SHALL check a cache keyed by preprocessed-image SHA-256 plus `OCR_MODEL` plus preprocessor version before invoking OCR.
3. IF a cached transcription exists for the same key THEN the system SHALL return it without re-invoking OCR.
4. The system SHALL persist uploaded documents (response, statement, and answer key, each possibly multiple files) under `platformdirs.user_data_dir("unesp-grader")/uploads` and SHALL store only the file references or checksums in the database.
5. WHEN an answer key is uploaded THEN the system SHALL persist it under the same uploads directory and SHALL record its reference with the evaluation.

**Independent Test**: Transcribe the same image twice; confirm OCR runs once and the second call hits the cache. Upload a multi-page PDF answer key and confirm all its references are stored.

### P1: Questions and per-question results ⭐ MVP

**User Story**: As a user, I want detected questions and their per-question results stored with the session so history and reports reflect them.

**Why P1**: Per-question grading requires persisting per-question results.

**Acceptance Criteria**:

1. The system SHALL store the detected questions (labels, text, matched response section, and matched answer-key section) with their session.
2. The system SHALL store each question's result (score, partial credit, rationale, and reference-answer flag) with the session.

**Independent Test**: Grade two questions; confirm the session persists both questions and both results.

### P2: Schema versioning and history

**User Story**: As a developer, I want a versioned schema and history access so future changes are non-destructive and past sessions are retrievable.

**Why P2**: Builds the foundation for history endpoints and future migrations.

**Acceptance Criteria**:

1. The system SHALL record and check a `schema_version` so schema changes migrate non-destructively.
2. The system SHALL support listing and retrieving past grading sessions.

**Independent Test**: Bump the schema version and confirm migration; list sessions and retrieve one by id.

## Edge Cases

- IF the uploads directory does not exist THEN the system SHALL create it on first use.
- IF the data directory is created on first use THEN the system SHALL create it with restrictive permissions (`0700` on POSIX) and store the DB and uploaded files with `0600`.
- IF an uploaded filename contains path separators or control characters THEN the system SHALL store the file under a server-generated name and treat the original name as sanitized display metadata.
- IF an uploaded document exceeds the dimension cap THEN the system SHALL reject it before storage.
- IF a session has no confirmed questions THEN the system SHALL persist the documents and transcription without any results.

## Requirement Traceability

| Requirement ID | Story | Phase | Status |
| --- | --- | --- | --- |
| PERS-01 | P1: Durable storage and OCR cache | - | Pending |
| PERS-02 | P1: Durable storage and OCR cache | - | Pending |
| PERS-03 | P1: Durable storage and OCR cache | - | Pending |
| PERS-04 | P1: Durable storage and OCR cache | - | Pending |
| PERS-05 | P1: Durable storage and OCR cache | - | Pending |
| PERS-06 | P1: Questions and per-question results | - | Pending |
| PERS-07 | P1: Questions and per-question results | - | Pending |
| PERS-08 | P2: Schema versioning and history | - | Pending |
| PERS-09 | P2: Schema versioning and history | - | Pending |

**Coverage:** 9 total, 0 mapped to tasks, 9 unmapped ⚠️

## Success Criteria

- [ ] Re-running Stage 2 on the same answer never re-invokes OCR.
- [ ] No document or database file is written into the repository working directory.
- [ ] A session with two questions persists both questions and both results.
