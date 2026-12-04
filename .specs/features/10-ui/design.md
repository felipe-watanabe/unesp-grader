# Streamlit Thin Client Design

**Spec**: `.specs/features/10-ui/spec.md`
**Status**: Draft

---

## Architecture Overview

`src/ui/` is a **thin HTTP client**: a single Streamlit script (`app.py`) that drives the **multi-document, per-question** grading flow by calling the FastAPI backend over `httpx`. It never imports a backend package. All backend interaction is encapsulated in a small, testable `ApiClient` wrapper (`api_client.py`) whose return types are UI-local dataclasses (`models.py`) that mirror the `09-api` wire contract **by value, not by import**.

The updated flow (AD-004) is multi-document and per-question, so the client wraps three documents (response, statement, answer key), each uploaded as one or more PDF/image files and transcribed through the same endpoint with a distinct `document_type`; the statement transcription additionally yields detected questions; evaluation submits a list of confirmed questions with per-question `max_score` and the user-edited transcriptions.

The two hard invariants the design must satisfy:

1. **Loopback HTTP only** (`UI-01`): the client talks to `API_BASE_URL` (default `http://127.0.0.1:8000/api/v1`) and nowhere else.
2. **Import boundary** (`UI-09`): no module under `src/ui/` imports `src.core`, `src.gateway`, `src.vision`, `src.pipeline`, `src.db`, `src.export`, `src.api`, or `src.cli` — enforced by an architectural test that walks `src/ui/` with `ast` (no runtime import, so `app.py` is never executed).

```mermaid
graph TD
    U[Usuário] --> APP["src/ui/app.py<br/>Streamlit 127.0.0.1:8501"]
    APP --> C["src/ui/api_client.py<br/>ApiClient (httpx.Client)"]
    APP --> M["src/ui/models.py<br/>dataclasses (wire mirror)"]
    C --> M
    C -->|httpx HTTP| H["GET /api/v1/health"]
    C -->|multipart files + document_type| TR["POST /api/v1/transcribe<br/>(response | statement | answer_key)"]
    C -->|JSON EvaluationRequest| EV["POST /api/v1/evaluate"]
    C -->|HTTP| HY["GET /api/v1/history, /history/{id}"]
    C -->|HTTP| EX["GET /api/v1/history/{id}/export?format=pdf|md"]
    H --> API["FastAPI 127.0.0.1:8000"]
    TR --> API
    EV --> API
    HY --> API
    EX --> API
```

There is intentionally **no edge** from `app.py`/`api_client.py`/`models.py` to any backend package. `app.py` is launched by the CLI (`01-platform`) as a subprocess (`streamlit run src/ui/app.py`), never imported by the backend.

### Question-grading flow (UI-01..08, UI-11)

1. **Sidebar**: health badge (`GET /health`), mode selector (only **Questão Dissertativa**; **Redação UNESP** is disabled — UI-10 deferred), history selector (UI-11).
2. **Response**: multi-file uploader (PDF/image) → **Transcrever** → `POST /transcribe` (`document_type="response"`) → editable line-by-line transcription (`st.data_editor`) + the "enunciado já está na resposta" (embedded) checkbox (UI-03).
3. **Statement** (three modes): a text box, a multi-file uploader (`document_type="statement"` → detected questions), or "embedded in the response". When the statement is a file, its `questions` populate a **confirmation checklist** (UI-04).
4. **Answer key**: optional multi-file uploader → **Transcrever** → `POST /transcribe` (`document_type="answer_key"`) → editable transcription rendered **alongside** the response transcription (UI-05).
5. **Per-question `max_score`**: a `st.number_input` per confirmed question (UI-06).
6. **Avaliar** → filter empty edited lines → `POST /evaluate` (JSON `EvaluationRequest`) → per-question step-by-step feedback, partial credit, and score; when `key_source == "ai_derived"` the AI-derived answer is shown per question (UI-07).
7. **Baixar relatório** → `GET /history/{record_id}/export?format=pdf|md` via `st.download_button` (UI-08).

---

## Approach Exploration

Two non-trivial choices were explored before committing.

### A — How to make the `httpx` client wrapper testable

| Approach | Shape | Trade-off | Verdict |
| --- | --- | --- | --- |
| A1 — transport injection | `ApiClient(base_url=None, *, transport=None)`; `httpx.Client` built with an injectable `httpx.MockTransport` in tests | Real request construction is asserted (method, path, multipart fields, JSON body, query params) with zero network; no monkeypatching of private internals | **Chosen** |
| A2 — monkeypatch `httpx.Client.request` | Patch the class method in tests | Brittle (couples to implementation), still exercises the real `httpx.Client` plumbing | Rejected |
| A3 — live integration against the API | Spin up `create_app()` and hit it | Crosses the loopback boundary into `09-api`; makes UI tests depend on the whole backend stack | Rejected (unit only; the UI's contract is the HTTP *request*, not the backend) |

`ApiClient` uses a **sync** `httpx.Client` (Streamlit scripts run synchronously) and is cached with `@st.cache_resource` so one pooled client lives across reruns. The `evaluate` request is a JSON body (`json=request.to_dict()`), which `httpx.MockTransport` asserts cleanly via `json.loads(request.content)`; the `transcribe` request is multipart (`files=[("files", (name, bytes, mime)), ...]` + `data={"document_type": ...}`), asserted on the request path and the presence of the `files`/`document_type` form parts.

### B — How the import-boundary test walks `src/ui/`

| Approach | Shape | Trade-off | Verdict |
| --- | --- | --- | --- |
| B1 — static `ast` walk | Parse each `.py` under `src/ui/`; collect `Import`/`ImportFrom`; assert none name a backend package | No runtime import → `app.py` is never executed (avoids pulling in Streamlit); deterministic; fast | **Chosen** |
| B2 — runtime module introspection | `importlib`-import each module and inspect `sys.modules`/`__dict__` | Executes `app.py` (Streamlit side effects), slower, order-dependent | Rejected |

The test (B1) asserts: (a) the expected modules exist (`__init__.py`, `app.py`, `api_client.py`, `models.py`), and (b) no `Import`/`ImportFrom` anywhere under `src/ui/` names `src.core`, `src.gateway`, `src.vision`, `src.pipeline`, `src.db`, `src.export`, `src.api`, or `src.cli` (the eight-package superset from UI-09, which extends `AGENTS.md`'s six with `src.api`/`src.cli`). Intra-package imports (`src.ui.models`, `src.ui.api_client`) and stdlib/third-party imports (`httpx`, `streamlit`, `dataclasses`, `os`, `json`) are allowed.

---

## Code Reuse Analysis

### Existing Components to Leverage

The UI **cannot import** backend code, so "reuse" is by *contract reference*, not import.

| Component | Location | How to Use |
| --- | --- | --- |
| REST wire contract | `.specs/features/09-api/design.md` / `spec.md` | Reference-only: endpoint paths, multipart field names, request/response JSON shapes — mirrored by `models.py` dataclasses |
| `Transcription` / `TranscriptionLine` shapes | `.specs/features/05-transcription` | Reference-only: `linhas` (`numero`/`texto`) + `total_linhas_validas` + `observacoes_visuais`, mirrored as `Line`/`Transcription` |
| `Question` shape | `.specs/features/05-transcription` `questions.py` | Reference-only: `label` + `texto`, mirrored as `DetectedQuestion` |
| `StepFeedback` / `QuestionResult` / `EvaluationResult` / `KeySource` shapes | `.specs/features/06-evaluation` | Reference-only: per-question results + totals; `key_source ∈ {"uploaded", "ai_derived"}` |
| `API_BASE_URL` setting | `.specs/features/02-core` `Settings` | Read **via `os.environ`**, not `src.core` (which is import-forbidden); default `http://127.0.0.1:8000/api/v1` |
| Streamlit loopback config | `.streamlit/config.toml` (01-platform) | Already binds `127.0.0.1` + headless + telemetry-off; `app.py` runs under it |
| CLI launch | `src/cli.py` (01-platform) | Already launches `streamlit run src/ui/app.py` as a subprocess — no UI change |

### Integration Points

| System | Integration Method |
| --- | --- |
| `09-api` backend | `ApiClient` over `httpx` to `API_BASE_URL` (the only integration point) |
| `01-platform` CLI | Consumes `app.py` as a subprocess target; no code coupling |
| Streamlit runtime | `app.py` is the entry script; `st.session_state` holds in-memory flow state |

---

## Components

### `src/ui/models.py` — UI-local wire-mirror dataclasses

- **Purpose**: Pure-Python `@dataclass(frozen=True)` dataclasses mirroring the `09-api` wire JSON, each with a `from_dict` constructor (response parsing) and a `to_dict` method (request serialization via `dataclasses.asdict`). They keep `src/ui/` self-contained (no backend import) and give `mypy` a typed surface.
- **Location**: `src/ui/models.py`
- **Interfaces**: the dataclasses in **Data Models** below; `from_dict` is a strict classmethod (raises `KeyError` on a missing required field, so contract drift fails loudly); `to_dict` returns `dataclasses.asdict(self)`.
- **Dependencies**: `dataclasses`, `typing` (stdlib only).
- **Reuses**: none (new; mirrors the `09-api` contract by value).

### `src/ui/api_client.py` — `ApiClient` HTTP wrapper

- **Purpose**: The only module that touches `httpx`. Builds requests, parses responses into `models`, and raises a pt-BR `ApiError` on any failure (backend error, validation, or unreachable host).
- **Location**: `src/ui/api_client.py`
- **Interfaces**:
  - `DEFAULT_API_BASE_URL = "http://127.0.0.1:8000/api/v1"`
  - `UNREACHABLE_MESSAGE`, `GENERIC_ERROR_MESSAGE` — pt-BR module constants
  - `class ApiError(Exception)` — `message: str` (pt-BR)
  - `FilePayload = tuple[str, bytes, str]` — `(filename, content, mime_type)`
  - `class ApiClient`
    - `__init__(self, base_url: str | None = None, *, transport: httpx.BaseTransport | None = None, timeout: float = 320.0)`
    - `close() -> None`
    - `health() -> HealthInfo`
    - `transcribe(*, document_type: str, files: list[FilePayload]) -> TranscriptionResponse`
    - `evaluate(request: EvaluationRequest) -> EvaluationResponse`
    - `list_history() -> list[HistoryItem]`
    - `get_history(record_id: int) -> HistoryRecord`
    - `export_report(record_id: int, fmt: str) -> Export` (content bytes, media type, filename)
  - Pure helper (unit-tested): `filter_empty_lines(lines: list[Line]) -> list[Line]`.
- **Dependencies**: `httpx`, `os`, `json`, `src/ui/models.py`.
- **Reuses**: none from backend (forbidden).

### `src/ui/app.py` — Streamlit thin client

- **Purpose**: Declarative widget glue: layout, session state, and the multi-document question-grading flow; every label/heading/error in pt-BR.
- **Location**: `src/ui/app.py`
- **Interfaces**: none (script; no importable functions by contract).
- **Dependencies**: `streamlit`, `src/ui/api_client.py`, `src/ui/models.py`.
- **Reuses**: `@st.cache_resource` for the `ApiClient`; `st.session_state` for flow state; `st.data_editor` for editable transcriptions; `st.file_uploader(accept_multiple_files=True)` for multi-file uploads.

---

## Data Models

All are `@dataclass(frozen=True)` with a `from_dict` classmethod and a `to_dict` method (`dataclasses.asdict(self)`). They mirror the `09-api` JSON **exactly** (field-for-field, including the pt-BR identifiers `linhas`/`numero`/`texto`/`total_linhas_validas`/`observacoes_visuais` that `05-transcription` already fixed in the wire contract) so the UI and API cannot drift. All other identifiers (class names, methods, module names) are English.

```python
# ---------- response-only (from_dict) ----------
@dataclass(frozen=True)
class HealthInfo:
    status: str              # "ok" | "degraded"
    gateway_provider: str    # masked provider name
    keyring_backend: str     # "keyring" | "env"
    database: str            # "ok" | "unavailable"

@dataclass(frozen=True)
class DetectedQuestion:      # mirrors 05 Question
    label: str
    texto: str

@dataclass(frozen=True)
class TranscriptionResponse: # mirrors 09 TranscriptionResponse
    document_id: int
    document_type: str       # "response" | "statement" | "answer_key"
    transcription: "Transcription"
    questions: list[DetectedQuestion] | None = None

@dataclass(frozen=True)
class Step:                  # mirrors 06 StepFeedback
    step: int
    title: str
    maximum_points: float
    awarded_points: float
    rationale: str

@dataclass(frozen=True)
class QuestionResult:        # mirrors 06 QuestionResult
    label: str
    key_source: str          # "uploaded" | "ai_derived"
    derived_answer: str | None = None
    score: float
    max_score: float
    steps: list[Step]
    feedback: str

@dataclass(frozen=True)
class EvaluationResult:      # mirrors 06 EvaluationResult
    questions: list[QuestionResult]
    total_score: float
    total_max_score: float

@dataclass(frozen=True)
class EvaluationResponse:    # mirrors 09 EvaluationResponse
    record_id: int
    result: EvaluationResult

@dataclass(frozen=True)
class FileReference:
    position: int
    original_filename: str

@dataclass(frozen=True)
class DocumentReference:
    id: int
    kind: str                # "response" | "statement" | "answer_key"
    files: list[FileReference]

@dataclass(frozen=True)
class HistoryItem:           # mirrors 09 HistoryItem
    id: int
    created_at: str
    total_score: float

@dataclass(frozen=True)
class HistoryQuestion:       # mirrors 09 HistoryQuestion
    label: str
    text: str
    response_section: str
    answer_key_section: str | None

@dataclass(frozen=True)
class HistoryRecord:         # mirrors 09 HistoryRecord
    id: int
    created_at: str
    response_document: DocumentReference | None
    statement_document: DocumentReference | None
    answer_key_document: DocumentReference | None
    questions: list[HistoryQuestion]
    results: list[QuestionResult]

# ---------- shared (from_dict + to_dict) ----------
@dataclass(frozen=True)
class Line:                  # mirrors 05 TranscriptionLine
    numero: int
    texto: str

@dataclass(frozen=True)
class Transcription:         # mirrors 05 Transcription
    linhas: list[Line]
    total_linhas_validas: int
    observacoes_visuais: list[str]

# ---------- request-only (to_dict) ----------
@dataclass(frozen=True)
class ConfirmedQuestion:     # mirrors 09 ConfirmedQuestion
    label: str
    statement: str
    max_score: float

@dataclass(frozen=True)
class EvaluationRequest:     # mirrors 09 EvaluationRequest
    response_document_id: int
    statement_document_id: int | None
    answer_key_document_id: int | None
    response_transcription: Transcription
    answer_key_transcription: Transcription | None
    questions: list[ConfirmedQuestion]

# ---------- local (no dict methods) ----------
@dataclass(frozen=True)
class Export:
    content: bytes
    media_type: str
    filename: str
```

**Relationships**: `TranscriptionResponse` = `Transcription` + `document_id` + `document_type` + optional `questions`; `EvaluationResponse` = `EvaluationResult` + `record_id`; `HistoryRecord` mirrors `SessionRecord` (document refs + matched `HistoryQuestion`s + per-question `QuestionResult`s). `key_source` values are the strings `"uploaded"`/`"ai_derived"` (module constants `UPLOADED`/`AI_DERIVED`), matching the backend `KeySource` enum serialization.

---

## Error Handling Strategy

Every failure surfaces as a pt-BR `ApiError`; `app.py` renders `st.error(err.message)` — never a traceback.

| Error Scenario | Handling | User Impact (pt-BR) |
| --- | --- | --- |
| Backend unreachable (`httpx.ConnectError`) | `ApiClient` catches and raises `ApiError(UNREACHABLE_MESSAGE)` | "Não foi possível conectar ao servidor. Verifique se o aplicativo está em execução." |
| Non-2xx response with `ErrorResponse.detail` | `ApiError(detail)` — backend pt-BR `detail` surfaced verbatim | Backend's own pt-BR message |
| Non-2xx without a JSON `detail` | `ApiError(GENERIC_ERROR_MESSAGE)` | "Ocorreu um erro inesperado." |
| Edited line empty | `filter_empty_lines` drops it from `linhas` before submission (edge case) | Line silently excluded (matches spec) |
| `format` invalid on export | Backend 400 → `ApiError(detail)` | "Formato inválido. Use 'pdf' ou 'md'." |

---

## Risks & Concerns

| Concern | Location | Impact | Mitigation |
| --- | --- | --- | --- |
| Default `httpx` timeout is 5 s, but Stage 2 can take up to 300 s | `api_client.py` | Long evaluations would time out and surface a spurious error | `ApiClient` sets `timeout=320.0` by default (API's 300 s + margin), overridable |
| `app.py` must not be importable in tests | `src/ui/app.py` | Importing it executes Streamlit code | Import-boundary test uses `ast`, never imports `app.py` |
| Wire contract drift (field renames) | `models.py` mirrors `09-api` | A renamed field breaks parsing silently | `from_dict` is strict (`KeyError` on missing field); field names kept 1:1 with `09-api/design.md` |
| pt-BR identifiers in the mirror dataclasses (`numero`/`texto`/`linhas`/`total_linhas_validas`/`observacoes_visuais`) | `models.py` | Appears to violate AGENTS.md's "English identifiers" mandate | These are the wire-contract field names fixed by `05-transcription`; renaming would break 1:1 mirroring. All *other* identifiers are English. |
| Embedded-statement question detection is not a first-class API path | `src/ui/app.py`, `09-api` | The transcribe endpoint detects questions only for `document_type="statement"` | See Open Decisions #3: the MVP re-transcribes the response files as `statement` (OCR-cache-cheap) to obtain the checklist |
| `total_linhas_validas` semantics after line edits | `models.py`, `app.py` | Dropping empty lines without recomputing the total is semantically stale (the UI cannot recompute rasura/ilegível validity) | Pass through unchanged, per `09-api` Open Decision #7 (no recompute); only essay grading consumes it, and essay is deferred |

---

## Tech Decisions (only non-obvious ones)

| Decision | Choice | Rationale |
| --- | --- | --- |
| HTTP client | sync `httpx.Client` with `transport` injection | Streamlit is sync; `MockTransport` enables no-network unit tests |
| Client lifecycle | `@st.cache_resource` in `app.py` | One pooled `httpx.Client` across Streamlit reruns |
| `API_BASE_URL` resolution | `os.environ["API_BASE_URL"]` with `DEFAULT_API_BASE_URL` fallback | `src/core` is import-forbidden; env read avoids pydantic-settings |
| Request serialization | `to_dict()` = `dataclasses.asdict`; `evaluate` posts `json=request.to_dict()` | Field names match the `09-api` Pydantic models 1:1, so `asdict` yields the exact JSON |
| Multi-file transcribe | `files=[("files", (name, content, mime)), ...]` + `data={"document_type": ...}` | Matches `09-api`'s `files: list[UploadFile]` + `document_type: Form[str]` |
| Editable transcription widget | `st.data_editor` over `{numero, texto}` (read-only `numero`) | Idiomatic Streamlit; line-by-line edit before grade, for response and answer key alike |
| Statement input widget | radio (Texto / Arquivo / Já está na resposta) + conditional input | Three-mode contract (UI-03); file mode populates the UI-04 checklist |
| Question confirmation | one `st.checkbox` + one `st.number_input` (`max_score`) per detected question | Checklist (UI-04) + per-question `max_score` (UI-06) in one loop |
| Export format UI | one `st.download_button` per format (PDF, Markdown) | Simplest; each hits the export endpoint |
| pt-BR enforcement | strings inline in `app.py` (declarative); `ApiError` messages unit-tested pt-BR | Widget glue has no test; client errors are testable |

> **Project-level decisions:** none new — this feature conforms to AD-001 (modular spec), AD-002 (loopback HTTP boundary), AD-004 (answer key transcribed + editable; per-question grading). The import-boundary test is the executable form of AD-002's `src/ui/` clause (extended to `src.api`/`src.cli` per UI-09).

---

## Open Decisions (surface before Execute — do not silently resolve)

1. **`document_type` + multi-file transcribe field names.** Chosen: `files=[("files", (name, bytes, mime)), ...]` (repeated `files` parts) + `data={"document_type": "response"|"statement"|"answer_key"}`. **Confirm the multipart field names against `09-api` (`files` list + `document_type` Form).**
2. **Client timeout value.** `320.0` s default (API `REQUEST_TIMEOUT_SECONDS` is 300 s). **Confirm the value / whether it should be `None` (no client timeout).**
3. **Embedded statement (`Já está na resposta`) → question detection.** The API detects questions only when `document_type="statement"`. Chosen MVP mapping: when the user marks the statement as embedded, the UI re-transcribes the response files as `document_type="statement"` (content-hash OCR cache makes the second pass cheap) to obtain the checklist, and sets `statement_document_id` to that document. **Confirm this double-transcribe, or whether the API should gain a `detect_questions` flag on `response` / a standalone detect endpoint (cross-feature change).**
4. **Text-statement → questions.** A typed statement yields no OCR detection. Chosen: one `ConfirmedQuestion(label="1", statement=<typed text>, max_score=…)`; `statement_document_id=None`. **Confirm single-question mapping (vs. requiring the user to type N questions).**
5. **Edited-transcription `total_linhas_validas`.** Chosen: pass through unchanged (no recompute), consistent with `09-api` Open Decision #7. **Confirm no client-side recompute after dropping empty lines.**
6. **Question-statement editability.** Chosen: the checklist displays the detected `Question.texto` read-only; the user only toggles inclusion + `max_score` (no statement-text editing). **Confirm whether `statement` should be editable before submit.**
7. **Export affordance.** Two `st.download_button`s (PDF + Markdown) vs a format selector + one button. **Confirm.**
8. **pt-BR "no English" enforcement.** Verifier-level check (spec Success Criterion) vs an automated test. **Confirm it stays a Verifier concern (widget glue is `Tests: none`).**
