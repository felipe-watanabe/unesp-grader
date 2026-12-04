# Streamlit Thin Client Design

**Spec**: `.specs/features/10-ui/spec.md`
**Status**: Draft

---

## Architecture Overview

`src/ui/` is a **thin HTTP client**: a single Streamlit script (`app.py`) that drives the question-grading flow by calling the FastAPI backend over `httpx`. It never imports a backend package. All backend interaction is encapsulated in a small, testable `ApiClient` wrapper (`api_client.py`) whose return types are UI-local dataclasses (`models.py`) that mirror the `09-api` wire contract by value, not by import.

The two hard invariants the design must satisfy:

1. **Loopback HTTP only** (`UI-01`): the client talks to `API_BASE_URL` (default `http://127.0.0.1:8000/api/v1`) and nowhere else.
2. **Import boundary** (`UI-08`): no module under `src/ui/` imports `src.core`, `src.gateway`, `src.vision`, `src.pipeline`, `src.db`, `src.export`, `src.api`, or `src.cli` — enforced by an architectural test that walks `src/ui/` with `ast` (no runtime import, so `app.py` is never executed).

```mermaid
graph TD
    U[Usuário] --> APP["src/ui/app.py<br/>Streamlit 127.0.0.1:8501"]
    APP --> C["src/ui/api_client.py<br/>ApiClient (httpx.Client)"]
    APP --> M["src/ui/models.py<br/>dataclasses (wire mirror)"]
    C --> M
    C -->|httpx HTTP| H["GET /api/v1/health"]
    C -->|multipart| TR["POST /api/v1/transcribe"]
    C -->|multipart| EV["POST /api/v1/evaluate/question"]
    C -->|HTTP| HY["GET /api/v1/history, /history/{id}"]
    C -->|HTTP| EX["GET /api/v1/history/{id}/export"]
    H --> API["FastAPI 127.0.0.1:8000"]
    TR --> API
    EV --> API
    HY --> API
    EX --> API
```

There is intentionally **no edge** from `app.py`/`api_client.py`/`models.py` to any backend package. `app.py` is launched by the CLI (`01-platform`) as a subprocess (`streamlit run src/ui/app.py`), never imported by the backend.

### Question-grading flow (UI-01..07)

1. Sidebar: health badge (`GET /health`), mode selector (only **Questão Dissertativa**; **Redação UNESP** is deferred — UI-09), history selector (UI-10). Model overrides are deferred (UI-11).
2. Upload the student answer (PDF/image) → **Transcrever** → `POST /transcribe` → editable line-by-line transcription (`st.data_editor`) + the enunciado's "already in the document" option (UI-03).
3. Provide the enunciado (text | PDF/image | embedded), the **maximum point value** (`max_score`), and the optional answer key (PDF/image) (UI-04).
4. **Avaliar** → filter empty edited lines, `POST /evaluate/question` → step-by-step feedback, partial credit, score, and — when `key_source == ai_derived` — the AI-derived answer (UI-05, UI-06).
5. **Baixar relatório** → `GET /history/{record_id}/export?format=pdf|md` via `st.download_button` (UI-07).

---

## Approach Exploration

Two non-trivial choices were explored before committing.

### A — How to make the `httpx` client wrapper testable

| Approach | Shape | Trade-off | Verdict |
| --- | --- | --- | --- |
| A1 — transport injection | `ApiClient(base_url=None, *, transport=None)`; `httpx.Client` built with an injectable `httpx.MockTransport` in tests | Real request construction is asserted (method, path, multipart fields, params) with zero network; no monkeypatching of private internals | **Chosen** |
| A2 — monkeypatch `httpx.Client.request` | Patch the class method in tests | Brittle (couples to implementation), still exercises the real `httpx.Client` plumbing | Rejected |
| A3 — live integration against the API | Spin up `create_app()` and hit it | Crosses the loopback boundary into `09-api`; makes UI tests depend on the whole backend stack | Rejected (unit only; the UI's contract is the HTTP *request*, not the backend) |

`ApiClient` uses a **sync** `httpx.Client` (Streamlit scripts run synchronously) and is cached with `@st.cache_resource` so one pooled client lives across reruns.

### B — How the import-boundary test walks `src/ui/`

| Approach | Shape | Trade-off | Verdict |
| --- | --- | --- | --- |
| B1 — static `ast` walk | Parse each `.py` under `src/ui/`; collect `Import`/`ImportFrom`; assert none name a backend package | No runtime import → `app.py` is never executed (avoids pulling in Streamlit); deterministic; fast | **Chosen** |
| B2 — runtime module introspection | `importlib`-import each module and inspect `sys.modules`/`__dict__` | Executes `app.py` (Streamlit side effects), slower, order-dependent | Rejected |

The test (B1) asserts: (a) the expected modules exist (`app.py`, `api_client.py`, `models.py`, `__init__.py`), and (b) no `Import`/`ImportFrom` anywhere under `src/ui/` names `src.core`, `src.gateway`, `src.vision`, `src.pipeline`, `src.db`, `src.export`, `src.api`, or `src.cli`.

---

## Code Reuse Analysis

### Existing Components to Leverage

The UI **cannot import** backend code, so "reuse" is by *contract reference*, not import.

| Component | Location | How to Use |
| --- | --- | --- |
| REST wire contract | `.specs/features/09-api/design.md` / `spec.md` | Reference-only: endpoint paths, multipart field names, response JSON shapes — mirrored by `models.py` dataclasses |
| `TranscriptionLine`/`Transcription`/`GradingResult` shapes | `.specs/features/05-transcription` + `06-evaluation` | Reference-only: the UI mirrors them as `Line`/`Transcription`/`GradingResult` dataclasses (never imported) |
| `API_BASE_URL` setting | `.specs/features/02-core` `Settings` | Read **via `os.environ`**, not `src.core` (which is import-forbidden); default `http://127.0.0.1:8000/api/v1` |
| Streamlit loopback config | `.streamlit/config.toml` (01-platform T4) | Already binds `127.0.0.1` + headless + telemetry-off; `app.py` runs under it |
| CLI launch | `src/cli.py` (01-platform) | Already launches `streamlit run src/ui/app.py` as a subprocess — no UI change |

### Integration Points

| System | Integration Method |
| --- | --- |
| `09-api` backend | `ApiClient` over `httpx` to `API_BASE_URL` (the only integration point) |
| `01-platform` CLI | Consumes `app.py` as a subprocess target; no code coupling |
| Streamlit runtime | `app.py` is the entry script; `st.session_state` holds in-memory flow state |

---

## Components

### `src/ui/models.py` — UI-local response dataclasses

- **Purpose**: Pure-Python dataclasses mirroring the `09-api` wire JSON, each with a `from_dict` constructor. They keep `src/ui/` self-contained (no backend import) and give `mypy` a typed surface.
- **Location**: `src/ui/models.py`
- **Interfaces**: the dataclasses in **Data Models** below, each with `@classmethod from_dict(cls, data: dict) -> Self`.
- **Dependencies**: `dataclasses`, `typing` (stdlib only).
- **Reuses**: none (new; mirrors the `09-api` contract by value).

### `src/ui/api_client.py` — `ApiClient` HTTP wrapper

- **Purpose**: The only module that touches `httpx`. Builds requests, parses responses into `models`, and raises a pt-BR `ApiError` on any failure (backend error, validation, or unreachable host).
- **Location**: `src/ui/api_client.py`
- **Interfaces**:
  - `DEFAULT_API_BASE_URL = "http://127.0.0.1:8000/api/v1"`
  - `class ApiError(Exception)` — `message: str` (pt-BR).
  - `class ApiClient`
    - `__init__(self, base_url: str | None = None, *, transport: httpx.BaseTransport | None = None, timeout: float = 320.0)`
    - `close() -> None`
    - `health() -> HealthInfo`
    - `transcribe(content: bytes, filename: str, mime_type: str) -> TranscriptionResponse`
    - `evaluate_question(*, transcription_id: int, linhas: list[Line], max_score: float, enunciado_source: str, enunciado_text: str | None, enunciado_file: FilePayload | None, answer_key_file: FilePayload | None) -> EvaluationResponse`
    - `list_history() -> list[HistoryItem]`
    - `get_history(record_id: int) -> HistoryRecord`
    - `export_report(record_id: int, fmt: str) -> Export` (content bytes, media type, filename)
  - Pure helpers (unit-tested): `lines_to_json(linhas) -> str`, `filter_empty_lines(linhas) -> list[Line]`.
- **Dependencies**: `httpx`, `os`, `json`, `src/ui/models.py`.
- **Reuses**: none from backend (forbidden).

### `src/ui/app.py` — Streamlit thin client

- **Purpose**: Declarative widget glue: layout, session state, and the question-grading flow; every label/heading/error in pt-BR.
- **Location**: `src/ui/app.py`
- **Interfaces**: none (script; no importable functions by contract).
- **Dependencies**: `streamlit`, `src/ui/api_client.py`, `src/ui/models.py`.
- **Reuses**: `@st.cache_resource` for the `ApiClient`; `st.session_state` for flow state.

---

## Data Models

All are `@dataclass(frozen=True)` with a `from_dict` classmethod. They mirror the `09-api` JSON **exactly** (field-for-field) so the UI and API cannot drift.

```python
@dataclass(frozen=True)
class HealthInfo:
    status: str            # "ok" | "degraded"
    gateway_provider: str
    keyring_backend: str   # "keyring" | "env"
    database: str          # "ok" | "unavailable"

@dataclass(frozen=True)
class Line:
    numero: int
    texto: str

@dataclass(frozen=True)
class Transcription:                     # mirrors 05-transcription core
    linhas: list[Line]
    total_linhas_validas: int
    observacoes_visuais: list[str]

@dataclass(frozen=True)
class TranscriptionResponse:             # mirrors 09-api TranscriptionResponse
    transcription_id: int
    linhas: list[Line]
    total_linhas_validas: int
    observacoes_visuais: list[str]

@dataclass(frozen=True)
class Step:                              # mirrors StepFeedback
    step: int
    title: str
    maximum_points: float
    awarded_points: float
    rationale: str

@dataclass(frozen=True)
class GradingResult:                     # mirrors 06-evaluation GradingResult
    key_source: str                      # "uploaded" | "ai_derived"
    derived_answer: str | None
    total_score: float
    maximum_score: float
    steps: list[Step]
    feedback: str

@dataclass(frozen=True)
class EvaluationResponse:                # mirrors QuestionEvaluationResponse
    record_id: int
    result: GradingResult

@dataclass(frozen=True)
class HistoryItem:                       # mirrors HistoryItem
    id: int
    created_at: str
    total_score: float

@dataclass(frozen=True)
class HistoryRecord:                     # mirrors HistoryRecord
    id: int
    created_at: str
    student_answer_doc_id: int | None
    answer_key_doc_id: int | None
    transcription: Transcription
    evaluation: GradingResult
```

**Relationships**: `TranscriptionResponse` = `Transcription` + `transcription_id`; `EvaluationResponse` = `GradingResult` + `record_id`; `HistoryRecord.transcription` is the core `Transcription` (no `transcription_id`). `FilePayload` is a `tuple[str, bytes, str]` alias (`(filename, content, mime_type)`) used for multipart uploads.

---

## Error Handling Strategy

Every failure surfaces as a pt-BR `ApiError`; `app.py` renders `st.error(err.message)` — never a traceback.

| Error Scenario | Handling | User Impact (pt-BR) |
| --- | --- | --- |
| Backend unreachable (`httpx.ConnectError`) | `ApiClient` catches and raises `ApiError(UNREACHABLE_MESSAGE)` | "Não foi possível conectar ao servidor. Verifique se o aplicativo está em execução." |
| Non-2xx response with `ErrorResponse.detail` | `ApiError(detail)` — backend pt-BR `detail` surfaced verbatim | Backend's own pt-BR message |
| Non-2xx without a JSON `detail` | `ApiError(GENERIC_ERROR_MESSAGE)` | "Ocorreu um erro inesperado." |
| Edited line empty | `filter_empty_lines` drops it before submission (edge case) | Line silently excluded (matches spec) |
| `format` invalid on export | Backend 400 → `ApiError(detail)` | "Formato inválido. Use 'pdf' ou 'md'." |

---

## Risks & Concerns

| Concern | Location | Impact | Mitigation |
| --- | --- | --- | --- |
| Default `httpx` timeout is 5 s, but Stage 2 can take up to 300 s | `api_client.py` | Long evaluations would time out and surface a spurious error | `ApiClient` sets `timeout=320.0` by default (API's 300 s + margin), overridable |
| `app.py` must not be importable in tests | `src/ui/app.py` | Importing it executes Streamlit code | Import-boundary test uses `ast`, never imports `app.py` |
| Wire contract drift (field renames) | `models.py` mirrors `09-api` | A renamed field breaks parsing silently | `from_dict` is strict (`KeyError` on missing field); field names kept 1:1 with `09-api/design.md` |
| `transcription_id` semantics (student-answer `documents.id`) | `evaluate_question` | The UI must send the id returned by `transcribe` | `app.py` holds the id in `st.session_state` and passes it through unchanged |

---

## Tech Decisions (only non-obvious ones)

| Decision | Choice | Rationale |
| --- | --- | --- |
| HTTP client | sync `httpx.Client` with `transport` injection | Streamlit is sync; `MockTransport` enables no-network unit tests |
| Client lifecycle | `@st.cache_resource` in `app.py` | One pooled `httpx.Client` across Streamlit reruns |
| `API_BASE_URL` resolution | `os.environ["API_BASE_URL"]` with `DEFAULT_API_BASE_URL` fallback | `src/core` is import-forbidden; env read avoids pydantic-settings |
| Editable transcription widget | `st.data_editor` over `{numero, texto}` (read-only `numero`) | Idiomatic Streamlit; line-by-line edit before grade |
| Enunciado input widget | radio (Texto / Arquivo / Já está na resposta) + conditional input | Three-mode contract; the "embedded" radio doubles as UI-03's checkbox |
| Export format UI | one `st.download_button` per format (PDF, Markdown) | Simplest; each hits the export endpoint |
| pt-BR enforcement | strings inline in `app.py` (declarative); `ApiError` messages unit-tested pt-BR | Widget glue has no test; client errors are testable |

> **Project-level decisions:** none new — this feature conforms to AD-001 (modular spec), AD-002 (loopback HTTP boundary), AD-003 (answer key as images). The import-boundary test is the executable form of AD-002's `src/ui/` clause.

---

## Open Decisions (surface before Execute — do not silently resolve)

1. **`transcribe` multipart field name.** `09-api`'s handler is `transcribe(file: UploadFile, ...)` → field name `file`. The client uses `files={"file": ...}`. **Confirm the field name (and the `evaluate/question` field names `transcription_id`/`linhas`/`max_score`/`enunciado_source`/`enunciado_text`/`enunciado_file`/`answer_key_file`).**
2. **Client timeout value.** `320.0` s default (API timeout 300 s). **Confirm the value / whether it should be `None` (no client timeout).**
3. **Editable-transcription widget.** `st.data_editor` vs per-line `st.text_input`. **Confirm `st.data_editor`.**
4. **Export affordance.** Two `st.download_button`s (PDF + Markdown) vs a format selector + one button. **Confirm.**
5. **pt-BR "no English" enforcement.** Verifier-level check (spec Success Criterion) vs an automated test. **Confirm it stays a Verifier concern (widget glue is `Tests: none`).**
