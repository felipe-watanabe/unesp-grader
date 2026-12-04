# Persistence & Repository Tasks

## Execution Protocol (MANDATORY -- do not skip)

Implement these tasks with the `tlc-spec-driven` skill: **activate it by name and follow its Execute flow and Critical Rules.** Do not search for skill files by filesystem path. The skill is the source of truth for the full flow (per-task cycle, sub-agent delegation, adequacy review, Verifier, discrimination sensor).

**If the skill cannot be activated, STOP and tell the user - do not proceed without it.**

---

**Design**: none — 07-persistence is a Medium feature; no separate `design.md` is warranted. Design decisions are recorded inline below and in each task.

**Status**: Draft

---

## Inline design decisions

- **Modules & API**: three modules under a new `src/db` package — `repository.py` (SQLite: connection, schema/migration, OCR cache, document references, grading sessions), `storage.py` (filesystem: save uploaded documents under `uploads`, SHA-256, dimension cap), and `cache_key.py` (pure cache-key composition). `src/db/__init__.py` is an empty package marker. Downstream (`09-api`, future pipeline wiring) imports via `from src.db.repository import open_repository, Repository`, `from src.db.storage import save_document, DocumentTooLargeError`, and `from src.db.cache_key import cache_key_for`.
- **Storage paths (PERS-01)**: `get_data_dir()` returns `Path(platformdirs.user_data_dir("unesp-grader"))`; `get_db_path()` returns `get_data_dir() / "unesp_grader.db"`; `get_uploads_dir()` returns `get_data_dir() / "uploads"`. No database or document file is ever written to the CWD.
- **Async + single-writer (PERS-01)**: one `aiosqlite.Connection` per `Repository`, opened against the resolved DB path with `PRAGMA journal_mode=WAL` and `PRAGMA foreign_keys=ON`. The connection is the single writer; every write method acquires a module-scoped `asyncio.Lock` so concurrent tasks never interleave a multi-statement write. Reads do not take the lock (SQLite permits concurrent readers).
- **Schema versioning (PERS-06)**: SQLite's native `PRAGMA user_version` is the `schema_version` field. `SCHEMA_VERSION = 1` is a module constant; `_migrate()` reads `user_version`, applies the full schema when it is `0` (fresh), then sets it to `SCHEMA_VERSION`. A DB with `user_version > SCHEMA_VERSION` raises a clear error (refuse to downgrade). Non-destructive, incremental.
- **Schema (three tables)**: `transcription_cache(cache_key TEXT PRIMARY KEY, transcription_json TEXT NOT NULL, created_at TEXT NOT NULL)`; `documents(id INTEGER PRIMARY KEY AUTOINCREMENT, storage_path TEXT NOT NULL, sha256 TEXT NOT NULL, original_filename TEXT NOT NULL, kind TEXT NOT NULL, created_at TEXT NOT NULL)`; `grading_sessions(id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL, student_answer_doc_id INTEGER NULL, answer_key_doc_id INTEGER NULL, transcription_json TEXT NOT NULL, evaluation_json TEXT NOT NULL)`. The DB stores only references/checksums (never document bytes); document bytes live under `uploads`.
- **OCR cache (PERS-02/03)**: the cache key is `sha256(<enhanced-image PNG bytes>) : <OCR_MODEL> : <preprocessor_version>` composed by the pure `cache_key_for()`. The SHA-256 is over the **enhanced** grayscale derivative (the image Stage 1 OCR actually consumes, per 04-vision's contract). The repository stores/returns full `Transcription` objects (serialized via `model_dump_json()` / `model_validate_json()`), so a cache hit returns the transcription with no OCR invocation.
- **DTOs**: `@dataclass(frozen=True)` records `StoredDocument`, `DocumentRecord`, `SessionSummary`, `SessionRecord` live in `repository.py`/`storage.py` (lightweight DTOs, unlike the Pydantic models they wrap). Pydantic `Transcription` and `GradingResult` are imported from `src.pipeline` for typed (de)serialization.
- **Document storage (PERS-04/05)**: `save_document(data, *, original_filename, kind)` writes bytes to `get_uploads_dir()` (created on first use), computes the SHA-256, and returns a `StoredDocument` reference. `kind` is `"student_answer"` or `"answer_key"` — both live under the same `uploads` dir. A dimension cap (`MAX_UPLOAD_DIMENSION`) rejects oversized documents before any write.

## Open decisions (surface before Execute — do not silently resolve)

1. **Which image the OCR cache keys on — enhanced vs original.** Chosen: the **enhanced** grayscale CLAHE derivative, because Stage 1 OCR consumes `ProcessedImageDataUrls.enhanced` (04-vision's decided contract). The spec says "preprocessed-image SHA-256" (singular); if the cache should instead key on the colour `original`, only the SHA-256 source changes. Confirm **enhanced**.
2. **How the preprocessor version is captured.** The cache key needs a `preprocessor_version` but 04-vision does not yet expose one. Chosen default: `04-vision` adds a `PREPROCESSOR_VERSION = "1"` module constant to `src/vision/preprocessor.py`, and 07 imports it. If 04-vision is not changed, 07 defines its own constant (coupled to the CLAHE params) — that risks drift. Confirm the `04-vision` constant.
3. **SHA-256 input byte source.** Chosen: the **PNG bytes** of the enhanced image (the deterministic `image_to_data_url` encoding), so the cache key is stable across runs. Alternative: hash the Base64 payload string. Confirm PNG bytes.
4. **Dimension cap value + PDF applicability (edge case).** Chosen: `MAX_UPLOAD_DIMENSION = 8000` px, enforced on image uploads via Pillow dimensions; PDF page-dimension checking is deferred (rasterization lives in 04-vision, not 07). The spec edge case ("reject before storage") is generic; the exact px value and whether PDFs are checked are open. Confirm `8000` + image-only.
5. **Async test mechanism.** Chosen: `pytest-asyncio` in `asyncio_mode = "auto"` (implied by 03-gateway/05-transcription tests using `AsyncMock`), with the `integration` marker from `AGENTS.md`. If pytest-asyncio is not added to 01-platform, tests wrap calls in `asyncio.run()`. Confirm the plugin is present.

## Test Coverage Matrix

> Generated from `AGENTS.md` (project guidelines: pytest + mypy + ruff; tests authored in every task, executed only in the final Test Execution phase) and the spec. The repository layer is `integration`: real `aiosqlite` against a `tmp_path` DB file and a `tmp_path` uploads dir — no shared state, no network, no live model calls. Only the pure cache-key composition helper is `unit`. All test files are new under `tests/`.

| Code Layer | Required Test Type | Coverage Expectation | Location Pattern | Run Command (used only in the Test Execution phase) |
| --- | --- | --- | --- | --- |
| Cache-key helper (`cache_key_for`) | unit | PERS-02 1:1 — deterministic composition; each of the three components (SHA-256, model, version) changes the key; unambiguous separator/order | `tests/test_cache_key.py` | `pytest -q -m "not integration"` |
| Repository (`open_repository`, `Repository`: connection, schema/migration, cache get/put, document references, session create/list/get) | integration | PERS-01/02/03/04/05/06/07 1:1 to ACs + both listed edge cases (uploads-dir creation, dimension-cap rejection) — WAL set, `user_version` migration, cache round-trip + miss + overwrite, reference/checksum only, answer-key reference recorded with the evaluation, newest-first history | `tests/test_repository.py` | `pytest -q -m integration` |
| Document storage (`save_document`, `DocumentTooLargeError`) | integration | PERS-04/05 + uploads-dir edge + dimension-cap edge — bytes round-trip to disk, SHA-256 matches, oversized rejected before write | `tests/test_storage.py` | `pytest -q -m integration` |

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

The data-directory/path helpers, the `Repository` connection lifecycle (aiosqlite, WAL, foreign keys, single-writer lock), and the versioned schema with non-destructive migration. This is PERS-01 (storage + WAL + single-writer) and PERS-06 (schema versioning).

```
T1 -> T2
```

### Phase 2: OCR cache

**Worker profile**: judgement

The pure cache-key composition helper, then the repository's cache get/put methods that store and return full `Transcription` objects. This is PERS-02 (check cache before OCR) and PERS-03 (return cached transcription without re-invoking OCR).

```
T3 -> T4
```

### Phase 3: Document storage & sessions

**Worker profile**: judgement

Filesystem storage of uploaded documents (uploads dir, SHA-256, dimension cap), the DB reference recording, the session create path (answer-key reference recorded with the evaluation), and the history list/retrieve API. This is PERS-04, PERS-05, and PERS-07.

```
T5 -> T6 -> T7 -> T8
```

### Phase 4: Test Execution

**Worker profile**: test-execution

Reserved final phase. The only place tests are executed.

```
T9 -> T10 -> T11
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

- [ ] `src/db/__init__.py` empty package marker exists
- [ ] `get_data_dir() -> Path` returns `Path(platformdirs.user_data_dir("unesp-grader"))`
- [ ] `get_db_path() -> Path` returns `get_data_dir() / "unesp_grader.db"`; `get_uploads_dir() -> Path` returns `get_data_dir() / "uploads"`
- [ ] `Repository` exposes `__init__(self, path: Path | None = None)` (defaulting to `get_db_path()`), `async connect()`, and `async close()`, plus an `asyncio.Lock` held by every write method
- [ ] `connect()` creates the DB parent directory (`mkdir(parents=True, exist_ok=True)`), opens `aiosqlite.connect(path)`, and executes `PRAGMA journal_mode=WAL` and `PRAGMA foreign_keys=ON`
- [ ] `open_repository(path: Path | None = None)` async context manager yields a connected `Repository` and closes it on exit
- [ ] `async check_database_ready() -> bool` defined: executes `SELECT 1` against the connection and returns `True` on success, `False` on any failure (the SQLite readiness probe consumed by 09-api's API-03)
- [ ] Integration tests written (in `tests/test_repository.py`, real `aiosqlite` against a `tmp_path` file): 4 test cases — `get_db_path()` equals `get_data_dir() / "unesp_grader.db"`; `connect()` against `tmp_path/"sub"/"db.sqlite"` creates the `sub` directory and the DB file; after `connect()`, `PRAGMA journal_mode` reports `wal`; `check_database_ready()` returns `True` on a connected DB — compile, not executed
- [ ] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [ ] Test count: 4 test cases declared (no silent deletions)

**Tests**: integration
**Gate**: compile

---

### T2: Add schema + versioned migration to `repository.py`

**What**: The `SCHEMA_VERSION` constant, the three-table schema, and `_migrate()` using `PRAGMA user_version` for non-destructive migration, invoked from `connect()`.
**Where**: `src/db/repository.py`
**Depends on**: T1
**Reuses**: `src/db/repository.py` (`Repository.connect`, module/package)

**Requirement**: PERS-06

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `SCHEMA_VERSION = 1` module constant defined
- [ ] `_create_schema(conn)` executes `CREATE TABLE IF NOT EXISTS` for `transcription_cache`, `documents`, and `grading_sessions` (columns exactly as in the inline design decisions)
- [ ] `_migrate(conn)` reads `PRAGMA user_version`; when `0` it runs `_create_schema` and sets `user_version = SCHEMA_VERSION`; when `0 < user_version < SCHEMA_VERSION` it applies incremental migrations; when `user_version > SCHEMA_VERSION` it raises a clear error (refuse to downgrade)
- [ ] `connect()` calls `_migrate()` after opening the connection and setting pragmas
- [ ] Integration tests written (in `tests/test_repository.py`): 4 test cases — fresh connect leaves `PRAGMA user_version == SCHEMA_VERSION`; fresh connect creates all three tables (query `sqlite_master`); re-opening the same DB is idempotent (no error, `user_version` unchanged); a DB pre-set to `user_version > SCHEMA_VERSION` raises the migration error — compile, not executed
- [ ] Build gate passes: `python -m compileall -q src tests && mypy src tests && pytest --collect-only -q`
- [ ] Test count: 4 test cases declared (no silent deletions)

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

- [ ] `cache_key_for(image_sha256: str, ocr_model: str, preprocessor_version: str) -> str` defined, returning a single deterministic string joining all three components with an unambiguous separator (e.g. `f"{image_sha256}:{ocr_model}:{preprocessor_version}"`)
- [ ] The separator cannot appear inside `ocr_model` or `preprocessor_version` (both are versioned/slug-like and validated to exclude the separator, or the format is documented as unambiguous)
- [ ] Deterministic: identical inputs always produce an identical key
- [ ] Unit tests written (in `tests/test_cache_key.py`): 5 test cases — deterministic across two calls; different `image_sha256` → different key; different `ocr_model` → different key; different `preprocessor_version` → different key; the key contains all three components in a fixed, unambiguous order — compile, not executed
- [ ] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [ ] Test count: 5 test cases declared (no silent deletions)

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

- [ ] `async get_cached_transcription(cache_key: str) -> Transcription | None` returns the `Transcription` for the key, or `None` on a miss (no OCR invocation anywhere in the path)
- [ ] `async put_cached_transcription(cache_key: str, transcription: Transcription) -> None` upserts the transcription (serialized via `transcription.model_dump_json()`) under the key, acquiring the single-writer lock
- [ ] A cache hit round-trips all fields (`linhas`, `total_linhas_validas`, `observacoes_visuais`) via `Transcription.model_validate_json`
- [ ] Integration tests written (in `tests/test_repository.py`, `Transcription` fixtures built in-test): 4 test cases — put then get returns an equal `Transcription` (all fields); get on an absent key returns `None`; putting the same key twice makes get return the latest; an empty transcription (`linhas=[]`) round-trips — compile, not executed
- [ ] Build gate passes: `python -m compileall -q src tests && mypy src tests && pytest --collect-only -q`
- [ ] Test count: 4 test cases declared (no silent deletions)

**Tests**: integration
**Gate**: build

---

### T5: Add `save_document()` + `DocumentTooLargeError` to `storage.py`

**What**: Filesystem document storage — write uploaded bytes under `uploads` (creating it on first use), compute SHA-256, and reject oversized documents before any write.
**Where**: `src/db/storage.py`
**Depends on**: T1
**Reuses**: `src/db/repository.py` (`get_uploads_dir` from T1); `hashlib.sha256`, `Pillow` (image dimensions)

**Requirement**: PERS-04, PERS-05 (persist student-answer and answer-key documents under the same `uploads` dir), plus both listed edge cases (uploads-dir creation, dimension-cap rejection)

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `MAX_UPLOAD_DIMENSION` module constant defined (default `8000`, see Open decision 4)
- [ ] `DocumentTooLargeError(Exception)` defined with a clear pt-BR message naming the document
- [ ] `@dataclass(frozen=True) StoredDocument` defined with `storage_path: str`, `sha256: str`, `original_filename: str`, `kind: str`
- [ ] `save_document(data: bytes, *, original_filename: str, kind: str) -> StoredDocument` validates dimensions (rejecting with `DocumentTooLargeError` before any write), creates `get_uploads_dir()` on first use, writes the bytes to a file under it, and returns the reference with `sha256 == hashlib.sha256(data).hexdigest()`
- [ ] The DB is never touched here — only the filesystem and a checksum (file bytes stay out of the DB)
- [ ] Integration tests written (in `tests/test_storage.py`, real filesystem under `tmp_path`, no DB): 5 test cases — the file is written under `uploads` and the directory is created on first use; the returned `sha256` equals `hashlib.sha256(data).hexdigest()`; the on-disk bytes round-trip to the original; an image exceeding `MAX_UPLOAD_DIMENSION` raises `DocumentTooLargeError` and writes nothing; an image within the cap is stored successfully — compile, not executed
- [ ] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [ ] Test count: 5 test cases declared (no silent deletions)

**Tests**: integration
**Gate**: compile

---

### T6: Add document-reference methods to `repository.py`

**What**: `save_document_reference()` / `get_document()` on `Repository` — record only the file reference and checksum in the `documents` table (never the bytes).
**Where**: `src/db/repository.py`
**Depends on**: T2, T5
**Reuses**: `src/db/repository.py` (`documents` table from T2, single-writer lock); `src/db/storage.py` (`StoredDocument` from T5)

**Requirement**: PERS-04

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `@dataclass(frozen=True) DocumentRecord` defined with `id: int`, `storage_path: str`, `sha256: str`, `original_filename: str`, `kind: str`
- [ ] `async save_document_reference(stored: StoredDocument) -> int` inserts a row (storage path, checksum, filename, kind) and returns the new id
- [ ] `async get_document(document_id: int) -> DocumentRecord | None` returns the recorded reference (or `None`)
- [ ] The `documents` table holds only reference/checksum columns — no document bytes are stored
- [ ] Integration tests written (in `tests/test_repository.py`): 3 test cases — `save_document_reference` returns an id and inserts a row; `get_document(id)` returns the stored reference (path/sha256/filename/kind); the stored `sha256` is 64 hex chars and the table has no bytes/blob column — compile, not executed
- [ ] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [ ] Test count: 3 test cases declared (no silent deletions)

**Tests**: integration
**Gate**: compile

---

### T7: Add `create_session()` to `repository.py`

**What**: `create_session()` on `Repository` — record a full grading session (student-answer reference, answer-key reference, transcription, evaluation), with the answer-key reference recorded with the evaluation.
**Where**: `src/db/repository.py`
**Depends on**: T2, T6
**Reuses**: `src/db/repository.py` (`grading_sessions` table from T2, single-writer lock, `DocumentRecord`); `src/pipeline/transcriber.py` (`Transcription`); `src/pipeline/evaluator.py` (`GradingResult`)

**Requirement**: PERS-05

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `async create_session(*, transcription: Transcription, evaluation: GradingResult, student_answer_doc_id: int | None = None, answer_key_doc_id: int | None = None, created_at: str | None = None) -> int` defined, serializing `transcription` and `evaluation` via `model_dump_json()` and returning the new session id
- [ ] The answer-key document reference (`answer_key_doc_id`) is stored alongside the evaluation in the same row
- [ ] An answer key may be absent (`answer_key_doc_id=None`), matching the optional answer-key contract
- [ ] Integration tests written (in `tests/test_repository.py`, `Transcription`/`GradingResult` fixtures built in-test): 3 test cases — a session created with an `answer_key_doc_id` preserves it on retrieval; a session created without an answer key records a null reference; the evaluation round-trips (retrieved `GradingResult` equals the stored one) — compile, not executed
- [ ] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [ ] Test count: 3 test cases declared (no silent deletions)

**Tests**: integration
**Gate**: compile

---

### T8: Add history methods (`list_sessions`, `get_session`) to `repository.py`

**What**: `list_sessions()` / `get_session()` on `Repository` — list past grading sessions newest-first and retrieve one by id.
**Where**: `src/db/repository.py`
**Depends on**: T7
**Reuses**: `src/db/repository.py` (`grading_sessions` table, `create_session` from T7); `src/pipeline/transcriber.py` (`Transcription`); `src/pipeline/evaluator.py` (`GradingResult`)

**Requirement**: PERS-07

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `@dataclass(frozen=True) SessionSummary` defined (id, `created_at`, `total_score`)
- [ ] `@dataclass(frozen=True) SessionRecord` defined (id, `created_at`, `student_answer_doc_id`, `answer_key_doc_id`, `transcription`, `evaluation`)
- [ ] `async list_sessions() -> list[SessionSummary]` returns sessions newest-first (reverse insertion order)
- [ ] `async get_session(session_id: int) -> SessionRecord | None` returns the full record (deserialized `Transcription` + `GradingResult` + document refs), or `None` for an unknown id
- [ ] Integration tests written (in `tests/test_repository.py`): 3 test cases — after two `create_session` calls, `list_sessions()` returns them newest-first; `list_sessions()` on an empty DB returns `[]`; `get_session(id)` returns the full record and `get_session(unknown)` returns `None` — compile, not executed
- [ ] Build gate passes: `python -m compileall -q src tests && mypy src tests && pytest --collect-only -q`
- [ ] Test count: 3 test cases declared (no silent deletions)

**Tests**: integration
**Gate**: build

---

### T9: Run unit tests and fix failures

**What**: Execute the unit suite; triage and fix every failure.
**Where**: project test suite (fixes touch only files implicated by a failure)
**Depends on**: T8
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

### T10: Run integration tests and fix failures

**What**: Execute the integration suite (real `aiosqlite` against tmp dirs); triage and fix every failure.
**Where**: project test suite (fixes touch only files implicated by a failure)
**Depends on**: T9
**Reuses**: Gate Check Commands (`test-full`)

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `pytest -q -m integration` exits 0
- [ ] Executed count matches the 26 integration tests authored (4 + 4 + 4 + 5 + 3 + 3 + 3), no deletions or skips
- [ ] Each fix is its own atomic commit; no test weakened, skipped, or deleted

**Tests**: run-only
**Gate**: test-full

---

### T11: Full-suite run and count reconciliation

**What**: Run the full suite plus lint once; reconcile executed vs authored counts.
**Where**: project test suite
**Depends on**: T10
**Reuses**: Gate Check Commands (`test-all`)

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `pytest -q && ruff check . && ruff format --check .` exits 0
- [ ] Executed count = 31 (total authored across dev tasks: 5 unit + 26 integration); every skip justified

**Tests**: run-only
**Gate**: test-all

---

## Phase Execution Map

```
Phase 1 → Phase 2 → Phase 3 → Phase 4 (Test Execution)

Phase 1:  T1 -> T2
Phase 2:  T3 -> T4
Phase 3:  T5 -> T6 -> T7 -> T8
Phase 4:  T9 -> T10 -> T11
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
| T7 | T2, T6 | T6 → T7 (T2 cross-phase) | ✅ Match |
| T8 | T7 | T7 → T8 | ✅ Match |
| T9 | T8 | (cross-phase, not drawn) | ✅ Match |
| T10 | T9 | T9 → T10 | ✅ Match |
| T11 | T10 | T10 → T11 | ✅ Match |

---

## Test Co-location Validation

| Task | Code Layer Created/Modified | Matrix Requires | Task Says | Status |
| --- | --- | --- | --- | --- |
| T1: `Repository` connection + path helpers | repository | integration | integration | ✅ OK |
| T2: schema + `_migrate` | repository | integration | integration | ✅ OK |
| T3: `cache_key_for` | cache-key helper | unit | unit | ✅ OK |
| T4: cache get/put | repository | integration | integration | ✅ OK |
| T5: `save_document` + `DocumentTooLargeError` | document storage | integration | integration | ✅ OK |
| T6: `save_document_reference`/`get_document` | repository | integration | integration | ✅ OK |
| T7: `create_session` | repository | integration | integration | ✅ OK |
| T8: `list_sessions`/`get_session` | repository | integration | integration | ✅ OK |
| T9 | (no code layer) | run-only | run-only | ✅ OK |
| T10 | (no code layer) | run-only | run-only | ✅ OK |
| T11 | (no code layer) | run-only | run-only | ✅ OK |
