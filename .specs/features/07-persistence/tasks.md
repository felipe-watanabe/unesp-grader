# Persistence & Repository Tasks

## Execution Protocol (MANDATORY -- do not skip)

Implement these tasks with the `tlc-spec-driven` skill: **activate it by name and follow its Execute flow and Critical Rules.** Do not search for skill files by filesystem path. The skill is the source of truth for the full flow (per-task cycle, sub-agent delegation, adequacy review, Verifier, discrimination sensor).

**If the skill cannot be activated, STOP and tell the user - do not proceed without it.**

---

**Design**: none — 07-persistence is a Medium feature; no separate `design.md` is warranted. The full six-table schema and every design decision are recorded inline below and in each task.

**Status**: Draft

---

> **Scope note (updated spec).** This regeneration replaces the stale single-document/single-result flow with the UPDATED spec: multi-document storage (PERS-04/05 — response, statement, and answer-key documents, each possibly MULTIPLE files), and questions + per-question results (PERS-06/07). The schema below therefore models documents as two tables (`documents` + `document_files`), the session's transcriptions as three columns, and detected questions + per-question results as two child tables.

## Inline design decisions

- **Modules & API**: three modules under a new `src/db` package — `repository.py` (SQLite: connection, schema/migration, OCR cache, document/file references, questions + per-question results, sessions), `storage.py` (filesystem: save one uploaded file under `uploads`, SHA-256, dimension cap), and `cache_key.py` (pure cache-key composition). `src/db/__init__.py` is an empty package marker. Downstream (`09-api`, `08-export`) imports via `from src.db.repository import open_repository, Repository`, `from src.db.storage import save_document_file, DocumentTooLargeError`, and `from src.db.cache_key import cache_key_for`.
- **Storage paths (PERS-01)**: `get_data_dir()` returns `Path(platformdirs.user_data_dir("unesp-grader"))`; `get_db_path()` returns `get_data_dir() / "unesp_grader.db"`; `get_uploads_dir()` returns `get_data_dir() / "uploads"`. No database or document file is ever written to the CWD.
- **Async + single-writer (PERS-01)**: one `aiosqlite.Connection` per `Repository`, opened against the resolved DB path with `PRAGMA journal_mode=WAL` and `PRAGMA foreign_keys=ON`. The connection is the single writer; every write method acquires a module-scoped `asyncio.Lock` so concurrent tasks never interleave a multi-statement write. Reads do not take the lock (SQLite permits concurrent readers).
- **SQL safety (parameterized queries only)**: every SQL statement uses `?` placeholders via `aiosqlite.execute(sql, params)`; user-controlled text (`label`, `text`, `response_section`, `answer_key_section`, `feedback`, `original_filename`) is never string-concatenated into SQL.
- **Schema versioning (PERS-08)**: SQLite's native `PRAGMA user_version` is the `schema_version` field. `SCHEMA_VERSION = 1` is a module constant; `_migrate()` reads `user_version`, applies the full schema when it is `0` (fresh), then sets it to `SCHEMA_VERSION`. A DB with `user_version > SCHEMA_VERSION` raises a clear error (refuse to downgrade). Non-destructive, incremental.
- **Schema (six tables)**: a document is a *logical* entity (one row in `documents`) composed of one or more *files* (rows in `document_files`, ordered by `position`). The DB stores only references/checksums (never document bytes); bytes live under `uploads`.

  ```
  transcription_cache(cache_key TEXT PRIMARY KEY, transcription_json TEXT NOT NULL, created_at TEXT NOT NULL)
  documents(id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, created_at TEXT NOT NULL)
  document_files(id INTEGER PRIMARY KEY AUTOINCREMENT, document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
                 position INTEGER NOT NULL, storage_path TEXT NOT NULL, sha256 TEXT NOT NULL, original_filename TEXT NOT NULL)
  sessions(id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL,
           response_document_id INTEGER REFERENCES documents(id), statement_document_id INTEGER REFERENCES documents(id),
           answer_key_document_id INTEGER REFERENCES documents(id),
           response_transcription_json TEXT NOT NULL, statement_transcription_json TEXT, answer_key_transcription_json TEXT)
  questions(id INTEGER PRIMARY KEY AUTOINCREMENT, session_id INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
            position INTEGER NOT NULL, label TEXT NOT NULL, text TEXT NOT NULL,
            response_section TEXT NOT NULL, answer_key_section TEXT)
  question_results(id INTEGER PRIMARY KEY AUTOINCREMENT, session_id INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
                   question_id INTEGER NOT NULL REFERENCES questions(id) ON DELETE CASCADE, key_source TEXT NOT NULL,
                   derived_answer TEXT, score REAL NOT NULL, max_score REAL NOT NULL, steps_json TEXT NOT NULL, feedback TEXT NOT NULL)
  ```

  `documents.kind` is one of `"response"`, `"statement"`, `"answer_key"` (enforced by a `CHECK`). `question_results.key_source` is the reference-answer flag (`"uploaded"` | `"ai_derived"`); `steps_json` is the serialized `list[StepFeedback]` carrying partial credit (`awarded_points`/`maximum_points`) and per-step rationale.
- **OCR cache (PERS-02/03)**: the cache key is `sha256(<enhanced-image PNG bytes>) : <resolved OCR model> : <preprocessor_version>`, composed by the pure `cache_key_for()`. The repository stores/returns full `Transcription` objects (serialized via `model_dump_json()` / `model_validate_json()`), so a cache hit returns the transcription with no OCR invocation.
- **DTOs**: `@dataclass(frozen=True)` records `StoredFile` (storage.py), and `FileRecord`, `DocumentRecord`, `QuestionRecord`, `SessionSummary`, `SessionRecord` (repository.py). Pydantic `Transcription` (`src/pipeline/transcriber.py`), `Question` (`src/pipeline/questions.py`), and `QuestionResult`/`StepFeedback`/`KeySource` (`src/pipeline/evaluator.py`) are imported for typed (de)serialization.
- **Document storage (PERS-04/05)**: `save_document_file(data, *, original_filename)` writes one file's bytes to `get_uploads_dir()` (created on first use), computes its SHA-256, and returns a `StoredFile` reference. `save_document(kind, files)` groups an ordered list of `StoredFile`s into one `documents` row plus one `document_files` row per file (`position` = list order). A dimension cap (`MAX_UPLOAD_DIMENSION`) rejects oversized images before any write.
- **Questions & results (PERS-06/07)**: `save_questions(session_id, questions, response_sections, answer_key_sections)` stores each detected `Question` (`label` + `text`, mapped from `.texto`) together with its matched response and answer-key sections — from `05-transcription`'s `match_sections()` outputs, `response_sections[label]` and `answer_key_sections[label]`, defaulting to `""` (empty response/no match) and `NULL` (answer key absent) — and returns a `{label -> question_id}` map. `save_question_results(session_id, results, question_ids)` stores one `question_results` row per `QuestionResult`, linking to its detected question via the map and persisting `key_source`, `derived_answer`, `score`, `max_score`, `steps_json` (partial credit + rationale), and `feedback`.
- **Session shape**: `create_session(...)` records the session row (document refs + up to three transcriptions), then the detected questions and per-question results. The answer-key reference (`answer_key_document_id`) is stored alongside the evaluation in the same row; it may be `None` (optional answer key).

## Open decisions (surface before Execute — do not silently resolve)

1. **"A document = multiple files" model.** Chosen: two tables — `documents` (logical) + `document_files` (one row per file, `position` = order). Alternative: a single flattened table keyed by `(document_id, position)`. Confirm the two-table split.
2. **Which transcriptions a session stores.** Chosen: the response transcription is required (`response_transcription_json NOT NULL`); statement and answer-key transcriptions are nullable columns, because AD-004 makes all three first-class transcribed documents. Alternative: store only the response transcription. Confirm three columns (vs response-only).
3. **Result → question linkage.** Chosen: link by `label` — `save_questions` returns `{label -> question_id}`; `save_question_results` keys each result's `question_id` off `result.label`. Confirmed questions are a subset of detected questions, so every result maps to a detected question; an unknown label is a data-integrity error. Confirm label-based linkage.
4. **`image_sha256` byte source.** The cache key hashes the **enhanced grayscale CLAHE PNG bytes** (what Stage 1 OCR consumes, per 04-vision's decided contract). The SHA-256 is computed by the *caller* (pipeline wiring), not 07; `cache_key_for()` takes the hex string. Confirm enhanced-PNG-bytes + caller-computed.
5. **`OCR_MODEL` component.** Chosen: the **resolved** model slug (post-fallback, from 05-transcription's `resolve_ocr_model`), supplied by the caller, so the cache matches what actually ran. Confirm resolved (not the raw `settings.ocr_model`).
6. **`preprocessor_version` source.** 04-vision exposes `PREPROCESSOR_VERSION = "1"` in `src/vision/preprocessor.py`; the caller passes it into `cache_key_for()`. Confirm that constant is the source (07 does not define its own).
7. **`SessionSummary.total_score` for result-less sessions.** Chosen: `float`, computed as `sum(score)` over `question_results`, `0.0` when the session has no results (edge case: "no confirmed questions"). A `None` sentinel would distinguish "no results" from "scored zero"; confirm `0.0` is acceptable for the MVP history list.
8. **Dimension cap value + PDF applicability — RESOLVED.** `MAX_UPLOAD_DIMENSION = 8000` px, enforced on image uploads via Pillow dimensions (image-only). PDF page-dimension/pixel checking is handled by `04-vision`'s `rasterize_pdf` (`MAX_RASTERIZE_DIMENSION`/`MAX_RASTERIZE_PIXELS`), not by 07.
9. **Question text field naming.** Chosen: the DB column and `QuestionRecord` use English `text`, mapped from 05-transcription's `Question.texto`. Confirm the English field name (consistent with the language mandate).
10. **Evaluation totals.** Chosen: `total_score`/`total_max_score` are NOT stored as columns — they are recomputed from `question_results` (and `get_session` reconstructs the `list[QuestionResult]`, letting 08-export rebuild `EvaluationResult`). Confirm recompute-not-store.
11. **Async test mechanism — RESOLVED.** `pytest-asyncio` with `asyncio_mode = "auto"` is already added by `01-platform` T1 (dev deps + `[tool.pytest.ini_options]`).

## Test Coverage Matrix

> Generated from `AGENTS.md` (project guidelines: pytest + mypy + ruff; tests authored in every task, executed only in the final Test Execution phase) and the spec. The repository layer is `integration`: real `aiosqlite` against a `tmp_path` DB file and a `tmp_path` uploads dir — no shared state, no network, no live model calls. Document storage (filesystem + SHA-256 + dimension cap) is also `integration`. Only the pure cache-key composition helper is `unit`. All test files are new under `tests/`.

| Code Layer | Required Test Type | Coverage Expectation | Location Pattern | Run Command (used only in the Test Execution phase) |
| --- | --- | --- | --- | --- |
| Cache-key helper (`cache_key_for`) | unit | PERS-02 1:1 — deterministic composition; each of the three components (SHA-256, model, version) changes the key; unambiguous separator/order | `tests/test_cache_key.py` | `pytest -q -m "not integration"` |
| Repository (`open_repository`, `Repository`: connection, schema/migration, cache get/put, document/file references, questions + per-question results, session create/list/get) | integration | PERS-01/02/03/04/05/06/07/08/09 1:1 to ACs + the three listed edge cases (uploads-dir creation, dimension-cap rejection, no-confirmed-questions) — WAL set, `user_version` migration, cache round-trip + miss + overwrite, multi-file references ordered by position, checksum-only, answer-key reference recorded with the evaluation, questions (with matched response/answer-key sections) + per-question results persisted and linked, newest-first history | `tests/test_repository.py` | `pytest -q -m integration` |
| Document storage (`save_document_file`, `DocumentTooLargeError`) | integration | PERS-04 + uploads-dir edge + dimension-cap edge — bytes round-trip to disk, SHA-256 matches, oversized rejected before write | `tests/test_storage.py` | `pytest -q -m integration` |

## Gate Check Commands

> From `AGENTS.md`. Tests are written in every phase but executed only in the final Test Execution phase. This feature has an integration layer, so the integration command (`test-full`) is included.

| Gate Level | Where it applies | What it proves | Command |
| --- | --- | --- | --- |
| `compile` | Every dev task (default) | src + test sources build; no test is executed | `python -m compileall -q src tests && mypy src tests` |
| `build` | Last task of each dev phase | Whole project builds, tests collect, plus typecheck; no test is executed | `python -m compileall -q src tests && mypy src tests && pytest --collect-only -q` |
| `test-unit` | Test Execution phase only | Unit tests pass | `pytest -q -m "not integration"` |
| `test-full` | Test Execution phase only | Integration tests pass | `pytest -q -m integration` |
| `test-all` | Test Execution phase only (final task) | Full suite + lint pass; executed count reconciles with authored count | `pytest -q && ruff check . && ruff format --check .` |

**Count command:** `pytest --collect-only -q`
**Compile command covers test sources:** yes - both `compileall` and `mypy` include `tests/`.

---

## Execution Plan

Phases are ordered and run sequentially - each phase completes before the next begins, and tasks within a phase execute in order.

### Phase 1: Database foundation

**Worker profile**: judgement

The data-directory/path helpers, the `Repository` connection lifecycle (aiosqlite, WAL, foreign keys, single-writer lock), and the six-table versioned schema with non-destructive migration. This is PERS-01 (storage + WAL + single-writer) and PERS-08 (schema versioning).

```
T1 -> T2
```

### Phase 2: OCR cache

**Worker profile**: judgement

The pure cache-key composition helper, then the repository's cache get/put methods that store and return full `Transcription` objects. This is PERS-02 (check cache before OCR) and PERS-03 (return cached transcription without re-invoking OCR).

```
T3 -> T4
```

### Phase 3: Document storage

**Worker profile**: judgement

Filesystem storage of a single uploaded file (uploads dir, SHA-256, dimension cap), then the DB reference recording that groups an ordered list of files into a logical document. This is PERS-04 (multi-file documents, references/checksums only).

```
T5 -> T6
```

### Phase 4: Questions, results & sessions

**Worker profile**: judgement

Persisting detected questions and their per-question results, the `create_session()` composition path (document refs + transcriptions + questions + results, answer-key reference recorded with the evaluation), and the history list/retrieve API. This is PERS-05, PERS-06, PERS-07, and PERS-09.

```
T7 -> T8 -> T9
```

### Phase 5: Test Execution

**Worker profile**: test-execution

Reserved final phase. The only place tests are executed.

```
T10 -> T11 -> T12
```

---

## Task Breakdown

### T1: Create `src/db` package + data-dir helpers + `Repository` connection lifecycle

**What**: Create the `src/db` package and the storage-path helpers, plus the `Repository` class that opens a single `aiosqlite` connection at the resolved DB path with `PRAGMA journal_mode=WAL`, `PRAGMA foreign_keys=ON`, and a single-writer `asyncio.Lock`.
**Where**: `src/db/repository.py`
**Depends on**: None
**Reuses**: 01-platform scaffolding (`pyproject.toml` with `aiosqlite` and `platformdirs` dependencies, `src/__init__.py`); `platformdirs.user_data_dir`

**Requirement**: PERS-01

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `src/db/__init__.py` empty package marker exists
- [x] `get_data_dir() -> Path` returns `Path(platformdirs.user_data_dir("unesp-grader"))`
- [x] `get_db_path() -> Path` returns `get_data_dir() / "unesp_grader.db"`; `get_uploads_dir() -> Path` returns `get_data_dir() / "uploads"`
- [x] `Repository` exposes `__init__(self, path: Path | None = None)` (defaulting to `get_db_path()`), `async connect()`, and `async close()`, plus an `asyncio.Lock` held by every write method
- [x] `connect()` creates the DB parent directory (`mkdir(parents=True, exist_ok=True)`), opens `aiosqlite.connect(path)`, and executes `PRAGMA journal_mode=WAL` and `PRAGMA foreign_keys=ON`; on POSIX it sets restrictive permissions (`0700` on the data dir, `0600` on the DB file) so exam data is not world-readable
- [x] `open_repository(path: Path | None = None)` async context manager yields a connected `Repository` and closes it on exit
- [x] `async check_database_ready() -> bool` defined: executes `SELECT 1` against the connection and returns `True` on success, `False` on any failure (the SQLite readiness probe consumed by 09-api's API-03)
- [x] Integration tests written (in `tests/test_repository.py`, real `aiosqlite` against a `tmp_path` file): 5 test cases — `get_db_path()` equals `get_data_dir() / "unesp_grader.db"`; `connect()` against `tmp_path/"sub"/"db.sqlite"` creates the `sub` directory and the DB file; after `connect()`, `PRAGMA journal_mode` reports `wal`; `check_database_ready()` returns `True` on a connected DB; on POSIX the data dir is `0700` and the DB file is `0600` — compile, not executed
- [x] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [x] Test count: 5 test cases declared (no silent deletions)

**Tests**: integration
**Gate**: compile

---

### T2: Add six-table schema + versioned migration to `repository.py`

**What**: The `SCHEMA_VERSION` constant, the six-table schema, and `_migrate()` using `PRAGMA user_version` for non-destructive migration, invoked from `connect()`.
**Where**: `src/db/repository.py`
**Depends on**: T1
**Reuses**: `src/db/repository.py` (`Repository.connect`, module/package)

**Requirement**: PERS-08

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `SCHEMA_VERSION = 1` module constant defined
- [x] `_create_schema(conn)` executes `CREATE TABLE IF NOT EXISTS` for `transcription_cache`, `documents`, `document_files`, `sessions`, `questions`, and `question_results` (columns exactly as in the inline design decisions; `documents.kind` has a `CHECK` for `response|statement|answer_key`)
- [x] `_migrate(conn)` reads `PRAGMA user_version`; when `0` it runs `_create_schema` and sets `user_version = SCHEMA_VERSION`; when `0 < user_version < SCHEMA_VERSION` it applies incremental migrations; when `user_version > SCHEMA_VERSION` it raises a clear error (refuse to downgrade)
- [x] `connect()` calls `_migrate()` after opening the connection and setting pragmas
- [x] Integration tests written (in `tests/test_repository.py`): 4 test cases — fresh connect leaves `PRAGMA user_version == SCHEMA_VERSION`; fresh connect creates all six tables (query `sqlite_master`); re-opening the same DB is idempotent (no error, `user_version` unchanged); a DB pre-set to `user_version > SCHEMA_VERSION` raises the migration error — compile, not executed
- [x] Build gate passes: `python -m compileall -q src tests && mypy src tests && pytest --collect-only -q`
- [x] Test count: 4 test cases declared (no silent deletions)

**Tests**: integration
**Gate**: build

---

### T3: Add `cache_key_for()` pure helper to `cache_key.py`

**What**: The pure cache-key composition function — SHA-256 + `OCR_MODEL` + preprocessor version — in its own module so it is unit-testable without a database.
**Where**: `src/db/cache_key.py`
**Depends on**: T1
**Reuses**: `src/db/__init__.py` (package marker from T1)

**Requirement**: PERS-02

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `cache_key_for(image_sha256: str, ocr_model: str, preprocessor_version: str) -> str` defined, returning a single deterministic string joining all three components with an unambiguous separator (e.g. `f"{image_sha256}:{ocr_model}:{preprocessor_version}"`)
- [x] The separator cannot appear inside `ocr_model` or `preprocessor_version` (both are versioned/slug-like and validated to exclude the separator, or the format is documented as unambiguous)
- [x] Deterministic: identical inputs always produce an identical key
- [x] Unit tests written (in `tests/test_cache_key.py`): 5 test cases — deterministic across two calls; different `image_sha256` → different key; different `ocr_model` → different key; different `preprocessor_version` → different key; the key contains all three components in a fixed, unambiguous order — compile, not executed
- [x] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [x] Test count: 5 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

---

### T4: Add cache get/put methods to `repository.py`

**What**: `get_cached_transcription()` / `put_cached_transcription()` on `Repository` — the OCR cache that stores and returns full `Transcription` objects keyed by the composed cache key.
**Where**: `src/db/repository.py`
**Depends on**: T2, T3
**Reuses**: `src/db/repository.py` (`transcription_cache` table from T2, single-writer lock from T1); `src/pipeline/transcriber.py` (`Transcription`); `src/db/cache_key.py` (cache-key format)

**Requirement**: PERS-02, PERS-03

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `async get_cached_transcription(cache_key: str) -> Transcription | None` returns the `Transcription` for the key, or `None` on a miss (no OCR invocation anywhere in the path)
- [x] `async put_cached_transcription(cache_key: str, transcription: Transcription) -> None` upserts the transcription (serialized via `transcription.model_dump_json()`) under the key, acquiring the single-writer lock
- [x] A cache hit round-trips all fields (`linhas`, `total_linhas_validas`, `observacoes_visuais`) via `Transcription.model_validate_json`
- [x] Integration tests written (in `tests/test_repository.py`, `Transcription` fixtures built in-test): 4 test cases — put then get returns an equal `Transcription` (all fields); get on an absent key returns `None`; putting the same key twice makes get return the latest; an empty transcription (`linhas=[]`) round-trips — compile, not executed
- [x] Build gate passes: `python -m compileall -q src tests && mypy src tests && pytest --collect-only -q`
- [x] Test count: 4 test cases declared (no silent deletions)

**Tests**: integration
**Gate**: build

---

### T5: Add `save_document_file()` + `DocumentTooLargeError` + `StoredFile` to `storage.py`

**What**: Filesystem document storage — write one uploaded file's bytes under `uploads` (creating it on first use), compute its SHA-256, and reject oversized images before any write.
**Where**: `src/db/storage.py`
**Depends on**: T1
**Reuses**: `src/db/repository.py` (`get_uploads_dir` from T1); `hashlib.sha256`, `Pillow` (image dimensions)

**Requirement**: PERS-04 (persist each uploaded file under the same `uploads` dir), plus both listed edge cases (uploads-dir creation, dimension-cap rejection)

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `MAX_UPLOAD_DIMENSION` module constant defined (default `8000`, see Open decision 8)
- [x] `DocumentTooLargeError(Exception)` defined with a clear pt-BR message naming the document
- [x] `@dataclass(frozen=True) StoredFile` defined with `storage_path: str`, `sha256: str`, `original_filename: str`
- [x] `save_document_file(data: bytes, *, original_filename: str) -> StoredFile` validates dimensions (rejecting with `DocumentTooLargeError` before any write), creates `get_uploads_dir()` on first use, writes the bytes to a **server-generated** file name (`<sha256>.bin` — never the user-supplied `original_filename`, which is stored only as sanitized display metadata), and returns the reference with `sha256 == hashlib.sha256(data).hexdigest()`
- [x] The DB is never touched here — only the filesystem and a checksum (file bytes stay out of the DB)
- [x] Integration tests written (in `tests/test_storage.py`, real filesystem under `tmp_path`, no DB): 6 test cases — the file is written under `uploads` and the directory is created on first use; the returned `sha256` equals `hashlib.sha256(data).hexdigest()`; the on-disk bytes round-trip to the original; an image exceeding `MAX_UPLOAD_DIMENSION` raises `DocumentTooLargeError` and writes nothing; an image within the cap is stored successfully; a hostile `original_filename` (`../../etc/passwd`) does not escape `uploads` (on-disk name is the generated digest, `original_filename` stored sanitized) — compile, not executed
- [x] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [x] Test count: 6 test cases declared (no silent deletions)

**Tests**: integration
**Gate**: compile

---

### T6: Add document/file-reference methods to `repository.py`

**What**: `save_document()` / `get_document()` on `Repository` — group an ordered list of `StoredFile`s into one logical document (`documents` row + one `document_files` row per file) and retrieve it; the DB holds only references/checksums.
**Where**: `src/db/repository.py`
**Depends on**: T2, T5
**Reuses**: `src/db/repository.py` (`documents` + `document_files` tables from T2, single-writer lock); `src/db/storage.py` (`StoredFile` from T5)

**Requirement**: PERS-04

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `@dataclass(frozen=True) FileRecord` defined with `id: int`, `position: int`, `storage_path: str`, `sha256: str`, `original_filename: str`
- [x] `@dataclass(frozen=True) DocumentRecord` defined with `id: int`, `kind: str`, `files: tuple[FileRecord, ...]`
- [x] `async save_document(*, kind: str, files: list[StoredFile]) -> int` validates `kind` (`response|statement|answer_key`), inserts a `documents` row, inserts one `document_files` row per file (`position` = list order), and returns the new document id
- [x] `async get_document(document_id: int) -> DocumentRecord | None` returns the recorded document with its files ordered by `position` (or `None`)
- [x] The `documents`/`document_files` tables hold only reference/checksum columns — no document bytes are stored
- [x] Integration tests written (in `tests/test_repository.py`): 4 test cases — `save_document` with two files returns an id and inserts two `document_files` rows in position order; `get_document(id)` returns the stored document with ordered files (path/sha256/filename/position); the stored `sha256` values are 64 hex chars; the tables have no bytes/blob column — compile, not executed
- [x] Build gate passes: `python -m compileall -q src tests && mypy src tests && pytest --collect-only -q`
- [x] Test count: 4 test cases declared (no silent deletions)

**Tests**: integration
**Gate**: build

---

### T7: Add question + per-question-result persistence to `repository.py`

**What**: `save_questions()` / `save_question_results()` on `Repository` — store the detected questions (labels + text, plus each question's matched response and answer-key sections) and each question's result (score, partial credit, rationale, reference-answer flag), linked by label.
**Where**: `src/db/repository.py`
**Depends on**: T2
**Reuses**: `src/db/repository.py` (`questions` + `question_results` tables from T2, single-writer lock); `src/pipeline/questions.py` (`Question`, `match_sections`); `src/pipeline/evaluator.py` (`QuestionResult`, `StepFeedback`, `KeySource`)

**Requirement**: PERS-06, PERS-07

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `async save_questions(session_id: int, questions: list[Question], response_sections: dict[str, str], answer_key_sections: dict[str, str]) -> dict[str, int]` inserts one `questions` row per detected question (`label` from `q.label`, `text` from `q.texto`, `response_section` from `response_sections.get(q.label, "")`, `answer_key_section` from `answer_key_sections.get(q.label)` — `NULL` when absent, `position` = list order) and returns `{label: question_id}`
- [x] `async save_question_results(session_id: int, results: list[QuestionResult], question_ids: dict[str, int]) -> None` inserts one `question_results` row per result, keying `question_id` off `question_ids[result.label]` and storing `key_source = result.key_source.value`, `derived_answer`, `score`, `max_score`, `steps_json` (serialized `list[StepFeedback]` — partial credit + rationale), and `feedback`
- [x] `key_source` is persisted as its string value (`"uploaded"` | `"ai_derived"`); `derived_answer` may be `NULL`
- [x] Integration tests written (in `tests/test_repository.py`, `Question`/`QuestionResult`/`StepFeedback` fixtures built in-test): 7 test cases — `save_questions` inserts two questions in order and returns `{"1": id1, "2": id2}`; `save_questions` stores each question's matched `response_section` and `answer_key_section` (an absent answer-key section is `NULL`); `save_question_results` links two results to the right questions by label; a result's `steps` round-trip via JSON (partial credit + rationale preserved); a result with `derived_answer=None` and `key_source=AI_DERIVED` round-trips; a result with `key_source=UPLOADED` and a non-null `derived_answer` round-trips; a question/result whose text contains `'`, `"`, and `;` round-trips verbatim (parameterized SQL, no injection) — compile, not executed
- [x] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [x] Test count: 7 test cases declared (no silent deletions)

**Tests**: integration
**Gate**: compile

---

### T8: Add `create_session()` to `repository.py`

**What**: `create_session()` on `Repository` — record a full grading session: document references (response/statement/answer-key, each multi-file), up to three transcriptions, the detected questions, and the per-question results; the answer-key reference is recorded alongside the evaluation.
**Where**: `src/db/repository.py`
**Depends on**: T2, T6, T7
**Reuses**: `src/db/repository.py` (`sessions` table from T2, single-writer lock, `save_document` from T6, `save_questions`/`save_question_results` from T7); `src/pipeline/transcriber.py` (`Transcription`); `src/pipeline/questions.py` (`Question`); `src/pipeline/evaluator.py` (`QuestionResult`)

**Requirement**: PERS-04, PERS-05, PERS-06, PERS-07

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `async create_session(*, response_document_id: int | None = None, statement_document_id: int | None = None, answer_key_document_id: int | None = None, response_transcription: Transcription, statement_transcription: Transcription | None = None, answer_key_transcription: Transcription | None = None, questions: list[Question], response_sections: dict[str, str], answer_key_sections: dict[str, str], results: list[QuestionResult] | None = None, created_at: str | None = None) -> int` defined, serializing transcriptions via `model_dump_json()`, running the whole multi-statement insert under the single-writer lock, and returning the new session id
- [x] The answer-key document reference (`answer_key_document_id`) is stored alongside the evaluation in the same session row; it may be `None` (optional answer key)
- [x] `save_questions` (with `response_sections`/`answer_key_sections`) and `save_question_results` are invoked with the label→id map; a session with no confirmed questions persists the documents + transcription and stores **no** result rows
- [x] Integration tests written (in `tests/test_repository.py`, fixtures built in-test): 4 test cases — a session created with response+statement+answer-key docs, 2 questions, and 2 results persists all three doc refs and 2 question + 2 result rows; a session without an answer key records a null `answer_key_document_id`; a session with questions but no results persists the transcription and stores 0 result rows; a session with empty questions and empty results persists documents + transcription with no question/result rows — compile, not executed
- [x] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [x] Test count: 4 test cases declared (no silent deletions)

**Tests**: integration
**Gate**: compile

---

### T9: Add history methods (`list_sessions`, `get_session`) to `repository.py`

**What**: `list_sessions()` / `get_session()` on `Repository` — list past grading sessions newest-first and retrieve one by id with its documents, transcriptions, questions, and per-question results.
**Where**: `src/db/repository.py`
**Depends on**: T8
**Reuses**: `src/db/repository.py` (`sessions`/`documents`/`document_files`/`questions`/`question_results` tables, `create_session` from T8); `src/pipeline/transcriber.py` (`Transcription`); `src/pipeline/evaluator.py` (`QuestionResult`)

**Requirement**: PERS-09

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `@dataclass(frozen=True) QuestionRecord` defined (`label: str`, `text: str`, `response_section: str`, `answer_key_section: str | None`)
- [x] `@dataclass(frozen=True) SessionSummary` defined (`id: int`, `created_at: str`, `total_score: float`)
- [x] `@dataclass(frozen=True) SessionRecord` defined (`id: int`, `created_at: str`, `response_document: DocumentRecord | None`, `statement_document: DocumentRecord | None`, `answer_key_document: DocumentRecord | None`, `response_transcription: Transcription | None`, `statement_transcription: Transcription | None`, `answer_key_transcription: Transcription | None`, `questions: list[QuestionRecord]`, `results: list[QuestionResult]`)
- [x] `async list_sessions() -> list[SessionSummary]` returns sessions newest-first (reverse insertion order) with `total_score` = `sum(score)` over the session's results (`0.0` when none)
- [x] `async get_session(session_id: int) -> SessionRecord | None` returns the full record — document refs (+ ordered files), deserialized transcriptions, `questions` (each `QuestionRecord` carrying its matched `response_section` and `answer_key_section`), and `results` (each `QuestionResult` reconstructed with its label from the linked question, `steps` from `steps_json`, and `key_source` from its string value) — or `None` for an unknown id
- [x] Integration tests written (in `tests/test_repository.py`): 5 test cases — after two `create_session` calls, `list_sessions()` returns them newest-first with correct `total_score`; `list_sessions()` on an empty DB returns `[]`; `get_session(id)` returns the full record with documents/questions/results; `get_session(id)` returns each question's matched `response_section` and `answer_key_section`; `get_session(unknown)` returns `None` — compile, not executed
- [x] Build gate passes: `python -m compileall -q src tests && mypy src tests && pytest --collect-only -q`
- [x] Test count: 5 test cases declared (no silent deletions)

**Tests**: integration
**Gate**: build

---

### T10: Run unit tests and fix failures

**What**: Execute the unit suite; triage and fix every failure.
**Where**: project test suite (fixes touch only files implicated by a failure)
**Depends on**: T9
**Reuses**: Gate Check Commands (`test-unit`)

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `pytest -q -m "not integration"` exits 0
- [ ] Executed count matches the 5 unit tests authored (T3), no deletions or skips
- [ ] Each fix is its own atomic commit; no test weakened, skipped, or deleted

**Tests**: run-only
**Gate**: test-unit

---

### T11: Run integration tests and fix failures

**What**: Execute the integration suite (real `aiosqlite` against tmp dirs); triage and fix every failure.
**Where**: project test suite (fixes touch only files implicated by a failure)
**Depends on**: T10
**Reuses**: Gate Check Commands (`test-full`)

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `pytest -q -m integration` exits 0
- [ ] Executed count matches the 39 integration tests authored (5 + 4 + 4 + 6 + 4 + 7 + 4 + 5), no deletions or skips
- [ ] Each fix is its own atomic commit; no test weakened, skipped, or deleted

**Tests**: run-only
**Gate**: test-full

---

### T12: Full-suite run and count reconciliation

**What**: Run the full suite plus lint once; reconcile executed vs authored counts.
**Where**: project test suite
**Depends on**: T11
**Reuses**: Gate Check Commands (`test-all`)

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `pytest -q && ruff check . && ruff format --check .` exits 0
- [ ] Executed count = 44 (total authored across dev tasks: 5 unit + 39 integration); every skip justified

**Tests**: run-only
**Gate**: test-all

---

## Phase Execution Map

```
Phase 1 → Phase 2 → Phase 3 → Phase 4 → Phase 5 (Test Execution)

Phase 1:  T1 -> T2
Phase 2:  T3 -> T4
Phase 3:  T5 -> T6
Phase 4:  T7 -> T8 -> T9
Phase 5:  T10 -> T11 -> T12
```

Execution is strictly sequential - there is no intra-phase parallelism. A single agent works one task at a time, in order.

---

## Diagram-Definition Cross-Check

| Task | Depends On (task body) | Diagram Shows | Status |
| --- | --- | --- | --- |
| T1 | None | (start) | ✅ Match |
| T2 | T1 | T1 → T2 | ✅ Match |
| T3 | T1 | (cross-phase, not drawn) | ✅ Match |
| T4 | T2, T3 | T3 → T4 (T2 cross-phase) | ✅ Match |
| T5 | T1 | (cross-phase, not drawn) | ✅ Match |
| T6 | T2, T5 | T5 → T6 (T2 cross-phase) | ✅ Match |
| T7 | T2 | (cross-phase, not drawn) | ✅ Match |
| T8 | T2, T6, T7 | T7 → T8 (T2, T6 cross-phase) | ✅ Match |
| T9 | T8 | T8 → T9 | ✅ Match |
| T10 | T9 | (cross-phase, not drawn) | ✅ Match |
| T11 | T10 | T10 → T11 | ✅ Match |
| T12 | T11 | T11 → T12 | ✅ Match |

---

## Test Co-location Validation

| Task | Code Layer Created/Modified | Matrix Requires | Task Says | Status |
| --- | --- | --- | --- | --- |
| T1: `Repository` connection + path helpers | repository | integration | integration | ✅ OK |
| T2: six-table schema + `_migrate` | repository | integration | integration | ✅ OK |
| T3: `cache_key_for` | cache-key helper | unit | unit | ✅ OK |
| T4: cache get/put | repository | integration | integration | ✅ OK |
| T5: `save_document_file` + `DocumentTooLargeError` | document storage | integration | integration | ✅ OK |
| T6: `save_document`/`get_document` | repository | integration | integration | ✅ OK |
| T7: `save_questions`/`save_question_results` | repository | integration | integration | ✅ OK |
| T8: `create_session` | repository | integration | integration | ✅ OK |
| T9: `list_sessions`/`get_session` | repository | integration | integration | ✅ OK |
| T10 | (no code layer) | run-only | run-only | ✅ OK |
| T11 | (no code layer) | run-only | run-only | ✅ OK |
| T12 | (no code layer) | run-only | run-only | ✅ OK |
