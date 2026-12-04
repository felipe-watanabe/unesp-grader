# REST API Tasks

## Execution Protocol (MANDATORY -- do not skip)

Implement these tasks with the `tlc-spec-driven` skill: **activate it by name and follow its Execute flow and Critical Rules.** Do not search for skill files by filesystem path. The skill is the source of truth for the full flow (per-task cycle, sub-agent delegation, adequacy review, Verifier, discrimination sensor).

**If the skill cannot be activated, STOP and tell the user - do not proceed without it.**

---

**Design**: `.specs/features/09-api/design.md`
**Status**: Draft

---

> **Deferred requirements (NO tasks — do not build in this feature).** Essay evaluation (`POST /api/v1/evaluate/essay`, API-10) is P2 and deferred per `AGENTS.md` ("Question grading is the MVP"). `ESSAY_GRADER_MODEL` and the Vunesp rubric remain unbuilt. This feature builds only API-01..09 and API-11. The deferred endpoint is recorded in `spec.md` Requirement Traceability as `API-10: Deferred`.

---

## Test Coverage Matrix

> Generated from `AGENTS.md` (project guidelines: pytest + mypy + ruff; tests authored in every task, executed only in the final Test Execution phase) and the spec. Schemas/validation helpers are `unit`; endpoint contracts and the app factory/safety wiring are `integration` via FastAPI `TestClient` (in-process ASGI) with a mocked `GatewayClient` and a `tmp_path` SQLite/`uploads` store — no live model calls, no network, no real exam scans. The `integration` marker is registered in `pyproject.toml`.

| Code Layer | Required Test Type | Coverage Expectation | Location Pattern | Run Command (used only in the Test Execution phase) |
| --- | --- | --- | --- | --- |
| Pydantic request/response schemas (`schemas.py`) | unit | API-07/08 enunciado modes + missing-enunciado/`max_score` validation; response round-trips; pt-BR `detail` | `tests/test_api_schemas.py` | `pytest -q -m "not integration"` |
| Keyring-status helper (`secrets.py` add) | unit | `keyring_backend_status()` → `"keyring"`/`"env"`; never returns a secret | `tests/test_api_health_helpers.py` | `pytest -q -m "not integration"` |
| DB-readiness helper (`repository.py` add) | integration | `check_database_ready()` → `True`/`False` against a `tmp_path` DB | `tests/test_api_health_helpers.py` | `pytest -q -m integration` |
| Safety helpers (`main.py`: constants, `validate_image_dimensions`, `ImageValidationError`) | unit | API-01 loopback constants + API-05 dimension cap / decompression-bomb rejection | `tests/test_api_safety.py` | `pytest -q -m "not integration"` |
| App factory & middleware (`main.py`: `create_app`, CORS, 413, exception handlers, DI) | integration | API-01/02/04 1:1 — CORS allowlist, 413 oversized body, loopback constants, OpenAPI | `tests/test_api_app.py` | `pytest -q -m integration` |
| Endpoint contracts (`routes.py`: health, transcribe, evaluate, history, export) | integration | API-03/06/07/08/09/11 1:1 + every listed edge case (invalid upload, missing enunciado, unsupported key type, unknown id, bad format) | `tests/test_api_routes_*.py` | `pytest -q -m integration` |

---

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

### Phase 1: Schemas, safety helpers & app factory

**Worker profile**: judgement

The Pydantic v2 contracts, the two cross-feature readiness helpers (keyring status, DB readiness), the pure safety helpers (loopback constants, decompression-bomb/dimension guard), the health endpoint that consumes them, and the app factory (CORS, 413, exception handlers, DI). This is API-01..05.

```
T1 -> T5
T2 -> T5
T3 -> T5
T4 -> T6
T5 -> T6
```

### Phase 2: Core grading endpoints

**Worker profile**: judgement

The transcribe endpoint (rasterize → cache → Stage 1 → persist) and the question-evaluate endpoint (enunciado modes → Stage 2 → persist). This is API-06, API-07, API-08.

```
T7
T8
```

### Phase 3: History & export endpoints

**Worker profile**: judgement

The history list/get endpoints and the PDF/Markdown export stream. This is API-09 and API-11.

```
T9
T10
T11
```

### Phase 4: Test Execution

**Worker profile**: test-execution

Reserved final phase. The only place tests are executed.

```
T12 -> T13 -> T14
```

---

## Task Breakdown

### T1: Create `src/api/schemas.py` (Pydantic v2 request/response contracts)

**What**: Create the `src/api` package and the Pydantic v2 models for every endpoint: `HealthResponse`, `TranscriptionResponse`, `EnunciadoRequest`, `QuestionEvaluationRequest`, `QuestionEvaluationResponse`, `HistoryItem`, `HistoryRecord`, `ErrorResponse`.
**Where**: `src/api/schemas.py`
**Depends on**: None
**Reuses**: `src/pipeline/transcriber.py` (`TranscriptionLine`, `Transcription`), `src/pipeline/evaluator.py` (`GradingResult`)

**Requirement**: API-07 (evaluate request shape), API-08 (enunciado validation), API-03 (health shape), API-11 (history shape)

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `src/api/__init__.py` empty package marker exists
- [ ] `HealthResponse` defined with `status: Literal["ok","degraded"]`, `gateway_provider: str`, `keyring_backend: str`, `database: str`
- [ ] `TranscriptionResponse` defined with `transcription_id: int`, `linhas: list[TranscriptionLine]`, `total_linhas_validas: int`, `observacoes_visuais: list[str]`
- [ ] `EnunciadoRequest` defined with `source: Literal["text","file","embedded"]` and `text: str | None = None`; a `@model_validator(mode="after")` raises a Pydantic `ValidationError` (pt-BR message) when `source == "text"` and `text` is empty
- [ ] `QuestionEvaluationRequest` defined with `transcription_id: int`, `linhas: list[TranscriptionLine]`, `max_score: float`, `enunciado: EnunciadoRequest`; a validator rejects `max_score <= 0` and a missing `enunciado`
- [ ] `QuestionEvaluationResponse` defined with `record_id: int` and `result: GradingResult`
- [ ] `HistoryItem` defined with `id: int`, `created_at: str`, `total_score: float`; `HistoryRecord` with `id: int`, `created_at: str`, `student_answer_doc_id: int | None`, `answer_key_doc_id: int | None`, `transcription: Transcription`, `evaluation: GradingResult`
- [ ] `ErrorResponse` defined with `detail: str`
- [ ] Unit tests written (in `tests/test_api_schemas.py`): 14 test cases — `HealthResponse` exposes its four fields and validates; `TranscriptionResponse` round-trips nested `linhas`; `EnunciadoRequest` `text` with non-empty text valid; `file` valid (no text); `embedded` valid (no text); `text` with empty text → `ValidationError`; unknown `source` → `ValidationError`; `QuestionEvaluationRequest` valid; `max_score <= 0` → `ValidationError`; missing `enunciado` → `ValidationError`; malformed `linhas` → `ValidationError`; `QuestionEvaluationResponse` round-trips a nested `GradingResult`; `HistoryItem`/`HistoryRecord` round-trip; `ErrorResponse` round-trips a pt-BR `detail` — compile, not executed
- [ ] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [ ] Test count: 14 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

---

### T2: Add `keyring_backend_status()` to `src/core/secrets.py`

**What**: A non-secret helper reporting which secret backend is active (keyring vs `.env`), consumed by `/api/v1/health`.
**Where**: `src/core/secrets.py`
**Depends on**: None
**Reuses**: existing `keyring` import and `SECRET_SERVICE` in `src/core/secrets.py`

**Requirement**: API-03 (keyring backend status)

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `keyring_backend_status() -> str` defined: returns `"keyring"` when `keyring.get_keyring()` succeeds
- [ ] Returns `"env"` when `keyring.get_keyring()` raises `keyring.errors.NoKeyringError` or any other keyring error (safe fallback)
- [ ] Never returns or logs a secret value (returns only a backend label)
- [ ] Unit tests written (in `tests/test_api_health_helpers.py`, mocking `keyring.get_keyring` via `monkeypatch`): 4 test cases — `get_keyring` succeeds → `"keyring"`; raises `NoKeyringError` → `"env"`; raises another keyring error → `"env"`; return value is always one of `{"keyring","env"}` (never a secret) — compile, not executed
- [ ] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [ ] Test count: 4 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

---

### T3: Add `check_database_ready()` to `src/db/repository.py`

**What**: A lightweight readiness probe (open a short-lived connection, run `PRAGMA user_version`), consumed by `/api/v1/health`.
**Where**: `src/db/repository.py`
**Depends on**: None
**Reuses**: `get_db_path` in `src/db/repository.py`, `aiosqlite`

**Requirement**: API-03 (SQLite readiness)

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `async check_database_ready(path: Path | None = None) -> bool` defined: connects to `path or get_db_path()`, runs `PRAGMA user_version`, returns `True` on success
- [ ] Returns `False` when the path is unreachable or the connection/query fails (no exception escapes)
- [ ] Integration tests written (in `tests/test_api_health_helpers.py`, real `aiosqlite` against `tmp_path`): 3 test cases — a created `tmp_path` DB returns `True`; a non-existent path returns `False`; the probe leaves a fresh DB usable (`user_version` readable) — compile, not executed
- [ ] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [ ] Test count: 3 test cases declared (no silent deletions)

**Tests**: integration
**Gate**: compile

---

### T4: Add safety helpers + loopback constants to `src/api/main.py`

**What**: The pure safety helpers: loopback constants, the decompression-bomb/dimension guard, and the `ImageValidationError` — no ASGI wiring yet.
**Where**: `src/api/main.py`
**Depends on**: None
**Reuses**: `src/db/storage.py` (`MAX_UPLOAD_DIMENSION`), `PIL.Image`

**Requirement**: API-01 (loopback constants), API-05 (dimension cap + `PIL.Image.MAX_IMAGE_PIXELS` guard)

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `HOST = "127.0.0.1"` and `PORT = 8000` module constants defined (never `0.0.0.0`)
- [ ] `MAX_BODY_BYTES = 50 * 1024 * 1024` and `REQUEST_TIMEOUT_SECONDS = 300.0` module constants defined
- [ ] `ImageValidationError(Exception)` defined with a clear pt-BR message
- [ ] `validate_image_dimensions(data: bytes, *, max_dimension: int = MAX_UPLOAD_DIMENSION) -> None` defined: opens `data` via `PIL.Image.open`, guards against `Image.DecompressionBombError`/`DecompressionBombWarning`, and raises `ImageValidationError` when the largest dimension exceeds `max_dimension` or the image cannot be decoded
- [ ] `Image.MAX_IMAGE_PIXELS` is set (guarded) so decompression bombs are rejected before any resize/rasterize
- [ ] Unit tests written (in `tests/test_api_safety.py`, Pillow-generated fixtures): 6 test cases — `HOST == "127.0.0.1"` and `PORT == 8000`; `validate_image_dimensions` passes an in-cap image; an over-cap image raises `ImageValidationError`; a decompression-bomb (via a monkeypatched low `Image.MAX_IMAGE_PIXELS`) raises `ImageValidationError`; non-image bytes raise `ImageValidationError`; the error message is pt-BR and `MAX_BODY_BYTES > 0` — compile, not executed
- [ ] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [ ] Test count: 6 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

---

### T5: Add `router` + `GET /api/v1/health` to `src/api/routes.py`

**What**: The `APIRouter(prefix="/api/v1")` and the health endpoint returning service health, the masked gateway provider, the keyring backend, and SQLite readiness.
**Where**: `src/api/routes.py`
**Depends on**: T1, T2, T3
**Reuses**: `src/core/config.py` (`get_settings`), `src/core/secrets.py` (`keyring_backend_status`), `src/db/repository.py` (`check_database_ready`), `src/api/schemas.py` (`HealthResponse`)

**Requirement**: API-03

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `router = APIRouter(prefix="/api/v1")` defined
- [ ] `@router.get("/health", response_model=HealthResponse)` returns `status="ok"`, `gateway_provider=get_settings().gateway_provider` (masked — provider name only, never a key), `keyring_backend=keyring_backend_status()`, and `database="ok"`/`"unavailable"` from `check_database_ready()`
- [ ] No secret-bearing field appears in the response
- [ ] Integration tests written (in `tests/test_api_routes_health.py`, a minimal `FastAPI()` app with `include_router(router)` in-test, `get_db_path`/`get_data_dir` monkeypatched to `tmp_path`): 4 test cases — `GET /api/v1/health` → 200 with the four fields; response contains no raw key / no secret-bearing field; `database` is `"ok"` when the DB is reachable and `"unavailable"` when not (monkeypatched `check_database_ready` → `False`); `gateway_provider` equals the configured provider name (masked) — compile, not executed
- [ ] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [ ] Test count: 4 test cases declared (no silent deletions)

**Tests**: integration
**Gate**: compile

---

### T6: Add `create_app()` + CORS + 413 middleware + exception handlers + DI to `src/api/main.py`

**What**: The app factory wiring safety together: CORS allowlist, the 413 body-size middleware, domain-exception→HTTP handlers, dependency injection (repository + gateway client), the module-level `app` singleton, and a loopback `run()`.
**Where**: `src/api/main.py`
**Depends on**: T4, T5
**Reuses**: `src/api/routes.py` (`router`), `src/api/main.py` helpers (T4), `src/gateway/client.py` (`GatewayClient`), `src/db/repository.py` (`Repository`, `get_db_path`), `src/core/config.py` (`get_settings`), `src/api/schemas.py` (`ErrorResponse`)

**Requirement**: API-01, API-02, API-04

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `BodySizeLimitMiddleware` (ASGI) defined: returns a 413 JSON response (pt-BR `detail`) when `Content-Length` exceeds `MAX_BODY_BYTES`, otherwise passes through
- [ ] `create_app(*, db_path: Path | None = None, gateway_client: GatewayClient | None = None, settings: Settings | None = None) -> FastAPI` defined: sets `app.state.settings`/`db_path`/`gateway_client`, adds `CORSMiddleware` with `allow_origins=["http://127.0.0.1:8501","http://localhost:8501"]`, adds `BodySizeLimitMiddleware`, registers exception handlers (config errors → 500, `GatewayTransientError` → 502, `ImageValidationError`/`DocumentTooLargeError`/`PdfRasterizationError` → 400, timeout → 504, all pt-BR `detail`), and `include_router(router)`
- [ ] `get_repository(request)` (async lazy singleton on `app.state`) and `get_gateway_client(request)` (lazy singleton) dependency functions defined
- [ ] `app = create_app()` module singleton and `run()` that calls `uvicorn.run(app, host=HOST, port=PORT)` under `if __name__ == "__main__"`
- [ ] Integration tests written (in `tests/test_api_app.py`, `TestClient(create_app(...))`): 6 test cases — an external-origin request is denied (no `access-control-allow-origin`); `http://127.0.0.1:8501` origin is allowed; `http://localhost:8501` origin is allowed; an oversized body (monkeypatched low `MAX_BODY_BYTES`) → 413 with pt-BR `detail`; `HOST == "127.0.0.1"` / `PORT == 8000` / no `0.0.0.0` in the run path; `openapi.json` is served and lists `/api/v1/health` — compile, not executed
- [ ] Build gate passes: `python -m compileall -q src tests && mypy src tests && pytest --collect-only -q`
- [ ] Test count: 6 test cases declared (no silent deletions)

**Tests**: integration
**Gate**: build

---

### T7: Add `POST /api/v1/transcribe` to `src/api/routes.py`

**What**: The transcribe endpoint: accept a student answer as PDF/image, rasterize/normalize, check the SHA-256 OCR cache, run Stage 1 if needed, store the document reference + transcription, and return `TranscriptionResponse`.
**Where**: `src/api/routes.py`
**Depends on**: T6, T1
**Reuses**: `src/vision/preprocessor.py` (`normalize_image`, `pdf_to_data_urls`, `image_to_data_url`), `src/pipeline/transcriber.py` (`transcribe`, `resolve_ocr_model`), `src/db/storage.py` (`save_document`), `src/db/repository.py` (`save_document_reference`, cache get/put), `src/db/cache_key.py` (`cache_key_for`), `src/api/main.py` (`get_repository`, `get_gateway_client`, `validate_image_dimensions`), `src/api/schemas.py` (`TranscriptionResponse`)

**Requirement**: API-06

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `@router.post("/transcribe", response_model=TranscriptionResponse)` accepts a multipart `UploadFile` and returns 200 with the transcription
- [ ] The handler validates dimensions (`validate_image_dimensions`), detects PDF vs image, rasterizes/normalizes to enhanced (Stage 1) + original (Stage 2) data URLs, saves the document bytes (`save_document`) and records its reference (`save_document_reference`)
- [ ] Composes the OCR cache key via `cache_key_for(sha256(enhanced png), ocr_model, preprocessor_version)`; on a cache hit returns the cached `Transcription` without invoking `transcribe()`; on a miss runs `transcribe()` and stores the result in the cache
- [ ] Returns `TranscriptionResponse(transcription_id=<documents.id>, linhas=..., total_linhas_validas=..., observacoes_visuais=...)`
- [ ] Non-decodable uploads map to 400 (via the exception handlers); oversized dimensions map to 400
- [ ] Integration tests written (in `tests/test_api_routes_transcribe.py`, `TestClient(create_app(db_path=tmp, gateway_client=FakeClient))` with `get_data_dir` monkeypatched to `tmp_path`, `transcribe` invoked through a fake `GatewayClient`): 5 test cases — an image upload → 200 `TranscriptionResponse`; a PDF upload → 200; non-decodable bytes → 400; a second identical upload hits the cache (the fake gateway's `complete` is called once across both requests); an over-cap image → 400 — compile, not executed
- [ ] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [ ] Test count: 5 test cases declared (no silent deletions)

**Tests**: integration
**Gate**: compile

---

### T8: Add `POST /api/v1/evaluate/question` to `src/api/routes.py`

**What**: The question-evaluate endpoint: accept `transcription_id`, user-edited `linhas`, `max_score`, an enunciado (text | file | embedded), and an optional answer key; run Stage 2, persist result + references, return `QuestionEvaluationResponse`. Missing enunciado and unsupported answer-key type → 400.
**Where**: `src/api/routes.py`
**Depends on**: T6, T1
**Reuses**: `src/pipeline/evaluator.py` (`grade_question`, `EnunciadoInput`, `EnunciadoSource`, `compute_total_score`), `src/pipeline/transcriber.py` (`Transcription`, `compute_total_linhas_validas`), `src/vision/preprocessor.py` (rasterize/normalize), `src/db/repository.py` (`get_document`, `create_session`), `src/db/storage.py` (`save_document`), `src/api/main.py` (`get_repository`, `get_gateway_client`, `validate_image_dimensions`), `src/api/schemas.py` (`QuestionEvaluationRequest`, `EnunciadoRequest`, `QuestionEvaluationResponse`)

**Requirement**: API-07, API-08

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `@router.post("/evaluate/question", response_model=QuestionEvaluationResponse)` binds multipart `transcription_id`, `linhas` (JSON string), `max_score`, `enunciado_source`, `enunciado_text`, `enunciado_file`, `answer_key_file`, and constructs/validates `QuestionEvaluationRequest` (400 on invalid `max_score` or `linhas`)
- [ ] Missing enunciado (neither `text`/`file` provided nor `embedded`) → 400; unsupported answer-key type → 400; unknown `transcription_id` (document not found) → 404
- [ ] Reloads the student document via `get_document(transcription_id)`, re-derives the colour originals, rebuilds `Transcription` from the edited `linhas` (recomputing `total_linhas_validas`, `observacoes_visuais=[]`)
- [ ] Builds `EnunciadoInput` from the source; rasterizes/normalizes the optional answer key to colour originals (`resolve_key_source` semantics: key present → uploaded, absent → derived)
- [ ] Calls `grade_question(...)` (with the injected `GatewayClient`), then `create_session(...)` to persist the result, and returns `QuestionEvaluationResponse(record_id=..., result=...)`
- [ ] Integration tests written (in `tests/test_api_routes_evaluate.py`, `TestClient(create_app(db_path=tmp, gateway_client=FakeClient))`, `grade_question` via a fake `GatewayClient`): 7 test cases — `text` enunciado + no key → 200 `AI_DERIVED`; `file` enunciado → 200; `embedded` → 200; answer key uploaded → 200 `UPLOADED`; missing enunciado → 400; unsupported answer-key type → 400; unknown `transcription_id` → 404 — compile, not executed
- [ ] Build gate passes: `python -m compileall -q src tests && mypy src tests && pytest --collect-only -q`
- [ ] Test count: 7 test cases declared (no silent deletions)

**Tests**: integration
**Gate**: build

---

### T9: Add `GET /api/v1/history` to `src/api/routes.py`

**What**: The history list endpoint returning past grading sessions newest-first.
**Where**: `src/api/routes.py`
**Depends on**: T6, T1
**Reuses**: `src/db/repository.py` (`list_sessions`), `src/api/main.py` (`get_repository`), `src/api/schemas.py` (`HistoryItem`)

**Requirement**: API-11

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `@router.get("/history", response_model=list[HistoryItem])` returns sessions newest-first (mapped from `list_sessions()`)
- [ ] An empty store returns `[]`
- [ ] Integration tests written (in `tests/test_api_routes_history.py`, `TestClient(create_app(db_path=tmp, gateway_client=FakeClient))` with `get_data_dir` monkeypatched to `tmp_path`): 2 test cases — two sessions list newest-first; an empty store returns `[]` — compile, not executed
- [ ] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [ ] Test count: 2 test cases declared (no silent deletions)

**Tests**: integration
**Gate**: compile

---

### T10: Add `GET /api/v1/history/{record_id}` to `src/api/routes.py`

**What**: The history retrieve endpoint returning a single grading session by id (transcription + evaluation + document references), 404 for unknown ids.
**Where**: `src/api/routes.py`
**Depends on**: T6, T1
**Reuses**: `src/db/repository.py` (`get_session`), `src/api/main.py` (`get_repository`), `src/api/schemas.py` (`HistoryRecord`)

**Requirement**: API-11

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `@router.get("/history/{record_id}", response_model=HistoryRecord)` returns the full record (mapped from `get_session(record_id)`)
- [ ] An unknown `record_id` → 404 (pt-BR `detail`)
- [ ] Integration tests written (in `tests/test_api_routes_history.py`): 2 test cases — get by id returns the full record; an unknown id → 404 — compile, not executed
- [ ] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [ ] Test count: 2 test cases declared (no silent deletions)

**Tests**: integration
**Gate**: compile

---

### T11: Add `GET /api/v1/history/{record_id}/export` to `src/api/routes.py`

**What**: The export endpoint streaming a PDF or Markdown report of a grading session; 400 for an unsupported `format`, 404 for an unknown record.
**Where**: `src/api/routes.py`
**Depends on**: T6, T1
**Reuses**: `src/db/repository.py` (`get_session`), `src/export/report.py` (`build_report_content`, `render_markdown`, `render_pdf`), `src/api/main.py` (`get_repository`), `src/api/schemas.py` (`ErrorResponse`)

**Requirement**: API-09

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `@router.get("/history/{record_id}/export")` accepts `format: Literal["pdf","md"]` and streams the report
- [ ] `format=pdf` → `Response(media_type="application/pdf", content=render_pdf(...))`; `format=md` → `Response(media_type="text/markdown", content=render_markdown(...))`
- [ ] An unsupported `format` → 400; an unknown `record_id` → 404; a record with no completed evaluation surfaces the export error (pt-BR)
- [ ] Integration tests written (in `tests/test_api_routes_export.py`, a session pre-seeded in `tmp_path`): 4 test cases — `format=pdf` → 200 with `application/pdf` and a `%PDF`-prefixed body; `format=md` → 200 with `text/markdown` and a non-empty body; `format=docx` → 400; unknown `record_id` → 404 — compile, not executed
- [ ] Build gate passes: `python -m compileall -q src tests && mypy src tests && pytest --collect-only -q`
- [ ] Test count: 4 test cases declared (no silent deletions)

**Tests**: integration
**Gate**: build

---

### T12: Run unit tests and fix failures

**What**: Execute the unit suite; triage and fix every failure.
**Where**: project test suite (fixes touch only files implicated by a failure)
**Depends on**: T11
**Reuses**: Gate Check Commands (`test-unit`)

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `pytest -q -m "not integration"` exits 0
- [ ] Executed count matches the 24 unit tests authored (14 + 4 + 6), no deletions or skips
- [ ] Each fix is its own atomic commit; no test weakened, skipped, or deleted

**Tests**: run-only
**Gate**: test-unit

---

### T13: Run integration tests and fix failures

**What**: Execute the integration suite (FastAPI `TestClient` against a `tmp_path` store, mocked gateway); triage and fix every failure.
**Where**: project test suite (fixes touch only files implicated by a failure)
**Depends on**: T12
**Reuses**: Gate Check Commands (`test-full`)

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `pytest -q -m integration` exits 0
- [ ] Executed count matches the 33 integration tests authored (3 + 4 + 6 + 5 + 7 + 2 + 2 + 4), no deletions or skips
- [ ] Each fix is its own atomic commit; no test weakened, skipped, or deleted

**Tests**: run-only
**Gate**: test-full

---

### T14: Full-suite run and count reconciliation

**What**: Run the full suite plus lint once; reconcile executed vs authored counts.
**Where**: project test suite
**Depends on**: T13
**Reuses**: Gate Check Commands (`test-all`)

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `pytest -q && ruff check . && ruff format --check .` exits 0
- [ ] Executed count = 57 (total authored across dev tasks: 24 unit + 33 integration); every skip justified

**Tests**: run-only
**Gate**: test-all

---

## Phase Execution Map

```
Phase 1 → Phase 2 → Phase 3 → Phase 4 (Test Execution)

Phase 1:  T1, T2, T3, T4, T5, T6
Phase 2:  T7, T8
Phase 3:  T9, T10, T11
Phase 4:  T12, T13, T14
```

Execution is strictly sequential - there is no intra-phase parallelism. A single agent works one task at a time, in order.

---

## Diagram-Definition Cross-Check

| Task | Depends On (task body) | Diagram Shows | Status |
| --- | --- | --- | --- |
| T1 | None | (start) | ✅ Match |
| T2 | None | (start) | ✅ Match |
| T3 | None | (start) | ✅ Match |
| T4 | None | (start) | ✅ Match |
| T5 | T1, T2, T3 | T1 → T5, T2 → T5, T3 → T5 | ✅ Match |
| T6 | T4, T5 | T4 → T6, T5 → T6 | ✅ Match |
| T7 | T6, T1 | (cross-phase, not drawn) | ✅ Match |
| T8 | T6, T1 | (cross-phase, not drawn) | ✅ Match |
| T9 | T6, T1 | (cross-phase, not drawn) | ✅ Match |
| T10 | T6, T1 | (cross-phase, not drawn) | ✅ Match |
| T11 | T6, T1 | (cross-phase, not drawn) | ✅ Match |
| T12 | T11 | (cross-phase, not drawn) | ✅ Match |
| T13 | T12 | T12 → T13 | ✅ Match |
| T14 | T13 | T13 → T14 | ✅ Match |

---

## Test Co-location Validation

| Task | Code Layer Created/Modified | Matrix Requires | Task Says | Status |
| --- | --- | --- | --- | --- |
| T1: `schemas.py` models | Pydantic schemas | unit | unit | ✅ OK |
| T2: `keyring_backend_status` | keyring-status helper | unit | unit | ✅ OK |
| T3: `check_database_ready` | DB-readiness helper | integration | integration | ✅ OK |
| T4: safety helpers + constants | safety helpers | unit | unit | ✅ OK |
| T5: `router` + health | endpoint contract (health) | integration | integration | ✅ OK |
| T6: `create_app` + CORS + 413 + handlers + DI | app factory & middleware | integration | integration | ✅ OK |
| T7: transcribe endpoint | endpoint contract (transcribe) | integration | integration | ✅ OK |
| T8: evaluate endpoint | endpoint contract (evaluate) | integration | integration | ✅ OK |
| T9: history list endpoint | endpoint contract (history) | integration | integration | ✅ OK |
| T10: history get endpoint | endpoint contract (history) | integration | integration | ✅ OK |
| T11: export endpoint | endpoint contract (export) | integration | integration | ✅ OK |
| T12 | (no code layer) | run-only | run-only | ✅ OK |
| T13 | (no code layer) | run-only | run-only | ✅ OK |
| T14 | (no code layer) | run-only | run-only | ✅ OK |
