# REST API Tasks

## Execution Protocol (MANDATORY -- do not skip)

Implement these tasks with the `tlc-spec-driven` skill: **activate it by name and follow its Execute flow and Critical Rules.** Do not search for skill files by filesystem path. The skill is the source of truth for the full flow (per-task cycle, sub-agent delegation, adequacy review, Verifier, discrimination sensor).

**If the skill cannot be activated, STOP and tell the user - do not proceed without it.**

---

**Design**: `.specs/features/09-api/design.md`
**Status**: Draft

---

> **Deferred requirements (NO tasks — do not build in this feature).** Essay evaluation (`POST /api/v1/evaluate/essay`, API-13) is P2 and deferred per `AGENTS.md` ("Question grading is the MVP"). `ESSAY_GRADER_MODEL` and the Vunesp rubric remain unbuilt. This feature builds only API-01..12 and API-14. The deferred endpoint is recorded in `spec.md` Requirement Traceability as `API-13: Deferred`.

---

## Test Coverage Matrix

> Generated from `AGENTS.md` (project guidelines: pytest + mypy + ruff; tests authored in every task, executed only in the final Test Execution phase) and the spec. Schemas/validation helpers are `unit`; endpoint contracts and the app factory/safety wiring are `integration` via FastAPI `TestClient` (in-process ASGI) with a mocked `GatewayClient` and a `tmp_path` SQLite/`uploads` store — no live model calls, no network, no real exam scans. The `integration` marker is registered in `pyproject.toml`.

| Code Layer | Required Test Type | Coverage Expectation | Location Pattern | Run Command (used only in the Test Execution phase) |
| --- | --- | --- | --- | --- |
| Pydantic request/response schemas (`schemas.py`: `HealthResponse`, `ErrorResponse`, `TranscriptionResponse`, `ConfirmedQuestion`/`EvaluationRequest`/`EvaluationResponse`, history models) | unit | API-03/06/07/09/10/14 shape 1:1; `max_score` present/positive validation; nested pipeline-model round-trips; pt-BR `detail` | `tests/test_api_schemas.py` | `pytest -q -m "not integration"` |
| Safety helpers (`main.py`: `HOST`/`PORT`/`MAX_BODY_BYTES`/`REQUEST_TIMEOUT_SECONDS`, `validate_image_dimensions`, `ImageValidationError`) | unit | API-01 loopback constants + API-05 dimension cap / decompression-bomb rejection | `tests/test_api_safety.py` | `pytest -q -m "not integration"` |
| App factory & middleware (`main.py`: `create_app`, CORS, 413, exception handlers, DI) | integration | API-01/02/04 1:1 — CORS allowlist, 413 oversized body, loopback constants, exception→HTTP mapping, OpenAPI | `tests/test_api_app.py` | `pytest -q -m integration` |
| Endpoint contracts (`routes.py`: health, transcribe, evaluate, history list/get, export) | integration | API-03/06/07/08/09/10/11/12/14 1:1 + every listed edge case (invalid upload, missing `max_score`, unsupported key type, unknown doc/record id, bad format) | `tests/test_api_routes_*.py` | `pytest -q -m integration` |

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

### Phase 1: Schemas

**Worker profile**: judgement

The Pydantic v2 contracts for every endpoint: health, transcribe (multi-file, question detection), per-question evaluation, and history. This is API-03 (health shape), API-06/07 (transcribe response), API-09/10 (evaluate request/response + `max_score` validation), and API-14 (history shape).

```
T1 -> T2
T1 -> T3
T1 -> T4
```

### Phase 2: App shell

**Worker profile**: judgement

The loopback/safety constants and the decompression-bomb/dimension guard, the health endpoint that consumes the reused `keyring_backend_status()` (02) and `Repository.check_database_ready()` (07), and the app factory (CORS, 413, exception handlers, DI). This is API-01..05.

```
T5 -> T7
T6 -> T7
```

### Phase 3: Endpoints

**Worker profile**: judgement

The transcribe endpoint (rasterize → cache → Stage 1 → persist → detect questions), the per-question evaluate endpoint (reload images → match sections → Stage 2 → persist), and the history/export endpoints. This is API-06..12 and API-14. Each endpoint reuses the app shell (T7) and its schema (cross-phase).

```
T8
T9
T10
T11 -> T12
```

### Phase 4: Test Execution

**Worker profile**: test-execution

Reserved final phase. The only place tests are executed.

```
T13 -> T14 -> T15
```

---

## Task Breakdown

### T1: Create `src/api` package + `HealthResponse` + `ErrorResponse`

**What**: Create the `src/api` package and the health/error response models: `HealthResponse` (service health, masked provider, keyring backend, DB status) and `ErrorResponse` (pt-BR `detail`).
**Where**: `src/api/schemas.py`
**Depends on**: None
**Reuses**: 01-platform scaffolding (`pyproject.toml` with `pydantic`/`fastapi` deps, `src/__init__.py`); `pydantic.BaseModel`/`Literal`

**Requirement**: API-03 (health shape)

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `src/api/__init__.py` empty package marker exists
- [x] `HealthResponse(BaseModel)` defined with `status: Literal["ok", "degraded"]`, `gateway_provider: str`, `keyring_backend: str`, `database: str`
- [x] `ErrorResponse(BaseModel)` defined with `detail: str`
- [x] `HealthResponse.model_validate_json(...)` parses the spec shape; an unknown `status` value raises a Pydantic `ValidationError`
- [x] Unit tests written (in `tests/test_api_schemas.py`): 4 test cases — `HealthResponse` exposes its four fields and validates; `HealthResponse` round-trips via `model_validate_json`; `ErrorResponse` round-trips a pt-BR `detail`; `src.api.schemas` imports cleanly — compile, not executed
- [x] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [x] Test count: 4 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

---

### T2: Add `TranscriptionResponse` to `schemas.py`

**What**: The transcribe response model: the logical `document_id`, the echoed `document_type`, the nested `Transcription`, and the optional detected `questions` list.
**Where**: `src/api/schemas.py`
**Depends on**: T1
**Reuses**: `src/pipeline/transcriber.py` (`Transcription`, `TranscriptionLine`), `src/pipeline/questions.py` (`Question`)

**Requirement**: API-06 (transcribe response), API-07 (detected questions)

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `TranscriptionResponse(BaseModel)` defined with `document_id: int`, `document_type: Literal["response", "statement", "answer_key"]`, `transcription: Transcription`, `questions: list[Question] | None = None`
- [x] `questions` defaults to `None`; an unknown `document_type` value raises a Pydantic `ValidationError`
- [x] The nested `transcription` round-trips a full `Transcription` (`linhas` + `total_linhas_validas` + `observacoes_visuais`); a non-empty `questions` list of `Question(label, texto)` round-trips
- [x] Unit tests written (in `tests/test_api_schemas.py`, `Transcription`/`Question` fixtures built in-test): 4 test cases — `TranscriptionResponse` round-trips a nested `Transcription`; an unknown `document_type` → `ValidationError`; `questions` defaults to `None`; `questions` populated with `Question` objects round-trips — compile, not executed
- [x] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [x] Test count: 4 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

---

### T3: Add evaluation schemas (`ConfirmedQuestion`, `EvaluationRequest`, `EvaluationResponse`) to `schemas.py`

**What**: The per-question evaluation request/response models: a confirmed question (`label`, `statement`, `max_score`), the document-reference + edited-transcription request envelope, and the nested `EvaluationResult` response.
**Where**: `src/api/schemas.py`
**Depends on**: T1
**Reuses**: `src/pipeline/transcriber.py` (`Transcription`), `src/pipeline/evaluator.py` (`EvaluationResult`, `QuestionResult`)

**Requirement**: API-09 (per-question evaluate request/response), API-10 (missing/`<= 0` `max_score` → reject)

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `ConfirmedQuestion(BaseModel)` defined with `label: str`, `statement: str`, `max_score: float`; a `@model_validator(mode="after")` raises a Pydantic `ValidationError` (pt-BR message) when `max_score <= 0`; a missing `max_score` field raises a `ValidationError` (required field)
- [x] `EvaluationRequest(BaseModel)` defined with `response_document_id: int`, `statement_document_id: int | None = None`, `answer_key_document_id: int | None = None`, `response_transcription: Transcription`, `answer_key_transcription: Transcription | None = None`, `questions: list[ConfirmedQuestion]`
- [x] A `@model_validator(mode="after")` raises a `ValidationError` (pt-BR message) when `questions` is empty
- [x] `EvaluationResponse(BaseModel)` defined with `record_id: int` and `result: EvaluationResult`
- [x] `EvaluationResponse.model_validate_json(...)` round-trips a nested `EvaluationResult` (per-question `QuestionResult`s + totals)
- [x] Unit tests written (in `tests/test_api_schemas.py`, `Transcription`/`EvaluationResult` fixtures built in-test): 8 test cases — `ConfirmedQuestion` valid; missing `max_score` → `ValidationError`; `max_score == 0` → `ValidationError`; `EvaluationRequest` valid with two questions; empty `questions` → `ValidationError`; `EvaluationResponse` round-trips a nested `EvaluationResult`; `answer_key_transcription` omitted → defaults `None`; `response_transcription` missing → `ValidationError` — compile, not executed
- [x] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [x] Test count: 8 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

---

### T4: Add history schemas (`DocumentReference`, `HistoryItem`, `HistoryRecord`) to `schemas.py`

**What**: The history response models: a minimal document reference (id + kind + ordered filenames, no storage paths), the session summary item, and the full record with matched questions and per-question results.
**Where**: `src/api/schemas.py`
**Depends on**: T1
**Reuses**: `src/pipeline/evaluator.py` (`QuestionResult`, `StepFeedback`)

**Requirement**: API-14 (history list/get with matched sections + per-question results)

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `FileReference(BaseModel)` defined with `position: int` and `original_filename: str`
- [x] `DocumentReference(BaseModel)` defined with `id: int`, `kind: str`, `files: list[FileReference]`
- [x] `HistoryItem(BaseModel)` defined with `id: int`, `created_at: str`, `total_score: float`
- [x] `HistoryQuestion(BaseModel)` defined with `label: str`, `text: str`, `response_section: str`, `answer_key_section: str | None`
- [x] `HistoryRecord(BaseModel)` defined with `id: int`, `created_at: str`, `response_document: DocumentReference | None`, `statement_document: DocumentReference | None`, `answer_key_document: DocumentReference | None`, `questions: list[HistoryQuestion]`, `results: list[QuestionResult]`
- [x] Unit tests written (in `tests/test_api_schemas.py`, `QuestionResult` fixtures built in-test): 5 test cases — `HistoryItem` round-trips; `HistoryRecord` round-trips documents + questions + results; `HistoryQuestion` round-trips a null `answer_key_section`; `DocumentReference` round-trips an ordered `files` list; `FileReference` round-trips — compile, not executed
- [x] Build gate passes: `python -m compileall -q src tests && mypy src tests && pytest --collect-only -q`
- [x] Test count: 5 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: build

---

### T5: Add safety helpers + loopback constants to `src/api/main.py`

**What**: The pure safety surface: loopback constants, the timeout/body limits, the decompression-bomb/dimension guard, and `ImageValidationError` — no ASGI wiring yet.
**Where**: `src/api/main.py`
**Depends on**: None
**Reuses**: `src/db/storage.py` (`MAX_UPLOAD_DIMENSION`), `PIL.Image`

**Requirement**: API-01 (loopback constants), API-05 (dimension cap + `PIL.Image.MAX_IMAGE_PIXELS` guard)

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `HOST = "127.0.0.1"` and `PORT = 8000` module constants defined (never `0.0.0.0`)
- [x] `MAX_BODY_BYTES = 50 * 1024 * 1024` and `REQUEST_TIMEOUT_SECONDS = 300.0` module constants defined
- [x] `ImageValidationError(Exception)` defined with a clear pt-BR message
- [x] `validate_image_dimensions(data: bytes, *, max_dimension: int = MAX_UPLOAD_DIMENSION) -> None` defined for **image** files: opens `data` via `PIL.Image.open`, guards against `Image.DecompressionBombError`/`DecompressionBombWarning`, and raises `ImageValidationError` when the largest dimension exceeds `max_dimension` or the bytes cannot be decoded as an image (PDFs are validated separately by `04-vision`'s `rasterize_pdf` page-dimension cap)
- [x] `Image.MAX_IMAGE_PIXELS` is set (guarded) so decompression bombs are rejected before any resize/rasterize
- [x] Unit tests written (in `tests/test_api_safety.py`, Pillow-generated fixtures): 6 test cases — `HOST == "127.0.0.1"` and `PORT == 8000`; `MAX_BODY_BYTES > 0` and `REQUEST_TIMEOUT_SECONDS > 0`; an in-cap image passes; an over-cap image raises `ImageValidationError`; non-image bytes raise `ImageValidationError`; a decompression bomb (monkeypatched low `Image.MAX_IMAGE_PIXELS`) raises `ImageValidationError` — compile, not executed
- [x] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [x] Test count: 6 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

---

### T6: Add `router` + `GET /api/v1/health` to `src/api/routes.py`

**What**: The `APIRouter(prefix="/api/v1")` and the health endpoint returning service health, the masked gateway provider, the keyring backend, and SQLite readiness.
**Where**: `src/api/routes.py`
**Depends on**: T1
**Reuses**: `src/core/config.py` (`get_settings`), `src/core/secrets.py` (`keyring_backend_status` — already built by 02-core), `src/db/repository.py` (`Repository.check_database_ready` — already built by 07), `src/api/schemas.py` (`HealthResponse`)

**Requirement**: API-03

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `router = APIRouter(prefix="/api/v1")` defined
- [x] `@router.get("/health", response_model=HealthResponse)` returns `status="ok"` (or `"degraded"` when the DB is unreachable), `gateway_provider=get_settings().gateway_provider` (masked — provider name only, never a key), `keyring_backend=keyring_backend_status()`, and `database="ok"`/`"unavailable"` from `repository.check_database_ready()`
- [x] The DB probe is wrapped so a connection failure degrades gracefully (`database="unavailable"`, `status="degraded"`) instead of raising
- [x] No secret-bearing field appears in the response
- [x] Integration tests written (in `tests/test_api_routes_health.py`, a minimal `FastAPI()` app with `include_router(router)` in-test, `get_data_dir` monkeypatched to `tmp_path`): 4 test cases — `GET /api/v1/health` → 200 with the four fields; the response contains no raw key / no secret-bearing field; `database` is `"ok"` when the DB is reachable and `"unavailable"` when `check_database_ready` is monkeypatched to `False`; `gateway_provider` equals the configured provider name (masked) — compile, not executed
- [x] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [x] Test count: 4 test cases declared (no silent deletions)

**Tests**: integration
**Gate**: compile

---

### T7: Add `create_app()` + CORS + 413 middleware + exception handlers + DI to `src/api/main.py`

**What**: The app factory wiring safety together: CORS allowlist, the 413 body-size middleware, domain-exception→HTTP handlers, dependency injection on `app.state`, the module-level `app` singleton, and a loopback `run()`.
**Where**: `src/api/main.py`
**Depends on**: T5, T6
**Reuses**: `src/api/routes.py` (`router`), `src/api/main.py` helpers (T5), `src/gateway/client.py` (`GatewayClient`), `src/db/repository.py` (`Repository`, `get_db_path`), `src/core/config.py` (`get_settings`), `src/api/schemas.py` (`ErrorResponse`)

**Requirement**: API-01, API-02, API-04

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `BodySizeLimitMiddleware` (ASGI) defined: returns a 413 JSON response (pt-BR `detail`) when `Content-Length` exceeds `MAX_BODY_BYTES`, otherwise passes through
- [x] `create_app(*, db_path: Path | None = None, gateway_client: GatewayClient | None = None, settings: Settings | None = None) -> FastAPI` defined: sets `app.state.settings`/`db_path`/`gateway_client`, adds `CORSMiddleware` with `allow_origins=["http://127.0.0.1:8501", "http://localhost:8501"]`, adds `BodySizeLimitMiddleware`, registers exception handlers (config errors → 500, `GatewayTransientError` → 502, `ImageValidationError`/`DocumentTooLargeError`/`PdfRasterizationError` → 400, timeout → 504, all pt-BR `detail`), and `include_router(router)`
- [x] DI helpers in `routes.py`/`main.py` resolve a lazy per-app `Repository` and the injected `GatewayClient` from `request.app.state` (no `main ↔ routes` circular import)
- [x] `app = create_app()` module singleton and `run()` that calls `uvicorn.run(app, host=HOST, port=PORT)` under `if __name__ == "__main__"`
- [x] Integration tests written (in `tests/test_api_app.py`, `TestClient(create_app(...))`): 7 test cases — an external-origin request is denied (no `access-control-allow-origin`); `http://127.0.0.1:8501` origin is allowed; `http://localhost:8501` origin is allowed; an oversized body (monkeypatched low `MAX_BODY_BYTES`) → 413 with pt-BR `detail`; `openapi.json` is served and lists `/api/v1/health`; a `GatewayTransientError` maps to 502 with a pt-BR `detail`; a config error maps to 500 with a pt-BR `detail` — compile, not executed
- [x] Build gate passes: `python -m compileall -q src tests && mypy src tests && pytest --collect-only -q`
- [x] Test count: 7 test cases declared (no silent deletions)

**Tests**: integration
**Gate**: build

---

### T8: Add `POST /api/v1/transcribe` to `src/api/routes.py`

**What**: The multi-file transcribe endpoint: accept one or more files (images/PDFs) + a `document_type` (`response` | `statement` | `answer_key`), rasterize/normalize them in order, check the whole-document OCR cache, run Stage 1 if needed, store the document + transcription, detect questions when the document is a statement, and return `TranscriptionResponse`.
**Where**: `src/api/routes.py`
**Depends on**: T6, T7, T2
**Reuses**: `src/vision/preprocessor.py` (`normalize_image`, `image_to_data_url`, `pdf_to_data_urls`, `PREPROCESSOR_VERSION`), `src/pipeline/transcriber.py` (`transcribe`, `resolve_ocr_model`, `Transcription`), `src/pipeline/questions.py` (`detect_questions`), `src/db/storage.py` (`save_document_file`), `src/db/repository.py` (`save_document`, cache get/put), `src/db/cache_key.py` (`cache_key_for`), `src/api/main.py` (`validate_image_dimensions`, `get_settings`), `src/api/schemas.py` (`TranscriptionResponse`)

**Requirement**: API-06, API-07, API-08

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `@router.post("/transcribe", response_model=TranscriptionResponse)` binds multipart `files: list[UploadFile]` (one or more) and `document_type: Annotated[str, Form()]`
- [x] For each file in order: read bytes → branch PDF vs image (by content-type/extension) → validate (`validate_image_dimensions` for images, `rasterize_pdf`'s page-dimension cap for PDFs) → `pdf_to_data_urls` (PDF) or `normalize_image` + `image_to_data_url` (image), accumulating `enhanced` (Stage 1) and `original` (Stage 2) data URLs
- [x] A whole-document cache key is composed via `cache_key_for(sha256(concat(enhanced PNG bytes)), resolve_ocr_model(settings), PREPROCESSOR_VERSION)`; on a hit the cached `Transcription` is returned without invoking `transcribe()`; on a miss `transcribe(enhanced_data_urls, client=..., settings=...)` runs and the result is stored via `put_cached_transcription`
- [x] Original bytes are stored via `save_document_file` → `save_document(kind=document_type, files=...)`, yielding `document_id`
- [x] When `document_type == "statement"`, `questions = detect_questions(transcription)` populates the response; otherwise `questions` is `None`
- [x] Returns `TranscriptionResponse(document_id, document_type, transcription, questions)`; the answer key is transcribed exactly like the response (editable line-by-line `Transcription`)
- [x] Non-decodable uploads map to 400 (via the exception handlers); oversized dimensions map to 400
- [x] Integration tests written (in `tests/test_api_routes_transcribe.py`, `TestClient(create_app(db_path=tmp, gateway_client=FakeClient))` with `get_data_dir` monkeypatched to `tmp_path`, `transcribe` via a fake `GatewayClient`): 8 test cases — an image upload → 200 `TranscriptionResponse`; a PDF upload → 200; two files → one merged transcription (lines from both, in order); `document_type=statement` → detected questions in the response; `document_type=answer_key` → 200 with an editable line-by-line transcription; a second identical upload hits the cache (the fake gateway's `complete` is called once across both requests); non-decodable bytes → 400; an over-cap image → 400 — compile, not executed
- [x] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [x] Test count: 8 test cases declared (no silent deletions)

**Tests**: integration
**Gate**: compile

---

### T9: Add `POST /api/v1/evaluate` to `src/api/routes.py`

**What**: The per-question evaluate endpoint: accept document references + edited transcriptions + confirmed questions; reload the response/statement/answer-key images, derive sections server-side, run Stage 2 per-question, persist results + document references, and return per-question results. Missing/`<= 0` `max_score` and an unsupported answer-key type → 400.
**Where**: `src/api/routes.py`
**Depends on**: T6, T7, T3
**Reuses**: `src/pipeline/evaluator.py` (`grade_questions`, `QuestionInput`, `EnunciadoInput`, `EnunciadoSource`, `EvaluationResult`), `src/pipeline/questions.py` (`Question`, `match_sections`), `src/vision/preprocessor.py` (rasterize/normalize), `src/db/repository.py` (`get_document`, `create_session`), `src/api/main.py` (`validate_image_dimensions`), `src/api/schemas.py` (`EvaluationRequest`, `EvaluationResponse`)

**Requirement**: API-09, API-10, API-11

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `@router.post("/evaluate", response_model=EvaluationResponse)` accepts a JSON `EvaluationRequest`; FastAPI rejects a missing/non-positive `max_score` with 400 (API-10) via the schema validator
- [ ] Reloads the response document (`get_document(response_document_id)` → files → storage bytes → re-rasterize colour originals → `student_image_data_urls`) and, when present, the answer-key document (`answer_key_image_data_urls`); an unknown `response_document_id` → 404
- [ ] An answer key provided via a reference whose document `kind != "answer_key"` → 400 (API-11)
- [ ] Builds the confirmed `Question` list (`label`, `texto=statement`) and derives `response_sections = match_sections(response_transcription, questions)` and `answer_key_sections = match_sections(answer_key_transcription, questions)` (when a key is present)
- [ ] Builds `QuestionInput` per question (`label`, `statement`, `response_section`, `answer_key_section`, `max_score`) and an `EnunciadoInput` (FILE mode from the statement document's images, else TEXT); calls `grade_questions(...)` with the injected `GatewayClient`
- [ ] Persists via `create_session(response_document_id, statement_document_id, answer_key_document_id, response_transcription, statement_transcription=None, answer_key_transcription, questions, response_sections, answer_key_sections, results=result.questions)` and returns `EvaluationResponse(record_id, result)`
- [ ] Integration tests written (in `tests/test_api_routes_evaluate.py`, `TestClient(create_app(db_path=tmp, gateway_client=FakeClient))`, `grade_questions` via a fake `GatewayClient`): 7 test cases — two questions → two separate per-question `QuestionResult`s; a missing `max_score` → 400; `max_score == 0` → 400; an answer key whose document `kind != "answer_key"` → 400; an answer key provided → `key_source == UPLOADED`; no key → `key_source == AI_DERIVED` with a derived answer; an unknown `response_document_id` → 404 — compile, not executed
- [ ] Build gate passes: `python -m compileall -q src tests && mypy src tests && pytest --collect-only -q`
- [ ] Test count: 7 test cases declared (no silent deletions)

**Tests**: integration
**Gate**: build

---

### T10: Add `GET /api/v1/history` to `src/api/routes.py`

**What**: The history list endpoint returning past grading sessions newest-first.
**Where**: `src/api/routes.py`
**Depends on**: T6, T7, T4
**Reuses**: `src/db/repository.py` (`list_sessions`), `src/api/schemas.py` (`HistoryItem`)

**Requirement**: API-14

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

### T11: Add `GET /api/v1/history/{record_id}` to `src/api/routes.py`

**What**: The history retrieve endpoint returning a single grading session by id (document references, matched questions, per-question results), 404 for unknown ids.
**Where**: `src/api/routes.py`
**Depends on**: T6, T7, T4
**Reuses**: `src/db/repository.py` (`get_session`, `SessionRecord`, `QuestionRecord`), `src/api/schemas.py` (`HistoryRecord`, `HistoryQuestion`, `DocumentReference`)

**Requirement**: API-14

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `@router.get("/history/{record_id}", response_model=HistoryRecord)` returns the full record (mapped from `get_session(record_id)`) — document refs, `questions` (each with matched `response_section`/`answer_key_section`), and `results`
- [ ] An unknown `record_id` → 404 (pt-BR `detail`)
- [ ] Integration tests written (in `tests/test_api_routes_history.py`, a session pre-seeded in `tmp_path`): 2 test cases — get by id returns the full record with matched sections + results; an unknown id → 404 — compile, not executed
- [ ] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [ ] Test count: 2 test cases declared (no silent deletions)

**Tests**: integration
**Gate**: compile

---

### T12: Add `GET /api/v1/history/{record_id}/export` to `src/api/routes.py`

**What**: The export endpoint streaming a PDF or Markdown report of a grading session; 400 for an unsupported `format`, 404 for an unknown record.
**Where**: `src/api/routes.py`
**Depends on**: T6, T7, T4, T11
**Reuses**: `src/db/repository.py` (`get_session`), `src/export/report.py` (`build_report_content`, `render_markdown`, `render_pdf`), `src/api/schemas.py` (`ErrorResponse`)

**Requirement**: API-12

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `@router.get("/history/{record_id}/export")` accepts `format: Literal["pdf", "md"]` and streams the report
- [ ] Rebuilds `QuestionInput`s from the session (statement from `QuestionRecord.text`, `response_section`/`answer_key_section` from `QuestionRecord`, `max_score` from the matched `QuestionResult`) and calls `build_report_content(questions, result)`
- [ ] `format=pdf` → `Response(media_type="application/pdf", content=render_pdf(...))`; `format=md` → `Response(media_type="text/markdown", content=render_markdown(...))`
- [ ] An unsupported `format` → 400; an unknown `record_id` → 404
- [ ] Integration tests written (in `tests/test_api_routes_export.py`, a session pre-seeded in `tmp_path`): 4 test cases — `format=pdf` → 200 with `application/pdf` and a `%PDF`-prefixed body; `format=md` → 200 with `text/markdown` and a non-empty body; `format=docx` → 400; unknown `record_id` → 404 — compile, not executed
- [ ] Build gate passes: `python -m compileall -q src tests && mypy src tests && pytest --collect-only -q`
- [ ] Test count: 4 test cases declared (no silent deletions)

**Tests**: integration
**Gate**: build

---

### T13: Run unit tests and fix failures

**What**: Execute the unit suite; triage and fix every failure.
**Where**: project test suite (fixes touch only files implicated by a failure)
**Depends on**: T12
**Reuses**: Gate Check Commands (`test-unit`)

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `pytest -q -m "not integration"` exits 0
- [ ] Executed count matches the 27 unit tests authored (4 + 4 + 8 + 5 + 6), no deletions or skips
- [ ] Each fix is its own atomic commit; no test weakened, skipped, or deleted

**Tests**: run-only
**Gate**: test-unit

---

### T14: Run integration tests and fix failures

**What**: Execute the integration suite (FastAPI `TestClient` against a `tmp_path` store, mocked gateway); triage and fix every failure.
**Where**: project test suite (fixes touch only files implicated by a failure)
**Depends on**: T13
**Reuses**: Gate Check Commands (`test-full`)

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `pytest -q -m integration` exits 0
- [ ] Executed count matches the 34 integration tests authored (4 + 7 + 8 + 7 + 2 + 2 + 4), no deletions or skips
- [ ] Each fix is its own atomic commit; no test weakened, skipped, or deleted

**Tests**: run-only
**Gate**: test-full

---

### T15: Full-suite run and count reconciliation

**What**: Run the full suite plus lint once; reconcile executed vs authored counts.
**Where**: project test suite
**Depends on**: T14
**Reuses**: Gate Check Commands (`test-all`)

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `pytest -q && ruff check . && ruff format --check .` exits 0
- [ ] Executed count = 61 (total authored across dev tasks: 27 unit + 34 integration); every skip justified

**Tests**: run-only
**Gate**: test-all

---

## Phase Execution Map

```
Phase 1 → Phase 2 → Phase 3 → Phase 4 (Test Execution)

Phase 1:  T1 -> T2
          T1 -> T3
          T1 -> T4
Phase 2:  T5 -> T7
          T6 -> T7
Phase 3:  T8
          T9
          T10
          T11 -> T12
Phase 4:  T13 -> T14 -> T15
```

Execution is strictly sequential - there is no intra-phase parallelism. A single agent works one task at a time, in order.

---

## Diagram-Definition Cross-Check

| Task | Depends On (task body) | Diagram Shows | Status |
| --- | --- | --- | --- |
| T1 | None | (start) | ✅ Match |
| T2 | T1 | T1 → T2 | ✅ Match |
| T3 | T1 | T1 → T3 | ✅ Match |
| T4 | T1 | T1 → T4 | ✅ Match |
| T5 | None | (start) | ✅ Match |
| T6 | T1 | (T1 cross-phase, not drawn) | ✅ Match |
| T7 | T5, T6 | T5 → T7, T6 → T7 | ✅ Match |
| T8 | T6, T7, T2 | (cross-phase, not drawn) | ✅ Match |
| T9 | T6, T7, T3 | (cross-phase, not drawn) | ✅ Match |
| T10 | T6, T7, T4 | (cross-phase, not drawn) | ✅ Match |
| T11 | T6, T7, T4 | (cross-phase, not drawn) | ✅ Match |
| T12 | T6, T7, T4, T11 | T11 → T12 (T6, T7, T4 cross-phase) | ✅ Match |
| T13 | T12 | (cross-phase, not drawn) | ✅ Match |
| T14 | T13 | T13 → T14 | ✅ Match |
| T15 | T14 | T14 → T15 | ✅ Match |

---

## Test Co-location Validation

| Task | Code Layer Created/Modified | Matrix Requires | Task Says | Status |
| --- | --- | --- | --- | --- |
| T1: `HealthResponse` + `ErrorResponse` | Pydantic schemas | unit | unit | ✅ OK |
| T2: `TranscriptionResponse` | Pydantic schemas | unit | unit | ✅ OK |
| T3: `ConfirmedQuestion` + `EvaluationRequest` + `EvaluationResponse` | Pydantic schemas | unit | unit | ✅ OK |
| T4: `DocumentReference` + `HistoryItem` + `HistoryRecord` | Pydantic schemas | unit | unit | ✅ OK |
| T5: safety helpers + loopback constants | safety helpers | unit | unit | ✅ OK |
| T6: `router` + health | endpoint contract (health) | integration | integration | ✅ OK |
| T7: `create_app` + CORS + 413 + handlers + DI | app factory & middleware | integration | integration | ✅ OK |
| T8: transcribe endpoint | endpoint contract (transcribe) | integration | integration | ✅ OK |
| T9: evaluate endpoint | endpoint contract (evaluate) | integration | integration | ✅ OK |
| T10: history list endpoint | endpoint contract (history) | integration | integration | ✅ OK |
| T11: history get endpoint | endpoint contract (history) | integration | integration | ✅ OK |
| T12: export endpoint | endpoint contract (export) | integration | integration | ✅ OK |
| T13 | (no code layer) | run-only | run-only | ✅ OK |
| T14 | (no code layer) | run-only | run-only | ✅ OK |
| T15 | (no code layer) | run-only | run-only | ✅ OK |
