# Persistence & Repository Specification

## Problem Statement

Grading sessions must survive restarts, and re-running Stage 2 on the same answer must not re-bill OCR. The app needs a SQLite store under the user's data directory with a transcription cache keyed to the preprocessed image, plus on-disk storage for student-answer and answer-key documents (PDFs and images) that never lands in the working directory.

## Goals

- [ ] Store the database and uploaded documents under `platformdirs.user_data_dir("unesp-grader")`, never the CWD.
- [ ] Cache Stage 1 transcriptions so Stage 2 iteration never re-pays for OCR.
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
| Document storage | Student answers and answer keys both under `.../uploads` | Both are uploaded PDFs/images; store only reference/checksum in DB | y |

**Open questions:** none - all resolved or logged above.

## User Stories

### P1: Durable storage and OCR cache ⭐ MVP

**User Story**: As a user, I want grading sessions persisted and OCR cached so I can iterate on grading without re-paying for transcription.

**Why P1**: Persistence and caching are core to the cost and correctness of the grading loop.

**Acceptance Criteria**:

1. The system SHALL store the SQLite database at `platformdirs.user_data_dir("unesp-grader")/unesp_grader.db` with `PRAGMA journal_mode=WAL`.
2. WHEN a transcription is requested THEN the system SHALL check a cache keyed by preprocessed-image SHA-256 plus `OCR_MODEL` plus preprocessor version before invoking OCR.
3. IF a cached transcription exists for the same key THEN the system SHALL return it without re-invoking OCR.
4. The system SHALL persist uploaded student-answer documents (images and PDFs) under `platformdirs.user_data_dir("unesp-grader")/uploads` and SHALL store only the file reference or checksum in the database.
5. WHEN an answer key is uploaded THEN the system SHALL persist it under the same uploads directory and SHALL record its reference with the evaluation.

**Independent Test**: Transcribe the same image twice; confirm OCR runs once and the second call hits the cache. Upload a PDF answer key and confirm its reference is stored with the evaluation.

### P2: Schema versioning and history

**User Story**: As a developer, I want a versioned schema and history access so future changes are non-destructive and past sessions are retrievable.

**Why P2**: Builds the foundation for history endpoints and future migrations.

**Acceptance Criteria**:

1. The system SHALL record and check a `schema_version` so schema changes migrate non-destructively.
2. The system SHALL support listing and retrieving past grading sessions.

**Independent Test**: Bump the schema version and confirm migration; list sessions and retrieve one by id.

## Edge Cases

- IF the uploads directory does not exist THEN the system SHALL create it on first use.
- IF an uploaded document exceeds the dimension cap THEN the system SHALL reject it before storage.

## Requirement Traceability

| Requirement ID | Story | Phase | Status |
| --- | --- | --- | --- |
| PERS-01 | P1: Durable storage and OCR cache | - | Pending |
| PERS-02 | P1: Durable storage and OCR cache | - | Pending |
| PERS-03 | P1: Durable storage and OCR cache | - | Pending |
| PERS-04 | P1: Durable storage and OCR cache | - | Pending |
| PERS-05 | P1: Durable storage and OCR cache | - | Pending |
| PERS-06 | P2: Schema versioning and history | - | Pending |
| PERS-07 | P2: Schema versioning and history | - | Pending |

**Coverage:** 7 total, 0 mapped to tasks, 7 unmapped ⚠️

## Success Criteria

- [ ] Re-running Stage 2 on the same answer never re-invokes OCR.
- [ ] No document or database file is written into the repository working directory.
