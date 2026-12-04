# REST API Design

**Spec**: `.specs/features/09-api/spec.md`
**Status**: Draft

---

## Architecture Overview

`src/api/` is the loopback-bound FastAPI boundary that turns the pipeline (`04-vision` → `05-transcription` → `06-evaluation`), persistence (`07`), and export (`08`) into a versioned HTTP interface under `/api/v1/...`. It is a **thin orchestration layer**, not a second implementation of grading logic: it binds multipart uploads and JSON bodies to Pydantic v2 contracts, rasterizes/normalizes via `04-vision`, invokes Stage 1/Stage 2 via the pipeline (which reaches `03-gateway`), persists via `07`, and streams reports via `08`.

Three files, per the feature contract:

- `src/api/schemas.py` — Pydantic v2 request/response contracts.
- `src/api/routes.py` — the `APIRouter` and every endpoint handler + small private orchestration helpers.
- `src/api/main.py` — `create_app()`, safety middleware/guards, exception handlers, dependency injection, loopback constants, and the module-level `app` singleton.

The API never binds `0.0.0.0`, never returns a raw key, and reaches models only by calling `transcribe()` / `grade_questions()` (it constructs a `GatewayClient` to pass in, but never calls `complete()` directly).

The updated flow is **multi-document and per-question** (AD-004): each of the three documents (response, statement, answer key) is uploaded separately as one or more files and transcribed the same way; the statement additionally yields detected questions; evaluation grades a list of confirmed questions per-question.

```mermaid
graph TD
    UI["Streamlit UI (127.0.0.1:8501)"] -->|httpx| APP["create_app() / app"]
    APP --> CORS["CORSMiddleware (allow 127.0.0.1:8501 + localhost:8501 only)"]
    APP --> BODY["BodySizeLimitMiddleware (413)"]
    APP --> R["router (routes.py)"]
    R --> H["GET /api/v1/health"]
    R --> TR["POST /api/v1/transcribe (files + document_type)"]
    R --> EV["POST /api/v1/evaluate (questions + doc refs)"]
    R --> HY["GET /api/v1/history, /history/{record_id}"]
    R --> EX["GET /api/v1/history/{record_id}/export"]
    TR --> V4["04-vision: rasterize/normalize -> enhanced + original data URLs"]
    TR --> PERS["07: save_document_file / save_document / cache get+put"]
    TR --> TR5["05: transcribe() -> Transcription; detect_questions() when statement"]
    EV --> V4
    EV --> PERS2["07: get_document (reload images) + create_session"]
    EV --> EV6["06: grade_questions() -> EvaluationResult"]
    HY --> PERS
    EX --> PERS
    EX --> X8["08: build_report_content / render_markdown / render_pdf"]
    TR5 --> GW["03: GatewayClient (via pipeline)"]
    EV6 --> GW
    H --> CORE["02: get_settings / keyring_backend_status"]
    H --> DB["07: Repository.check_database_ready"]
```

---

## Code Reuse Analysis

### Existing Components to Leverage

| Component | Location | How to Use |
| --- | --- | --- |
| `transcribe()`, `resolve_ocr_model()`, `Transcription`, `TranscriptionLine` | `src/pipeline/transcriber.py` (05) | Stage 1 call; response schema reuse; the edited transcription flows back through `evaluate` |
| `detect_questions()`, `match_sections()`, `Question` | `src/pipeline/questions.py` (05) | Statement question detection (API-07); server-side section matching at `evaluate` (API-09) |
| `grade_questions()`, `QuestionInput`, `EnunciadoInput`, `EnunciadoSource`, `KeySource`, `EvaluationResult`, `QuestionResult`, `StepFeedback` | `src/pipeline/evaluator.py` (06) | Stage 2 per-question call; `EvaluationResult` nested in the evaluate response |
| `normalize_image()`, `image_to_data_url()`, `pdf_to_data_urls()`, `rasterize_pdf()`, `PdfRasterizationError`, `ProcessedImageDataUrls`, `PREPROCESSOR_VERSION` | `src/vision/preprocessor.py` (04) | Rasterize/normalize uploads into enhanced (Stage 1) + original (Stage 2) data URLs |
| `Repository`, `open_repository`, `get_db_path`, `get_data_dir` | `src/db/repository.py` (07) | Persistence DI; history; DB path; `Repository.check_database_ready()` for health |
| `save_document_file()`, `StoredFile`, `save_document()`, `get_document()`, `DocumentRecord`, `DocumentTooLargeError`, `MAX_UPLOAD_DIMENSION` | `src/db/storage.py` / `repository.py` (07) | Store upload bytes under `uploads`; group ordered files into a logical document; reload by id |
| `cache_key_for()`, cache get/put | `src/db/cache_key.py` + `repository.py` (07) | Compose the OCR cache key; skip Stage 1 on a hit |
| `create_session()`, `list_sessions()`, `get_session()`, `SessionSummary`, `SessionRecord`, `QuestionRecord` | `src/db/repository.py` (07) | Persist the grading session; history list/get |
| `build_report_content()`, `render_markdown()`, `render_pdf()`, `ReportExportError` | `src/export/report.py` (08) | Stream PDF/MD reports |
| `GatewayClient`, `GatewayConfigError`, `GatewayTransientError` | `src/gateway/client.py` + `errors.py` (03) | Construct only — passed to the pipeline, never called directly |
| `get_settings()`, `Settings` | `src/core/config.py` (02) | `gateway_provider` for health; model/config for the pipeline |
| `keyring_backend_status()` | `src/core/secrets.py` (02) | Health keyring status (already built by 02-core — reuse, no new task) |

### Integration Points

| System | Integration Method |
| --- | --- |
| `src/pipeline` (05/06) | API calls `transcribe()` / `grade_questions()` with a `GatewayClient` it constructs; `detect_questions()` / `match_sections()` for question detection and section matching |
| `src/vision` (04) | API rasterizes/normalizes uploads into (enhanced, original) data URLs before calling the pipeline |
| `src/db` (07) | API uses `Repository` + `save_document_file`/`save_document`/`get_document` + `cache_key_for` + `create_session`/`list_sessions`/`get_session` |
| `src/export` (08) | API loads a session and calls `build_report_content` + `render_pdf`/`render_markdown` |
| `src/ui` (10) | Future client — talks only over `httpx` to `API_BASE_URL` (import boundary, never imports backend) |

---

## Components

### `src/api/schemas.py` — request/response contracts

- **Purpose**: Pydantic v2 models for every endpoint's request validation and response serialization.
- **Location**: `src/api/schemas.py`
- **Interfaces**: the models in **Data Models** below.
- **Dependencies**: `pydantic`, `src/pipeline/transcriber.py` (`Transcription`, `TranscriptionLine`), `src/pipeline/questions.py` (`Question`), `src/pipeline/evaluator.py` (`EvaluationResult`, `QuestionResult`).
- **Reuses**: 05/06 models directly (no re-declaration).

### `src/api/routes.py` — `router` + endpoints

- **Purpose**: The `APIRouter(prefix="/api/v1")` with the health, transcribe, evaluate, history list/get, and export handlers, plus private orchestration helpers (`_document_to_data_urls`, `_read_upload`, `_load_session_or_404`).
- **Location**: `src/api/routes.py`
- **Interfaces**:
  - `router = APIRouter(prefix="/api/v1")`
  - `async def health() -> HealthResponse`
  - `async def transcribe(files: list[UploadFile], document_type: str) -> TranscriptionResponse`
  - `async def evaluate(payload: EvaluationRequest) -> EvaluationResponse`
  - `async def list_history() -> list[HistoryItem]`
  - `async def get_history(record_id: int) -> HistoryRecord`
  - `async def export_record(record_id: int, format: str) -> Response`
- **Dependencies**: `schemas`, `04-vision`, `05/06` pipeline, `07` db, `08` export, `request.app.state` (DI from `main`).
- **Reuses**: the pipeline + persistence + export functions.

### `src/api/main.py` — app factory + safety + DI

- **Purpose**: Build the app with the CORS allowlist, the 413 body-size middleware, the decompression-bomb/dimension guard, exception→HTTP mapping, and dependency injection; expose `app` and a loopback `run()`.
- **Location**: `src/api/main.py`
- **Interfaces**:
  - `HOST = "127.0.0.1"`, `PORT = 8000`, `MAX_BODY_BYTES = 50 * 1024 * 1024`, `REQUEST_TIMEOUT_SECONDS = 300.0`
  - `ImageValidationError(Exception)` (pt-BR)
  - `validate_image_dimensions(data: bytes, *, max_dimension: int = MAX_UPLOAD_DIMENSION) -> None`
  - `BodySizeLimitMiddleware` (ASGI) — 413 when `Content-Length` exceeds `MAX_BODY_BYTES`
  - `create_app(*, db_path: Path | None = None, gateway_client: GatewayClient | None = None, settings: Settings | None = None) -> FastAPI`
  - `app = create_app()`, `run()`
- **Dependencies**: `fastapi`, `starlette`, `PIL`, `src/core/config.py`, `src/core/secrets.py`, `src/db/repository.py`, `src/gateway/client.py`, `src/api/routes.py`.
- **Reuses**: 07's `MAX_UPLOAD_DIMENSION`, `get_db_path`, `Repository`; 03's `GatewayClient`.

> **DI note (no circular import).** `create_app()` stores `app.state.settings`, `app.state.db_path`, and `app.state.gateway_client`. Handlers read them via `request.app.state`, and two tiny `Depends` helpers in `routes.py` (`_get_repository`, `_get_gateway_client`) resolve a lazy per-app `Repository` and the injected `GatewayClient`. `main.py` imports `routes` (one direction only), so there is no `main ↔ routes` circular import.

---

## Data Models

All models are Pydantic v2. User-facing strings (feedback, error `detail`) are pt-BR per `AGENTS.md`. Reused pipeline models (`Transcription`, `Question`, `EvaluationResult`, `QuestionResult`) are imported, not re-declared.

### `HealthResponse`

```python
class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]   # "degraded" when the DB is unreachable
    gateway_provider: str               # masked: provider name only, never a key
    keyring_backend: str                # "keyring" | "env"
    database: str                       # "ok" | "unavailable"
```

### `TranscriptionResponse`

```python
class TranscriptionResponse(BaseModel):
    document_id: int                                     # documents.id (the logical document)
    document_type: Literal["response", "statement", "answer_key"]
    transcription: Transcription                         # reused from 05 (linhas + totals + notes)
    questions: list[Question] | None = None              # populated only when document_type == "statement"
```

`Question` (05) carries `label: str` and `texto: str` — the detected questions (API-07). For `statement` the handler sets `questions = detect_questions(transcription)`; otherwise `None`.

### Evaluation request (JSON, not multipart)

```python
class ConfirmedQuestion(BaseModel):
    label: str                          # matches a detected question label
    statement: str                      # the question statement text (from detection, user-editable)
    max_score: float                    # REQUIRED, > 0 (API-10: missing/<=0 -> 400)
    # response_section / answer_key_section are DERIVED server-side via match_sections(),
    # not sent by the client (see Open Decisions #2).

class EvaluationRequest(BaseModel):
    response_document_id: int                    # required: images for the multimodal grader
    statement_document_id: int | None = None     # optional
    answer_key_document_id: int | None = None    # optional (absent = AI-derived answer)
    response_transcription: Transcription        # user-edited response lines (required)
    answer_key_transcription: Transcription | None = None   # user-edited key lines (optional)
    questions: list[ConfirmedQuestion]           # non-empty list of confirmed questions
```

### `EvaluationResponse`

```python
class EvaluationResponse(BaseModel):
    record_id: int                    # sessions.id
    result: EvaluationResult          # reused from 06 (questions: list[QuestionResult] + totals)
```

### History models

```python
class FileReference(BaseModel):
    position: int
    original_filename: str

class DocumentReference(BaseModel):
    id: int
    kind: str                         # "response" | "statement" | "answer_key"
    files: list[FileReference]

class HistoryItem(BaseModel):         # mirrors SessionSummary
    id: int
    created_at: str
    total_score: float

class HistoryQuestion(BaseModel):     # mirrors QuestionRecord (carries matched sections)
    label: str
    text: str
    response_section: str
    answer_key_section: str | None

class HistoryRecord(BaseModel):       # mirrors SessionRecord
    id: int
    created_at: str
    response_document: DocumentReference | None
    statement_document: DocumentReference | None
    answer_key_document: DocumentReference | None
    questions: list[HistoryQuestion]  # matched sections (API-14)
    results: list[QuestionResult]     # per-question results (API-14)
```

### `ErrorResponse`

```python
class ErrorResponse(BaseModel):
    detail: str                       # pt-BR
```

---

## Endpoint Contracts

| Method & path | Request | Response | Status |
| --- | --- | --- | --- |
| `GET /api/v1/health` | — | `HealthResponse` | 200 |
| `POST /api/v1/transcribe` | multipart: `files: list[UploadFile]` + `document_type: Form[str]` | `TranscriptionResponse` | 200 / 400 / 413 |
| `POST /api/v1/evaluate` | JSON `EvaluationRequest` | `EvaluationResponse` | 200 / 400 / 404 |
| `GET /api/v1/history` | — | `list[HistoryItem]` | 200 |
| `GET /api/v1/history/{record_id}` | path `record_id` | `HistoryRecord` | 200 / 404 |
| `GET /api/v1/history/{record_id}/export?format=pdf\|md` | query `format` | streamed `Response` | 200 / 400 / 404 |

**Transcribe orchestration (API-06..08).** For each uploaded file: read bytes → `validate_image_dimensions` → branch PDF (`pdf_to_data_urls`) vs image (`normalize_image` + `image_to_data_url`) → accumulate `enhanced` and `original` data URLs in upload order. Compose one cache key over the whole document (`cache_key_for(sha256(concat(enhanced PNG bytes)), resolve_ocr_model(settings), PREPROCESSOR_VERSION)`) → `get_cached_transcription` hit returns without OCR; miss runs `transcribe(enhanced_data_urls)` then `put_cached_transcription`. Store the original bytes via `save_document_file` → `save_document(kind=document_type, files=...)` → `document_id`. When `document_type == "statement"`, compute `detect_questions(transcription)`. Return `TranscriptionResponse`. The answer key is transcribed exactly like the response (API-08) — a line-by-line, editable `Transcription` with no special handling.

**Evaluate orchestration (API-09..11).** Validate each `ConfirmedQuestion.max_score` (> 0, present — API-10) and the answer-key reference (API-11). Reload the response document (`get_document(response_document_id)` → files → storage bytes → re-rasterize colour originals → `student_image_data_urls`); same for the answer key (`answer_key_image_data_urls`). Derive per-question sections server-side: `response_sections = match_sections(response_transcription, questions)`, `answer_key_sections = match_sections(answer_key_transcription, questions)` (when a key is present). Build `QuestionInput(label, statement, response_section, answer_key_section, max_score)` per question, an `EnunciadoInput` from the statement document (see Open Decisions #5), then `grade_questions(...)` → `EvaluationResult`. Persist via `create_session(response_document_id, statement_document_id, answer_key_document_id, response_transcription, statement_transcription=None, answer_key_transcription, questions, response_sections, answer_key_sections, results=result.questions)`. Return `EvaluationResponse(record_id, result)`.

**History (API-14).** `GET /history` maps `list_sessions()` → `list[HistoryItem]`. `GET /history/{record_id}` maps `get_session(record_id)` → `HistoryRecord` (documents, questions with matched sections, per-question results); unknown id → 404.

**Export (API-12).** `GET /history/{record_id}/export?format=pdf|md`: load the session, rebuild `QuestionInput`s (statement from `QuestionRecord.text`, `response_section`/`answer_key_section` from `QuestionRecord`, `max_score` from the matched `QuestionResult`), `build_report_content(questions, result)` → `render_pdf`/`render_markdown`, stream with `application/pdf`/`text/markdown`.

---

## Error Handling Strategy

| Error Scenario | Handling | User Impact (pt-BR `detail`) |
| --- | --- | --- |
| Body exceeds `MAX_BODY_BYTES` | `BodySizeLimitMiddleware` → 413 | "Arquivo muito grande." |
| Upload not a decodable image/PDF | `PdfRasterizationError` / Pillow open failure → 400 | "Documento inválido ou ilegível." |
| Decompression bomb / image over dimension cap | `validate_image_dimensions` → `ImageValidationError` → 400 | "Imagem excede o limite permitido." |
| Missing / non-positive `max_score` | schema/handler validation → 400 (API-10) | "Informe a pontuação máxima da questão." |
| Unsupported answer-key type | handler validation → 400 (API-11) | "Tipo de espelho de correção não suportado." |
| Unknown `document_id` (evaluate) | `get_document` miss → 404 | "Documento não encontrado." |
| Unknown `record_id` (history/export) | `get_session` miss → 404 | "Registro não encontrado." |
| `format` not `pdf`/`md` (export) | handler validation → 400 | "Formato inválido. Use 'pdf' ou 'md'." |
| Missing config (`GatewayConfigError`, `SecretNotFoundError`, `TranscriptionConfigError`, `EvaluationConfigError`) | exception handler → 500 | "Configuração inválida no servidor." |
| Gateway transient failure (`GatewayTransientError`) | exception handler → 502 (surfaces last status) | "Falha temporária no serviço de IA." |
| Pipeline timeout (`asyncio.TimeoutError`) | handler → 504 | "Tempo limite excedido." |
| `DocumentTooLargeError` (07) | exception handler → 400 | "Documento excede o limite de dimensões." |

Exception handlers are registered on `create_app()` so domain errors map to HTTP responses without leaking internals or keys.

---

## Risks & Concerns

| Concern | Location | Impact | Mitigation |
| --- | --- | --- | --- |
| `python-multipart` not in 01-platform deps | `pyproject.toml` (01-platform) | `UploadFile`/`Form`/`File` fail at import/route time | Add `python-multipart` to the dependency list as part of this feature (see Open Decisions #8) |
| 03-gateway states "API does not touch `src/gateway`", but `transcribe()`/`grade_questions()` require a `client: GatewayClient` | `src/pipeline/*`, `src/gateway/client.py` | Contradiction in the cross-feature contract | API constructs a `GatewayClient` (import for construction only) and passes it to the pipeline; never calls `complete()` directly |
| `create_session()` requires full `Transcription` objects, but the evaluate request carries only per-question data unless transcriptions are passed | `src/db/repository.py` (07), `routes.py` | `response_transcription` is `NOT NULL`; a section-only request cannot populate it | The evaluate request carries the user-edited `response_transcription` (+ optional `answer_key_transcription`); see Open Decisions #2/#3 |
| Whole-document OCR cache vs per-page cache | `src/db/repository.py` (07), `routes.py` | Multi-page documents re-OCR a whole document on any single-page change | Whole-document key for the MVP (see Open Decisions #6); per-page caching is a future refinement |
| FastAPI cannot auto-bind multipart Form+File into one nested Pydantic model | FastAPI | The multipart wire shape is bound by the handler, not by FastAPI body binding | `transcribe` binds `files` + `document_type` Form field, then builds the Pydantic response model post-run |
| `observacoes_visuais` / `total_linhas_validas` lost when the user edits `linhas` | evaluate request carries the edited transcription | Edited transcription loses OCR-era visual notes | The client passes the edited `Transcription` back; `total_linhas_validas` is recomputed client-side/returned as-is (see Open Decisions #7) |

---

## Tech Decisions (only non-obvious ones)

| Decision | Choice | Rationale |
| --- | --- | --- |
| Upload encoding | `transcribe` = multipart/form-data + `UploadFile`; `evaluate` = JSON | Multi-file upload is idiomatic multipart; `evaluate` references already-uploaded documents (no new bytes) |
| Loopback binding | `HOST`/`PORT` constants in `main.py`; `app` singleton; CLI (01-platform) launches `uvicorn src.api.main:app` | Single source of truth; the CLI already owns subprocess launch |
| Repository/DI | lazy async-singleton on `app.state`, read via `request.app.state` | No lifespan ceremony; `TestClient` works without a context manager; no `main ↔ routes` circular import |
| OCR cache key | `cache_key_for(sha256(concat(enhanced PNG bytes)), ocr_model, preprocessor_version)` over the whole document | Reuse 07's pure helper; cache hit skips Stage 1 |
| `document_id` semantics | = `documents.id` (the logical document created by `save_document`) | The id `evaluate` uses to reload the original images for the multimodal grader |
| Section matching location | server-side `match_sections()` at `evaluate` | The UI cannot import `src/pipeline` (import boundary); 07's `save_questions` expects `match_sections()`-shaped dicts |
| Timeout | `REQUEST_TIMEOUT_SECONDS = 300.0` module constant; `asyncio.wait_for` around pipeline calls → 504 | Matches "blocking sync POST with an explicit timeout" |
| Health masking | `gateway_provider` returns the provider name only; no secret-bearing field exists | AGENTS.md: never return raw keys |
| Decompression guard | set `Image.MAX_IMAGE_PIXELS`; `validate_image_dimensions` checks a dimension cap (reuse 07's `MAX_UPLOAD_DIMENSION`) | Defense-in-depth with 07's `save_document` cap |

> **Project-level decisions:** none new — this feature conforms to AD-001 (modular specs), AD-002 (loopback HTTP boundary), AD-004 (answer key transcribed + editable; per-question grading). Feature-local decisions stay in this table.

---

## Open Decisions (surface before Execute — do not silently resolve)

1. **`document_type` + multiple files wire shape.** Chosen: `POST /api/v1/transcribe` multipart with `files: list[UploadFile]` (one or more) + `document_type: Annotated[str, Form()]`. Alternatives: `document_type` as a query param, or repeated `document_type` per file. Confirm multipart-with-a-single-Form-field.
2. **How `evaluate` obtains the response/answer-key sections.** The AC lists "response section, answer-key section" as *input*, but the import boundary forbids the UI from calling `match_sections()`. Chosen: the evaluate request carries the user-edited `response_transcription` (+ optional `answer_key_transcription`), and the API derives sections server-side via `match_sections()`. **Alternative (AC-literal):** the client sends pre-matched sections; this requires the UI to implement label matching itself or a "match" endpoint that is not in the spec. Confirm server-side matching.
3. **Exact per-question request schema.** Chosen: `ConfirmedQuestion{label, statement, max_score}` (statement carried because `QuestionInput.statement` is required by 06 and the UI already holds it from `detect_questions`). The AC lists only `label, max_score, response section, answer-key section`. Confirm whether `statement` is carried per question or re-derived from a `statement_transcription`.
4. **`create_session()` transcription columns.** 07 requires `response_transcription` (NOT NULL) and optional `statement_transcription`/`answer_key_transcription`. Chosen: evaluate carries the edited response/key transcriptions; `statement_transcription` is passed as `None` (the statement is represented by the confirmed questions' `statement` text). Confirm `statement_transcription=None` is acceptable for history.
5. **`EnunciadoInput` mapping.** 06 still models the statement as three sources (TEXT/FILE/EMBEDDED). In the new flow the statement is a transcribed document. Chosen: when `statement_document_id` is present, `EnunciadoInput(source=FILE, image_data_urls=<statement colour originals>)` (text part = `question.statement` + statement images); otherwise `source=TEXT`. Confirm FILE-mode mapping (or whether evaluate must support typed/embedded statement at all).
6. **OCR cache granularity for multi-file/multi-page documents.** Chosen: a single whole-document cache key (SHA-256 of concatenated enhanced PNG bytes). Alternative: per-page cache keys. Confirm whole-document for the MVP.
7. **`observacoes_visuais` on edited transcription.** Chosen: the edited `Transcription` returned by the client is passed through to `create_session` unchanged (no recompute). Confirm no server-side recompute.
8. **`python-multipart` dependency.** Must be added to `pyproject.toml` (cross-feature change to 01-platform) for `UploadFile`. Confirm the addition (or switch `transcribe` to JSON+base64).
9. **API-11 "unsupported answer-key type" semantics.** Chosen: the evaluate request references the answer key via `answer_key_document_id`; if a key is provided (`answer_key_transcription`/`answer_key_document_id` present) but the referenced document's `kind != "answer_key"` (or its files are not decodable image/PDF), reject 400. Confirm this reading of "unsupported type".
10. **History response field set.** Chosen: `HistoryRecord` exposes document references (id + kind + filenames, no storage paths/SHA-256) + questions with matched sections + per-question results — no full transcriptions. Confirm this is sufficient (vs also returning transcriptions).
