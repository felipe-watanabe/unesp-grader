# REST API Design

**Spec**: `.specs/features/09-api/spec.md`
**Status**: Draft

---

## Architecture Overview

`src/api/` is the loopback-bound FastAPI boundary that turns the pipeline (`04-vision` → `05-transcription` → `06-evaluation`), persistence (`07`), and export (`08`) into a versioned HTTP interface under `/api/v1/...`. It is a **thin orchestration layer over the pipeline**, not a second implementation of grading logic: it binds multipart uploads to Pydantic v2 contracts, rasterizes/normalizes via `04-vision`, invokes Stage 1/Stage 2 via the pipeline (which reaches `03-gateway`), persists via `07`, and streams reports via `08`.

Three files, per the feature contract:

- `src/api/schemas.py` — Pydantic v2 request/response contracts.
- `src/api/routes.py` — the `APIRouter` and every endpoint handler + its orchestration helper.
- `src/api/main.py` — `create_app()`, safety middleware/guards, exception handlers, dependency injection, loopback constants, and the module-level `app` singleton.

The API never binds `0.0.0.0`, never returns a raw key, and reaches models only by calling `transcribe()` / `grade_question()` (it constructs a `GatewayClient` to pass in, but never calls `complete()` directly).

```mermaid
graph TD
    UI["Streamlit UI (127.0.0.1:8501)"] -->|httpx| APP["create_app() / app"]
    APP --> CORS["CORSMiddleware (allow 127.0.0.1:8501 + localhost:8501 only)"]
    APP --> BODY["BodySizeLimitMiddleware (413)"]
    APP --> R["router (routes.py)"]
    R --> H["GET /api/v1/health"]
    R --> TR["POST /api/v1/transcribe"]
    R --> EV["POST /api/v1/evaluate/question"]
    R --> HY["GET /api/v1/history, /history/{id}"]
    R --> EX["GET /api/v1/history/{id}/export"]
    TR --> V4["04-vision: rasterize/normalize -> data URLs"]
    TR --> PERS["07: save_document / cache / reference"]
    TR --> TR5["05: transcribe() -> Transcription"]
    EV --> V4
    EV --> EV6["06: grade_question() -> GradingResult"]
    EV --> PERS
    HY --> PERS
    EX --> PERS
    EX --> X8["08: render_markdown / render_pdf"]
    TR5 --> GW["03: GatewayClient (via pipeline)"]
    EV6 --> GW
    H --> CORE["02: get_settings / keyring_backend_status"]
    H --> DB["07: check_database_ready"]
```

---

## Approach Exploration

The single non-trivial design choice is **how documents are uploaded** to `transcribe` and `evaluate/question` (which carries up to three documents: the student answer, an optional enunciado file, and an optional answer key).

| Approach | Shape | Trade-off | Verdict |
| --- | --- | --- | --- |
| A — multipart/form-data | `UploadFile` for each document; structured fields as `Form(...)`; the user-edited `linhas` as a JSON-encoded Form string | Idiomatic FastAPI upload; matches "upload a photo/PDF"; needs `python-multipart`; `linhas` serialization is a small awkwardness | **Chosen** |
| B — JSON + base64 | One JSON body; every document inline as a base64 data URL | No multipart dependency; payloads are ~33% larger and the UI must base64-encode files | Rejected (matches the pipeline's internal data-URL shape but not a clean "upload") |
| C — JSON + separate upload endpoint | Structured JSON references previously-uploaded document ids | Clean typed contracts but adds a "upload document" endpoint not in the spec | Rejected (extra endpoint, spec has none) |

`python-multipart` is **not** in `01-platform`'s dependency list, so choosing A requires a one-line dependency addition (flagged below).

---

## Code Reuse Analysis

### Existing Components to Leverage

| Component | Location | How to Use |
| --- | --- | --- |
| `transcribe()`, `Transcription`, `TranscriptionLine`, `compute_total_linhas_validas` | `src/pipeline/transcriber.py` (05) | Stage 1 call; response/request schema reuse; rebuild the edited `Transcription` locally |
| `grade_question()`, `GradingResult`, `EnunciadoInput`, `KeySource`, `EnunciadoSource` | `src/pipeline/evaluator.py` (06) | Stage 2 call; `GradingResult` nested in the evaluate response; enunciado mode values |
| `normalize_image()`, `pdf_to_data_urls()`, `rasterize_pdf()`, `image_to_data_url()`, `PdfRasterizationError` | `src/vision/preprocessor.py` (04) | Rasterize/normalize uploads into enhanced (Stage 1) + original (Stage 2) data URLs |
| `Repository`, `open_repository`, `get_db_path`, `get_data_dir` | `src/db/repository.py` (07) | Persistence DI; history; DB path |
| `save_document()`, `StoredDocument`, `DocumentTooLargeError` | `src/db/storage.py` (07) | Store upload bytes under `uploads`, return reference |
| `cache_key_for()` | `src/db/cache_key.py` (07) | Compose the OCR cache key from SHA-256 + OCR model + preprocessor version |
| `render_markdown()`, `render_pdf()`, `build_report_content()` | `src/export/report.py` (08) | Stream PDF/MD reports |
| `GatewayClient` | `src/gateway/client.py` (03) | Construct only — passed to the pipeline, never called directly |
| `get_settings()`, `Settings` | `src/core/config.py` (02) | `gateway_provider` for health; model/config for the pipeline |
| `resolve_secret`, `keyring` | `src/core/secrets.py` (02) | `keyring_backend_status()` (added here) |

### Integration Points

| System | Integration Method |
| --- | --- |
| `src/pipeline` (05/06) | API calls `transcribe()` / `grade_question()` with a `GatewayClient` it constructs |
| `src/vision` (04) | API rasterizes/normalizes uploads into data URLs before calling the pipeline |
| `src/db` (07) | API uses `Repository` + `save_document` + `cache_key_for` for persistence/cache/history |
| `src/export` (08) | API loads a session and calls `render_pdf`/`render_markdown` |
| `src/ui` (10) | Future client — talks only over `httpx` to `API_BASE_URL` (import boundary, never imports backend) |

---

## Components

### `src/api/schemas.py` — request/response contracts

- **Purpose**: Pydantic v2 models for every endpoint's request validation and response serialization.
- **Location**: `src/api/schemas.py`
- **Interfaces**: the models in **Data Models** below.
- **Dependencies**: `pydantic`, `src/pipeline/transcriber.py` (`TranscriptionLine`, `Transcription`), `src/pipeline/evaluator.py` (`GradingResult`).
- **Reuses**: 05/06 models directly (no re-declaration).

### `src/api/routes.py` — `router` + endpoints

- **Purpose**: The `APIRouter(prefix="/api/v1")` with the health, transcribe, evaluate, history, and export handlers, plus small private orchestration helpers (`_document_to_data_urls`, `_read_document_bytes`).
- **Location**: `src/api/routes.py`
- **Interfaces**:
  - `router = APIRouter(prefix="/api/v1")`
  - `async def health() -> HealthResponse`
  - `async def transcribe(file: UploadFile, ...) -> TranscriptionResponse`
  - `async def evaluate_question(...) -> QuestionEvaluationResponse`
  - `async def list_history(...) -> list[HistoryItem]`
  - `async def get_history(record_id: int, ...) -> HistoryRecord`
  - `async def export_record(record_id: int, format: str, ...) -> Response`
- **Dependencies**: `schemas`, `04-vision`, `05/06` pipeline, `07` db, `08` export, DI from `main`.
- **Reuses**: the pipeline + persistence + export functions.

### `src/api/main.py` — app factory + safety + DI

- **Purpose**: Build the app with the CORS allowlist, the 413 body-size middleware, the decompression-bomb/dimension guard, exception→HTTP mapping, and dependency injection; expose `app` and a loopback `run()`.
- **Location**: `src/api/main.py`
- **Interfaces**:
  - `HOST = "127.0.0.1"`, `PORT = 8000`, `MAX_BODY_BYTES = 50 * 1024 * 1024`, `REQUEST_TIMEOUT_SECONDS = 300.0`
  - `validate_image_dimensions(data: bytes, *, max_dimension: int = MAX_UPLOAD_DIMENSION) -> None`
  - `ImageValidationError(Exception)` (pt-BR)
  - `BodySizeLimitMiddleware` (ASGI) — 413 when `Content-Length` exceeds `MAX_BODY_BYTES`
  - `create_app(*, db_path: Path | None = None, gateway_client: GatewayClient | None = None, settings: Settings | None = None) -> FastAPI`
  - `get_repository(request) -> Repository` / `get_gateway_client(request) -> GatewayClient` (DI)
  - `app = create_app()`, `run()`
- **Dependencies**: `fastapi`, `starlette`, `PIL`, `src/core/config.py`, `src/core/secrets.py`, `src/db/repository.py`, `src/gateway/client.py`, `src/api/routes.py`.
- **Reuses**: 07's `MAX_UPLOAD_DIMENSION`, `get_db_path`, `Repository`; 03's `GatewayClient`.

### `src/core/secrets.py` addition — `keyring_backend_status()`

- **Purpose**: Report which secret backend is active (never a secret value), so `/health` can expose keyring readiness.
- **Location**: `src/core/secrets.py` (surgical addition)
- **Interfaces**: `keyring_backend_status() -> str` — `"keyring"` when `keyring.get_keyring()` succeeds, else `"env"` (catches `keyring.errors.NoKeyringError` and other keyring failures).
- **Dependencies**: `keyring`.
- **Reuses**: existing `keyring` import in `secrets.py`.

### `src/db/repository.py` addition — `check_database_ready()`

- **Purpose**: A lightweight synchronous-adjacent readiness probe so `/health` can report SQLite status.
- **Location**: `src/db/repository.py` (surgical addition)
- **Interfaces**: `async check_database_ready(path: Path | None = None) -> bool` — opens a short-lived `aiosqlite` connection to `path or get_db_path()`, runs `PRAGMA user_version`, returns `True`/`False`.
- **Dependencies**: `aiosqlite`, `get_db_path`.
- **Reuses**: `get_db_path` from the same module.

---

## Data Models

All models are Pydantic v2. User-facing strings (feedback, error `detail`) are pt-BR per `AGENTS.md`.

### `HealthResponse`

```python
class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    gateway_provider: str          # masked: provider name only, never a key
    keyring_backend: str           # "keyring" | "env"
    database: str                  # "ok" | "unavailable"
```

### `TranscriptionResponse`

```python
class TranscriptionResponse(BaseModel):
    transcription_id: int                       # student-answer document reference id (documents.id)
    linhas: list[TranscriptionLine]             # reused from 05-transcription
    total_linhas_validas: int
    observacoes_visuais: list[str]
```

### `EnunciadoRequest` (evaluate request — enunciado part)

```python
class EnunciadoRequest(BaseModel):
    source: Literal["text", "file", "embedded"]  # mirrors EnunciadoSource values
    text: str | None = None
    # "file" presence is validated at the endpoint (an UploadFile cannot live in a BaseModel);
    # @model_validator raises when TEXT has empty text.
```

### `QuestionEvaluationRequest` (validated inside the handler from Form/File fields)

```python
class QuestionEvaluationRequest(BaseModel):
    transcription_id: int
    linhas: list[TranscriptionLine]              # user-edited lines (JSON-encoded Form field)
    max_score: float                             # must be > 0
    enunciado: EnunciadoRequest
```

### `QuestionEvaluationResponse`

```python
class QuestionEvaluationResponse(BaseModel):
    record_id: int                               # grading_sessions.id
    result: GradingResult                        # reused from 06-evaluation
```

### `HistoryItem` / `HistoryRecord`

```python
class HistoryItem(BaseModel):                    # mirrors SessionSummary
    id: int
    created_at: str
    total_score: float

class HistoryRecord(BaseModel):                  # mirrors SessionRecord
    id: int
    created_at: str
    student_answer_doc_id: int | None
    answer_key_doc_id: int | None
    transcription: Transcription
    evaluation: GradingResult
```

### `ErrorResponse`

```python
class ErrorResponse(BaseModel):
    detail: str                                  # pt-BR
```

**Relationships**: `TranscriptionResponse` = `Transcription` + `transcription_id`; `QuestionEvaluationResponse` = `GradingResult` + `record_id`; `HistoryRecord` = `SessionRecord` (with Pydantic `Transcription`/`GradingResult` instead of the dataclasses). The multipart *wire* fields (`UploadFile`s, `linhas` as a JSON string) are bound by the handler and then validated by `QuestionEvaluationRequest`/`EnunciadoRequest`.

---

## Error Handling Strategy

| Error Scenario | Handling | User Impact (pt-BR `detail`) |
| --- | --- | --- |
| Body exceeds `MAX_BODY_BYTES` | `BodySizeLimitMiddleware` → 413 | "Arquivo muito grande." |
| Upload not a decodable image/PDF | `PdfRasterizationError` / Pillow open failure → 400 | "Documento inválido ou ilegível." |
| Decompression bomb / image over dimension cap | `validate_image_dimensions` → `ImageValidationError` → 400 | "Imagem excede o limite permitido." |
| `enunciado` neither provided nor embedded | handler validation → 400 | "Informe o enunciado ou marque-o como contido na resposta." |
| Answer key of unsupported type | handler validation → 400 | "Tipo de espelho de correção não suportado." |
| `transcription_id` not found | `get_document` miss → 404 | "Registro não encontrado." |
| `record_id` not found (history/export) | `get_session` miss → 404 | "Registro não encontrado." |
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
| `python-multipart` missing | `pyproject.toml` (01-platform) | `UploadFile`/`Form`/`File` fail at import/route time | Add `python-multipart` to the dependency list as part of this feature (flagged) |
| 03-gateway states "API does not touch `src/gateway`", but `transcribe()`/`grade_question()` require a `client: GatewayClient` | `src/pipeline/*`, `src/gateway/client.py` | Contradiction in the cross-feature contract | API constructs a `GatewayClient` (import for construction only) and passes it to the pipeline; it never calls `complete()` directly (flagged) |
| `transcription_id` has no dedicated table | `07` schema has only `transcription_cache`/`documents`/`grading_sessions` | The evaluate endpoint's `transcription_id` must map to an existing id | Chosen: `transcription_id` = `documents.id` (student-answer reference); evaluate re-loads the stored bytes to re-derive colour originals (flagged) |
| `save_document()` resolves `uploads` via module-level `get_uploads_dir()` | `src/db/storage.py` | API tests can't inject an uploads dir without monkeypatching | Integration tests monkeypatch `src.db.repository.get_data_dir` → `tmp_path` (redirects both DB and uploads); alternative (add `uploads_dir` param to `save_document`) flagged |
| `linhas` must round-trip as a Form field | multipart has no native list type | Awkward serialization + no automatic Pydantic binding | `linhas` sent as a JSON-encoded Form string, validated into `list[TranscriptionLine]` (flagged) |
| FastAPI cannot auto-bind multipart Form+File into one nested Pydantic model | FastAPI | The "request contract" is enforced inside the handler, not by FastAPI's body binding | Pydantic models validate post-bind; documented as the wire-vs-contract split (flagged) |
| `observacoes_visuais` / `total_linhas_validas` lost when the user edits `linhas` | evaluate request carries only `linhas` | Edited transcription loses the OCR-era visual notes | Recompute `total_linhas_validas` locally via `compute_total_linhas_validas`, `observacoes_visuais=[]` (flagged) |

---

## Tech Decisions (only non-obvious ones)

| Decision | Choice | Rationale |
| --- | --- | --- |
| Upload encoding | multipart/form-data + `UploadFile` | Idiomatic FastAPI upload; matches the spec's "upload" wording |
| Loopback binding | `HOST`/`PORT` constants in `main.py`; `app` singleton; CLI (`01-platform`) launches `uvicorn src.api.main:app` | Single source of truth; the CLI already owns subprocess launch |
| Repository/DI | lazy async-singleton dependencies (`get_repository`, `get_gateway_client`) on `app.state` | No lifespan ceremony; `TestClient` works without a context manager; per-app single writer |
| OCR cache key | `cache_key_for(sha256(enhanced png), ocr_model, preprocessor_version)` | Reuse 07's pure helper; cache hit skips Stage 1 |
| `transcription_id` | = `documents.id` (student-answer reference) | Only existing id the evaluate endpoint can reload images from |
| Timeout | `REQUEST_TIMEOUT_SECONDS = 300.0` module constant; `asyncio.wait_for` around pipeline calls → 504 | Matches "blocking sync POST with an explicit timeout"; non-spec-fixed default (flagged for config-driven) |
| Health masking | `gateway_provider` returns the provider name only; no secret-bearing field exists | AGENTS.md: never return raw keys |
| Decompression guard | set `Image.MAX_IMAGE_PIXELS`; `validate_image_dimensions` checks a dimension cap (reuse 07's `MAX_UPLOAD_DIMENSION`) | Defense-in-depth with 07's `save_document` cap |

> **Project-level decisions:** none new — this feature conforms to AD-001 (modular specs), AD-002 (loopback HTTP boundary), AD-003 (answer key as rasterized images, never OCR'd). Feature-local decisions stay in this table.

---

## Open Decisions (surface before Execute — do not silently resolve)

1. **`transcription_id` semantics.** Chosen: the student-answer `documents.id` returned by `transcribe`; `evaluate` reloads the bytes to re-derive colour originals. Alternative: add a `transcriptions` table to 07 so an id points at a transcription row. Confirm.
2. **`python-multipart` dependency.** Must be added to `pyproject.toml` (cross-feature change to 01-platform). Confirm the addition (or switch to JSON+base64, approach B).
3. **Enunciado encoding.** Chosen: `enunciado_source` Form field (`text`|`file`|`embedded`) + optional `enunciado_text` Form + optional `enunciado_file` UploadFile, validated by `EnunciadoRequest`. Confirm the three-mode shape.
4. **Answer-key upload.** Chosen: a separate optional `answer_key_file` UploadFile in the same multipart request (not JSON). Confirm.
5. **`linhas` wire format.** Chosen: a JSON-encoded string in a Form field, parsed to `list[TranscriptionLine]`. Alternative: full JSON body with base64 documents. Confirm.
6. **Loopback enforcement location.** Chosen: `main.py` `HOST`/`PORT` constants + `run()`; the CLI keeps launching `uvicorn src.api.main:app`. Whether the CLI passes `--host 127.0.0.1 --port 8000` explicitly vs relying on uvicorn defaults is a 01-platform concern. Confirm.
7. **Health helper additions.** `keyring_backend_status()` in `src/core/secrets.py` and `check_database_ready()` in `src/db/repository.py` are surgical cross-feature additions. Confirm (or have health inspect keyring/aiosqlite inline).
8. **`observacoes_visuais` on edited transcription.** Chosen: recompute `total_linhas_validas`, set `observacoes_visuais=[]`. Confirm dropping visual notes on edit.
9. **Request timeout value & configurability.** Chosen: `REQUEST_TIMEOUT_SECONDS = 300.0` constant (not a `Settings` field). Confirm the value and whether it should be config-driven.
10. **Dimension/bomb vs body-size status codes.** Chosen: body size → 413; dimension cap / decompression bomb / invalid upload → 400. Confirm the split.
