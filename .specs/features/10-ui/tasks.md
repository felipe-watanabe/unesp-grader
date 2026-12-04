# Streamlit Thin Client Tasks

## Execution Protocol (MANDATORY -- do not skip)

Implement these tasks with the `tlc-spec-driven` skill: **activate it by name and follow its Execute flow and Critical Rules.** Do not search for skill files by filesystem path. The skill is the source of truth for the full flow (per-task cycle, sub-agent delegation, adequacy review, Verifier, discrimination sensor).

**If the skill cannot be activated, STOP and tell the user - do not proceed without it.**

---

**Design**: `.specs/features/10-ui/design.md`
**Status**: Draft

---

> **Deferred requirements (NO tasks — do not build in this feature).** Essay mode (`UI-09`) and model overrides (`UI-11`) are P2 and deferred per `AGENTS.md` ("Question grading is the MVP"). The UI renders a mode selector with **Redação UNESP** disabled; no essay-evaluate call and no model-override parameter is built. This feature builds only UI-01..08 and UI-10. The deferred requirements are recorded in `spec.md` Requirement Traceability as `UI-09: Deferred` and `UI-11: Deferred`.

---

## Test Coverage Matrix

> Generated from `AGENTS.md` (project guidelines: pytest + mypy + ruff; tests authored in every task, executed only in the final Test Execution phase) and the spec. The HTTP client wrapper and any pure helpers are `unit` (tested with `httpx.MockTransport` — no live server, no network); the import-boundary architectural test is `unit` (static `ast` walk). Streamlit widget glue (`app.py`) is declarative and has no test layer (`none`). The `integration` marker exists in `pyproject.toml` but is **not used** here — the UI's contract is the HTTP request it builds, not the backend.

| Code Layer | Required Test Type | Coverage Expectation | Location Pattern | Run Command (used only in the Test Execution phase) |
| --- | --- | --- | --- | --- |
| Response dataclasses (`src/ui/models.py`) | unit | UI-01/05/06/10 wire shapes 1:1 `from_dict` round-trips + a missing-field error | `tests/test_ui_api_client.py` | `pytest -q -m "not integration"` |
| `ApiClient` core + `ApiError` + `health()` (`api_client.py`) | unit | UI-01 default/env base URL + loopback; UI-02 pt-BR `ApiError`/unreachable message; health request/parse/error mapping | `tests/test_ui_api_client.py` | `pytest -q -m "not integration"` |
| Pure helpers (`lines_to_json`, `filter_empty_lines`) | unit | UI-03 empty-line exclusion edge + JSON round-trip | `tests/test_ui_api_client.py` | `pytest -q -m "not integration"` |
| `transcribe()` / `evaluate_question()` | unit | UI-03/05/06 request construction (multipart fields, enunciado modes, key upload) + response parse + error mapping | `tests/test_ui_api_client.py` | `pytest -q -m "not integration"` |
| `list_history()` / `get_history()` / `export_report()` | unit | UI-07 export content/media + UI-10 history parse + 404/400 error mapping | `tests/test_ui_api_client.py` | `pytest -q -m "not integration"` |
| Import-boundary architectural test | unit | UI-08 — no `src/ui/` module imports a backend package; expected modules present | `tests/test_ui_import_boundary.py` | `pytest -q -m "not integration"` |
| Streamlit widget glue (`src/ui/app.py`) | none | declarative pt-BR UI (UI-02/03/04/05/06/07/10 rendered) — no test layer | `src/ui/app.py` | compile gate only |

---

## Gate Check Commands

> From `AGENTS.md`. Tests are written in every phase but executed only in the final Test Execution phase. This feature has no integration layer, so only `test-unit` and `test-all` run in that phase.

| Gate Level | Where it applies | What it proves | Command |
| --- | --- | --- | --- |
| `compile` | Every dev task (default) | src + test sources build; no test is executed | `python -m compileall -q src tests && mypy src tests` |
| `build` | Last task of each dev phase | Whole project builds, tests collect, plus typecheck; no test is executed | `python -m compileall -q src tests && mypy src tests && pytest --collect-only -q` |
| `test-unit` | Test Execution phase only | Unit tests pass | `pytest -q -m "not integration"` |
| `test-all` | Test Execution phase only (final task) | Full suite + lint pass; executed count reconciles with authored count | `pytest -q && ruff check . && ruff format --check .` |

**Count command:** `pytest --collect-only -q`
**Compile command covers test sources:** yes - both `compileall` and `mypy` include `tests/`.

---

## Execution Plan

Phases are ordered and run sequentially - each phase completes before the next begins, and tasks within a phase execute in order.

### Phase 1: API client wrapper

**Worker profile**: judgement

The UI-local dataclasses (wire mirror), the `ApiClient` core (base URL, `httpx` transport injection, pt-BR `ApiError`, `health()`), the pure request helpers, and the three endpoint groups (transcribe/evaluate, history/export). This is UI-01, UI-02 (error messages), UI-03, UI-05, UI-06, UI-07, UI-10.

```
T1 -> T2
T1 -> T3
T2 -> T4
T3 -> T4
T2 -> T5
```

### Phase 2: Streamlit glue & import boundary

**Worker profile**: judgement

The pt-BR Streamlit script (question-grading flow, history selector) and the architectural import-boundary test. This is UI-02, UI-03, UI-04, UI-05, UI-06, UI-07, UI-08, UI-10.

```
T6 -> T7 -> T8 -> T9
```

### Phase 3: Test Execution

**Worker profile**: test-execution

Reserved final phase. The only place tests are executed.

```
T10 -> T11
```

---

## Task Breakdown

### T1: Create `src/ui` package + response dataclasses in `src/ui/models.py`

**What**: Create the `src/ui` package and the UI-local `@dataclass(frozen=True)` response models mirroring the `09-api` wire JSON, each with a `from_dict` constructor: `HealthInfo`, `Line`, `Transcription`, `TranscriptionResponse`, `Step`, `GradingResult`, `EvaluationResponse`, `HistoryItem`, `HistoryRecord`.
**Where**: `src/ui/models.py`
**Depends on**: None
**Reuses**: none (new; mirrors `.specs/features/09-api/design.md` wire shapes by value, not import)

**Requirement**: UI-01 (wire types), UI-05/06 (result shapes), UI-10 (history shapes)

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `src/ui/__init__.py` empty package marker exists
- [ ] `HealthInfo(status, gateway_provider, keyring_backend, database)` defined with `from_dict`
- [ ] `Line(numero: int, texto: str)` defined with `from_dict`
- [ ] `Transcription(linhas, total_linhas_validas, observacoes_visuais)` defined with `from_dict`
- [ ] `TranscriptionResponse(transcription_id, linhas, total_linhas_validas, observacoes_visuais)` defined with `from_dict`
- [ ] `Step(step, title, maximum_points, awarded_points, rationale)` defined with `from_dict`
- [ ] `GradingResult(key_source, derived_answer, total_score, maximum_score, steps, feedback)` defined with `from_dict`
- [ ] `EvaluationResponse(record_id, result)` defined with `from_dict` (nested `GradingResult`)
- [ ] `HistoryItem(id, created_at, total_score)` and `HistoryRecord(id, created_at, student_answer_doc_id, answer_key_doc_id, transcription, evaluation)` defined with `from_dict`
- [ ] Unit tests written (in `tests/test_ui_api_client.py`): 10 test cases — one `from_dict` round-trip per dataclass (9), plus a missing required key raises (`KeyError`/`ValueError`) — compile, not executed
- [ ] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [ ] Test count: 10 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

---

### T2: Add `ApiClient` core, `ApiError`, and `health()` to `src/ui/api_client.py`

**What**: The `ApiClient` constructor (base-URL resolution from arg / `API_BASE_URL` env / `DEFAULT_API_BASE_URL`, injectable `httpx` transport, 320 s timeout), the pt-BR `ApiError`, and the `health()` method with error mapping.
**Where**: `src/ui/api_client.py`
**Depends on**: T1
**Reuses**: `src/ui/models.py` (`HealthInfo`)

**Requirement**: UI-01, UI-02

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `DEFAULT_API_BASE_URL = "http://127.0.0.1:8000/api/v1"` module constant defined
- [ ] `ApiError(Exception)` defined with a `message: str` (pt-BR) attribute
- [ ] `UNREACHABLE_MESSAGE` and `GENERIC_ERROR_MESSAGE` pt-BR constants defined
- [ ] `ApiClient(base_url: str | None = None, *, transport: httpx.BaseTransport | None = None, timeout: float = 320.0)` resolves `base_url` from the argument, else `os.environ["API_BASE_URL"]`, else `DEFAULT_API_BASE_URL`; builds an `httpx.Client(base_url=..., transport=..., timeout=...)`
- [ ] `health() -> HealthInfo` issues `GET /health`, parses the response, and raises `ApiError` (pt-BR) on non-2xx; a connection error raises `ApiError(UNREACHABLE_MESSAGE)`
- [ ] `close()` closes the underlying `httpx.Client`
- [ ] Unit tests written (in `tests/test_ui_api_client.py`, using `httpx.MockTransport` + `monkeypatch` for env): 6 test cases — default base URL is the loopback `/api/v1`; env `API_BASE_URL` overrides; `health()` builds `GET /health` and parses a `HealthInfo`; non-2xx with a pt-BR `detail` raises `ApiError` carrying that `detail`; non-2xx without `detail` raises `ApiError(GENERIC_ERROR_MESSAGE)`; `httpx.ConnectError` raises `ApiError(UNREACHABLE_MESSAGE)` — compile, not executed
- [ ] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [ ] Test count: 6 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

---

### T3: Add pure helpers (`lines_to_json`, `filter_empty_lines`) to `api_client.py`

**What**: Two pure, deterministic helpers: serialize edited lines to the `linhas` JSON form field, and drop empty edited lines.
**Where**: `src/ui/api_client.py`
**Depends on**: T1
**Reuses**: `src/ui/models.py` (`Line`)

**Requirement**: UI-03 (empty-line exclusion edge case)

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `lines_to_json(linhas: list[Line]) -> str` returns a JSON string of `[{"numero": int, "texto": str}, ...]`
- [ ] `filter_empty_lines(linhas: list[Line]) -> list[Line]` returns lines whose `texto.strip()` is non-empty (preserving `numero`)
- [ ] Unit tests written (in `tests/test_ui_api_client.py`): 4 test cases — `lines_to_json` serializes a two-line list; `lines_to_json([])` returns `"[]"`; `filter_empty_lines` drops blank and whitespace-only lines; `filter_empty_lines` keeps non-empty lines in order with `numero` intact — compile, not executed
- [ ] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [ ] Test count: 4 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

---

### T4: Add `transcribe()` and `evaluate_question()` to `api_client.py`

**What**: The two multipart endpoint methods: `transcribe()` (student-answer upload) and `evaluate_question()` (transcription id + edited lines + `max_score` + enunciado mode + optional answer key), raising pt-BR `ApiError` on failure.
**Where**: `src/ui/api_client.py`
**Depends on**: T2, T3
**Reuses**: `src/ui/models.py` (`TranscriptionResponse`, `EvaluationResponse`, `Line`), `lines_to_json`/`filter_empty_lines` (T3)

**Requirement**: UI-03, UI-05, UI-06

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `transcribe(content, filename, mime_type) -> TranscriptionResponse` issues `POST /transcribe` with `files={"file": (filename, content, mime_type)}`, then parses the response
- [ ] `evaluate_question(*, transcription_id, linhas, max_score, enunciado_source, enunciado_text, enunciado_file, answer_key_file) -> EvaluationResponse` issues `POST /evaluate/question` with `data={"transcription_id", "linhas": lines_to_json(filter_empty_lines(linhas)), "max_score", "enunciado_source", "enunciado_text"}`, `files` carrying `enunciado_file`/`answer_key_file` when present
- [ ] `enunciado_source` is one of `"text" | "file" | "embedded"`; `enunciado_text` is sent only for `text`; `enunciado_file` only for `file`
- [ ] Both methods raise `ApiError` (pt-BR) on non-2xx
- [ ] Unit tests written (in `tests/test_ui_api_client.py`, using `httpx.MockTransport`): 8 test cases — `transcribe` builds `POST /transcribe` with the `file` multipart part; `transcribe` parses a `TranscriptionResponse`; `evaluate_question` `text` mode sends `transcription_id`/`linhas` (JSON string, empty lines dropped)/`max_score`/`enunciado_source="text"`/`enunciado_text`; `file` mode sends `enunciado_file`; `embedded` mode sends `enunciado_source="embedded"` with no text/file; `answer_key_file` present adds that multipart part; `evaluate_question` parses a nested `EvaluationResponse`; a 4xx response raises `ApiError` with the backend `detail` — compile, not executed
- [ ] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [ ] Test count: 8 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

---

### T5: Add `list_history()`, `get_history()`, and `export_report()` to `api_client.py`

**What**: The history list/get methods and the export method returning `(content, media_type, filename)` for the report download.
**Where**: `src/ui/api_client.py`
**Depends on**: T2
**Reuses**: `src/ui/models.py` (`HistoryItem`, `HistoryRecord`)

**Requirement**: UI-07, UI-10

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `list_history() -> list[HistoryItem]` issues `GET /history` and parses the list
- [ ] `get_history(record_id: int) -> HistoryRecord` issues `GET /history/{record_id}` and parses the record
- [ ] `export_report(record_id: int, fmt: str) -> Export` issues `GET /history/{record_id}/export?format={fmt}` and returns `(content: bytes, media_type: str, filename: str)` (media type from the response `content-type`; filename from `Content-Disposition` when present, else a default `relatorio.{pdf|md}`)
- [ ] All three raise `ApiError` (pt-BR) on non-2xx (including 404 unknown id and 400 bad format)
- [ ] Unit tests written (in `tests/test_ui_api_client.py`, using `httpx.MockTransport`): 6 test cases — `list_history` parses two items; `get_history` parses a full record; `get_history` 404 raises `ApiError` with the backend `detail`; `export_report(format="pdf")` returns bytes + `application/pdf` + a `.pdf` filename; `export_report(format="md")` returns bytes + `text/markdown`; `export_report` 400 raises `ApiError` — compile, not executed
- [ ] Build gate passes: `python -m compileall -q src tests && mypy src tests && pytest --collect-only -q`
- [ ] Test count: 6 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: build

---

### T6: Add `src/ui/app.py` — page, health badge, and transcribe/edit step

**What**: The Streamlit script skeleton: pt-BR page config, sidebar with the health badge and mode selector (Redação UNESP disabled), the student-answer uploader, and the **Transcrever** step that stores the transcription in `st.session_state` and renders the editable line-by-line table plus the embedded-question option.
**Where**: `src/ui/app.py`
**Depends on**: T5
**Reuses**: `src/ui/api_client.py` (`ApiClient` via `@st.cache_resource`), `src/ui/models.py`

**Requirement**: UI-02, UI-03

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `st.set_page_config` sets a pt-BR page title
- [ ] Sidebar renders a pt-BR health badge from `client.health()` (status/gateway/keyring/database), showing a pt-BR connection error when unreachable (no traceback)
- [ ] Sidebar renders a mode selector with **Questão Dissertativa** selected and **Redação UNESP** disabled (UI-09 deferred)
- [ ] Student-answer uploader accepts PDF/image (`st.file_uploader`)
- [ ] **Transcrever** button calls `client.transcribe(...)` and stores the `TranscriptionResponse` in `st.session_state`
- [ ] The transcription renders as an editable line-by-line table (`st.data_editor` over `{numero, texto}`) in `st.session_state`, and a checkbox marks the question as "já está na resposta" (embedded)
- [ ] Every label, heading, and message is pt-BR
- [ ] Build gate passes: `python -m compileall -q src tests && mypy src tests && pytest --collect-only -q`

**Tests**: none
**Gate**: build

---

### T7: Add enunciado inputs, answer key, and evaluate/results step to `app.py`

**What**: The enunciado three-mode input, the maximum-point-value input, the optional answer-key upload, the **Avaliar** call, and the results rendering (step feedback, partial credit, score, and the AI-derived answer when no key).
**Where**: `src/ui/app.py`
**Depends on**: T6
**Reuses**: `src/ui/api_client.py` (`evaluate_question`), `src/ui/models.py`

**Requirement**: UI-04, UI-05, UI-06

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] Enunciado rendered as a radio (Texto / Arquivo / Já está na resposta) with the conditional text area (text) or PDF/image uploader (file); the "embedded" option reuses the transcription step's checkbox
- [ ] A `st.number_input` captures the question's **maximum point value** (`max_score`, `> 0`)
- [ ] An optional answer-key uploader (PDF/image) is provided (omitted → AI-derived grading)
- [ ] **Avaliar** button filters empty edited lines, then calls `client.evaluate_question(...)` with the enunciado mode, `max_score`, and (when uploaded) the answer key; the result is stored in `st.session_state`
- [ ] Results render step-by-step feedback (title, maximum/awarded points, rationale), the partial-credit total, and the score
- [ ] When `result.key_source == "ai_derived"` (or `derived_answer` present), the AI-derived answer is displayed alongside the feedback (UI-06)
- [ ] A backend/connection failure surfaces a pt-BR `st.error` (no traceback)
- [ ] Every label, heading, and message is pt-BR
- [ ] Build gate passes: `python -m compileall -q src tests && mypy src tests && pytest --collect-only -q`

**Tests**: none
**Gate**: build

---

### T8: Add export download and history selector to `app.py`

**What**: The report-download buttons (PDF/Markdown) and the sidebar history selector (retrieve a past session).
**Where**: `src/ui/app.py`
**Depends on**: T7
**Reuses**: `src/ui/api_client.py` (`export_report`, `list_history`, `get_history`), `src/ui/models.py`

**Requirement**: UI-07, UI-10

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] After a successful evaluation, a **Baixar relatório** section offers PDF and Markdown `st.download_button`s that call `client.export_report(record_id, "pdf"|"md")`
- [ ] Sidebar renders a history selector populated from `client.list_history()`; selecting a record calls `client.get_history(id)` and displays its transcription and results
- [ ] A backend/connection failure surfaces a pt-BR `st.error` (no traceback)
- [ ] Every label, heading, and message is pt-BR
- [ ] Build gate passes: `python -m compileall -q src tests && mypy src tests && pytest --collect-only -q`

**Tests**: none
**Gate**: build

---

### T9: Add the import-boundary architectural test

**What**: A unit test that walks `src/ui/` with `ast` and asserts (a) the expected modules exist and (b) no module imports a backend package — the executable form of UI-08.
**Where**: `tests/test_ui_import_boundary.py`
**Depends on**: T8
**Reuses**: `ast`, `pathlib` (stdlib); the forbidden packages named in `AGENTS.md`/UI-08

**Requirement**: UI-08

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] The test discovers every `.py` under `src/ui/` via `pathlib` and parses each with `ast`
- [ ] The test asserts `app.py`, `api_client.py`, `models.py`, and `__init__.py` are present
- [ ] The test collects every `ast.Import`/`ast.ImportFrom` and asserts none name a module under `src.core`, `src.gateway`, `src.vision`, `src.pipeline`, `src.db`, `src.export`, `src.api`, or `src.cli`
- [ ] The test never imports `src/ui/app.py` (static analysis only — avoids executing Streamlit)
- [ ] Unit tests written: 3 test cases — expected modules present; no import of the six mandated backend packages; no import of `src.api`/`src.cli` — compile, not executed
- [ ] Build gate passes: `python -m compileall -q src tests && mypy src tests && pytest --collect-only -q`
- [ ] Test count: 3 test cases declared (no silent deletions)

**Tests**: unit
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
- [ ] Executed count matches the 37 unit tests authored (10 + 6 + 4 + 8 + 6 + 3), no deletions or skips
- [ ] Each fix is its own atomic commit; no test weakened, skipped, or deleted

**Tests**: run-only
**Gate**: test-unit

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
- [ ] Executed count = 37 (total authored across dev tasks); every skip justified

**Tests**: run-only
**Gate**: test-all

---

## Phase Execution Map

```
Phase 1 → Phase 2 → Phase 3 (Test Execution)

Phase 1:  T1, T2, T3, T4, T5
Phase 2:  T6, T7, T8, T9
Phase 3:  T10, T11
```

Execution is strictly sequential - there is no intra-phase parallelism. A single agent works one task at a time, in order.

---

## Diagram-Definition Cross-Check

| Task | Depends On (task body) | Diagram Shows | Status |
| --- | --- | --- | --- |
| T1 | None | (start) | ✅ Match |
| T2 | T1 | T1 → T2 | ✅ Match |
| T3 | T1 | T1 → T3 | ✅ Match |
| T4 | T2, T3 | T2 → T4, T3 → T4 | ✅ Match |
| T5 | T2 | T2 → T5 | ✅ Match |
| T6 | T5 | (cross-phase, not drawn) | ✅ Match |
| T7 | T6 | T6 → T7 | ✅ Match |
| T8 | T7 | T7 → T8 | ✅ Match |
| T9 | T8 | T8 → T9 | ✅ Match |
| T10 | T9 | (cross-phase, not drawn) | ✅ Match |
| T11 | T10 | T10 → T11 | ✅ Match |

---

## Test Co-location Validation

| Task | Code Layer Created/Modified | Matrix Requires | Task Says | Status |
| --- | --- | --- | --- | --- |
| T1: `models.py` dataclasses | response dataclasses | unit | unit | ✅ OK |
| T2: `ApiClient` core + `ApiError` + `health()` | client core | unit | unit | ✅ OK |
| T3: `lines_to_json`/`filter_empty_lines` | pure helpers | unit | unit | ✅ OK |
| T4: `transcribe()`/`evaluate_question()` | client endpoints | unit | unit | ✅ OK |
| T5: `list_history()`/`get_history()`/`export_report()` | client endpoints | unit | unit | ✅ OK |
| T6: `app.py` transcribe/edit glue | Streamlit widget glue | none | none | ✅ OK |
| T7: `app.py` evaluate/results glue | Streamlit widget glue | none | none | ✅ OK |
| T8: `app.py` export/history glue | Streamlit widget glue | none | none | ✅ OK |
| T9: import-boundary test | architectural test | unit | unit | ✅ OK |
| T10 | (no code layer) | run-only | run-only | ✅ OK |
| T11 | (no code layer) | run-only | run-only | ✅ OK |
