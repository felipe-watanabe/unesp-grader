# Streamlit Thin Client Tasks

## Execution Protocol (MANDATORY -- do not skip)

Implement these tasks with the `tlc-spec-driven` skill: **activate it by name and follow its Execute flow and Critical Rules.** Do not search for skill files by filesystem path. The skill is the source of truth for the full flow (per-task cycle, sub-agent delegation, adequacy review, Verifier, discrimination sensor).

**If the skill cannot be activated, STOP and tell the user - do not proceed without it.**

---

**Design**: `.specs/features/10-ui/design.md`
**Status**: Draft

---

> **Deferred requirements (NO tasks — do not build in this feature).** Essay mode (`UI-10`) is P2 and deferred per `AGENTS.md` ("Question grading is the MVP"). The UI renders a mode selector with **Redação UNESP** disabled; no essay-evaluate call and no `proposta_texto` input is built. This feature builds UI-01..09 and UI-11 (history is in-scope P2). The deferred requirement is recorded in `spec.md` Requirement Traceability as `UI-10: Deferred`.

---

## Test Coverage Matrix

> Generated from `AGENTS.md` (project guidelines: pytest + mypy + ruff; tests authored in every task, executed only in the final Test Execution phase) and the spec. The HTTP client wrapper, pure helpers, and the import-boundary test are `unit` (tested with `httpx.MockTransport` / static `ast` — no live server, no network); Streamlit widget glue (`app.py`) is declarative and has no test layer (`none`). The `integration` marker exists in `pyproject.toml` but is **not used** here — the UI's contract is the HTTP request it builds, not the backend.

| Code Layer | Required Test Type | Coverage Expectation | Location Pattern | Run Command (used only in the Test Execution phase) |
| --- | --- | --- | --- | --- |
| Wire-mirror dataclasses (`src/ui/models.py`) | unit | UI-01/07/11 wire shapes 1:1 `from_dict`/`to_dict` round-trips + a missing-field `KeyError` | `tests/test_ui_models.py` | `pytest -q -m "not integration"` |
| `ApiClient` core + `ApiError` + `health()` (`api_client.py`) | unit | UI-01 default/env/arg base URL + loopback; UI-02 pt-BR `ApiError`/unreachable message; health request/parse/error mapping | `tests/test_ui_api_client.py` | `pytest -q -m "not integration"` |
| Pure helper `filter_empty_lines` (`api_client.py`) | unit | UI-03 empty-line exclusion edge (blank + whitespace-only dropped, order/`numero` preserved) | `tests/test_ui_api_client.py` | `pytest -q -m "not integration"` |
| `transcribe()` (`api_client.py`) | unit | UI-03/05 request construction (`document_type` + multi-file `files` parts) + response parse (`questions` for statement, editable key) + error mapping | `tests/test_ui_api_client.py` | `pytest -q -m "not integration"` |
| `evaluate()` (`api_client.py`) | unit | UI-04/06/07 request construction (confirmed questions + edited transcriptions + `max_score`) + nested `EvaluationResult` parse + AI-derived answer + error mapping | `tests/test_ui_api_client.py` | `pytest -q -m "not integration"` |
| `list_history()` / `get_history()` / `export_report()` (`api_client.py`) | unit | UI-08 export content/media/filename + UI-11 history parse + 404/400 error mapping | `tests/test_ui_api_client.py` | `pytest -q -m "not integration"` |
| Import-boundary architectural test | unit | UI-09 — no `src/ui/` module imports a backend package; expected modules present | `tests/test_ui_import_boundary.py` | `pytest -q -m "not integration"` |
| Streamlit widget glue (`src/ui/app.py`) | none | declarative pt-BR UI (UI-02/03/04/05/06/07/08/11 rendered) — no test layer | `src/ui/app.py` | compile gate only |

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

The UI-local wire-mirror dataclasses, the `ApiClient` core (base URL, `httpx` transport injection, pt-BR `ApiError`, `health()`), the pure line filter, and the three endpoint groups (transcribe, evaluate, history/export). This is UI-01, UI-02, UI-03, UI-04, UI-05, UI-06, UI-07, UI-08, UI-11.

```
T1 -> T2
T1 -> T3
T2 -> T4
T3 -> T4
T2 -> T5
T3 -> T5
T2 -> T6
```

### Phase 2: Streamlit glue & import boundary

**Worker profile**: judgement

The pt-BR Streamlit script (multi-document flow: response/statement/answer-key uploaders, question confirmation checklist, per-question `max_score`, results, export, history) and the architectural import-boundary test. This is UI-02, UI-03, UI-04, UI-05, UI-06, UI-07, UI-08, UI-09, UI-11.

```
T7 -> T8
T8 -> T9
T9 -> T10
T10 -> T11
```

### Phase 3: Test Execution

**Worker profile**: test-execution

Reserved final phase. The only place tests are executed.

```
T12 -> T13
```

---

## Task Breakdown

### T1: Create `src/ui` package + wire-mirror dataclasses in `src/ui/models.py`

**What**: Create the `src/ui` package and the UI-local `@dataclass(frozen=True)` wire-mirror models, each with a strict `from_dict` constructor (response parsing) and a `to_dict` method (`dataclasses.asdict`, request serialization): `HealthInfo`, `DetectedQuestion`, `TranscriptionResponse`, `Step`, `QuestionResult`, `EvaluationResult`, `EvaluationResponse`, `FileReference`, `DocumentReference`, `HistoryItem`, `HistoryQuestion`, `HistoryRecord` (response-only); `Line`, `Transcription` (shared); `ConfirmedQuestion`, `EvaluationRequest` (request-only); `Export` (local). Also the `UPLOADED`/`AI_DERIVED` `key_source` constants.
**Where**: `src/ui/models.py`
**Depends on**: None
**Reuses**: none (new; mirrors `.specs/features/09-api/design.md` and `06-evaluation`/`05-transcription` wire shapes by value, not import)

**Requirement**: UI-01 (wire types), UI-07 (result shapes), UI-11 (history shapes)

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `src/ui/__init__.py` empty package marker exists
- [x] `HealthInfo(status, gateway_provider, keyring_backend, database)` defined with `from_dict`
- [x] `Line(numero, texto)` defined with `from_dict` + `to_dict`
- [x] `Transcription(linhas, total_linhas_validas, observacoes_visuais)` defined with `from_dict` + `to_dict`
- [x] `DetectedQuestion(label, texto)` defined with `from_dict`
- [x] `TranscriptionResponse(document_id, document_type, transcription, questions=None)` defined with `from_dict` (`questions` defaults `None`)
- [x] `Step(step, title, maximum_points, awarded_points, rationale)` defined with `from_dict`
- [x] `QuestionResult(label, key_source, derived_answer=None, score, max_score, steps, feedback)` defined with `from_dict`
- [x] `EvaluationResult(questions, total_score, total_max_score)` and `EvaluationResponse(record_id, result)` defined with `from_dict` (nested)
- [x] `FileReference(position, original_filename)`, `DocumentReference(id, kind, files)`, `HistoryItem(id, created_at, total_score)`, `HistoryQuestion(label, text, response_section, answer_key_section)`, `HistoryRecord(id, created_at, response_document, statement_document, answer_key_document, questions, results)` defined with `from_dict`
- [x] `ConfirmedQuestion(label, statement, max_score)` and `EvaluationRequest(response_document_id, statement_document_id, answer_key_document_id, response_transcription, answer_key_transcription, questions)` defined with `to_dict`
- [x] `Export(content, media_type, filename)` defined (local, no dict methods)
- [x] `UPLOADED = "uploaded"` and `AI_DERIVED = "ai_derived"` module constants defined
- [x] `from_dict` is strict: a missing required key raises `KeyError`
- [x] Unit tests written (in `tests/test_ui_models.py`, fixtures built in-test): 20 test cases — `HealthInfo` round-trips; `Line` round-trips via `from_dict`+`to_dict`; `Transcription` round-trips nested `Line`s via `from_dict`+`to_dict`; `DetectedQuestion` round-trips `label`/`texto`; `TranscriptionResponse` defaults `questions=None` when absent; `TranscriptionResponse` round-trips a populated `questions` list; `ConfirmedQuestion.to_dict` emits `{label, statement, max_score}`; `Step` round-trips its five fields; `QuestionResult` round-trips `key_source="uploaded"` with `derived_answer=None`; `QuestionResult` round-trips `key_source="ai_derived"` with a non-null `derived_answer`; `EvaluationResult` round-trips `questions` + `total_score`/`total_max_score`; `EvaluationResponse` round-trips a nested `EvaluationResult`; `FileReference` round-trips; `DocumentReference` round-trips an ordered `files` list; `HistoryItem` round-trips; `HistoryQuestion` round-trips a `None` `answer_key_section`; `HistoryRecord` round-trips documents + questions + results; `EvaluationRequest.to_dict` emits the full envelope with `null` optional fields; a missing required key raises `KeyError`; `Export` holds its three fields — compile, not executed
- [x] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [x] Test count: 20 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

---

### T2: Add `ApiClient` core, `ApiError`, `FilePayload`, and `health()` to `src/ui/api_client.py`

**What**: The `ApiClient` constructor (base-URL resolution from arg / `API_BASE_URL` env / `DEFAULT_API_BASE_URL`, injectable `httpx` transport, 320 s timeout), the pt-BR `ApiError`, the `FilePayload` tuple alias, and the `health()` method with error mapping.
**Where**: `src/ui/api_client.py`
**Depends on**: T1
**Reuses**: `src/ui/models.py` (`HealthInfo`)

**Requirement**: UI-01, UI-02

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `DEFAULT_API_BASE_URL = "http://127.0.0.1:8000/api/v1"` module constant defined
- [x] `UNREACHABLE_MESSAGE` and `GENERIC_ERROR_MESSAGE` pt-BR constants defined
- [x] `ApiError(Exception)` defined with a `message: str` (pt-BR) attribute
- [x] `FilePayload = tuple[str, bytes, str]` type alias defined (`(filename, content, mime_type)`)
- [x] `ApiClient(base_url: str | None = None, *, transport: httpx.BaseTransport | None = None, timeout: float = 320.0)` resolves `base_url` from the argument, else `os.environ["API_BASE_URL"]`, else `DEFAULT_API_BASE_URL`; builds an `httpx.Client(base_url=..., transport=..., timeout=...)`
- [x] `health() -> HealthInfo` issues `GET /health`, parses the response, and raises `ApiError` (pt-BR) on non-2xx; a connection error raises `ApiError(UNREACHABLE_MESSAGE)`
- [x] `close()` closes the underlying `httpx.Client`
- [x] Unit tests written (in `tests/test_ui_api_client.py`, using `httpx.MockTransport` + `monkeypatch` for env): 7 test cases — default base URL is the loopback `/api/v1`; env `API_BASE_URL` overrides; an explicit `base_url` arg overrides both; `health()` builds `GET /health` and parses a `HealthInfo`; non-2xx with a pt-BR `detail` raises `ApiError` carrying that `detail`; non-2xx without `detail` raises `ApiError(GENERIC_ERROR_MESSAGE)`; `httpx.ConnectError` raises `ApiError(UNREACHABLE_MESSAGE)` — compile, not executed
- [x] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [x] Test count: 7 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

---

### T3: Add pure helper `filter_empty_lines` to `api_client.py`

**What**: One pure, deterministic helper: drop edited transcription lines whose `texto` is empty or whitespace-only.
**Where**: `src/ui/api_client.py`
**Depends on**: T1
**Reuses**: `src/ui/models.py` (`Line`)

**Requirement**: UI-03 (empty-line exclusion edge case)

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `filter_empty_lines(lines: list[Line]) -> list[Line]` returns lines whose `texto.strip()` is non-empty, preserving `numero` and order
- [x] Unit tests written (in `tests/test_ui_api_client.py`): 4 test cases — drops a blank `texto`; drops a whitespace-only `texto`; keeps non-empty lines in order with `numero` intact; returns `[]` for an all-empty input — compile, not executed
- [x] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [x] Test count: 4 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

---

### T4: Add `transcribe()` to `api_client.py`

**What**: The multi-file transcribe method: `transcribe(*, document_type, files)` issues `POST /transcribe` with `data={"document_type": ...}` and repeated `files` multipart parts, then parses a `TranscriptionResponse` (including `questions` for a statement); raises pt-BR `ApiError` on failure.
**Where**: `src/ui/api_client.py`
**Depends on**: T2, T3
**Reuses**: `src/ui/models.py` (`TranscriptionResponse`, `DetectedQuestion`), `FilePayload` (T2)

**Requirement**: UI-03, UI-05

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `transcribe(*, document_type: str, files: list[FilePayload]) -> TranscriptionResponse` issues `POST /transcribe` with `data={"document_type": document_type}` and `files=[("files", (name, content, mime)) for (name, content, mime) in files]`
- [x] `document_type` is one of `"response" | "statement" | "answer_key"`; the same method transcribes all three (the answer key is editable like the response — UI-05)
- [x] The response parses into a `TranscriptionResponse`; `questions` is parsed when the server returns it (statement — UI-04's detection source)
- [x] Raises `ApiError` (pt-BR) on non-2xx
- [x] Unit tests written (in `tests/test_ui_api_client.py`, using `httpx.MockTransport`): 6 test cases — `document_type="response"` builds `POST /transcribe` with the `document_type` form field and one `files` part; two files → two ordered `files` parts; `document_type="statement"` parses a populated `questions` list; `document_type="answer_key"` parses an editable `TranscriptionResponse`; `transcribe` parses a full `TranscriptionResponse`; a 4xx response raises `ApiError` with the backend `detail` — compile, not executed
- [x] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [x] Test count: 6 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

---

### T5: Add `evaluate()` to `api_client.py`

**What**: The per-question evaluate method: `evaluate(request: EvaluationRequest)` issues `POST /evaluate` with `json=request.to_dict()` (document references + edited transcriptions + confirmed questions with `max_score`), then parses a nested `EvaluationResponse`; raises pt-BR `ApiError` on failure.
**Where**: `src/ui/api_client.py`
**Depends on**: T2, T3
**Reuses**: `src/ui/models.py` (`EvaluationRequest`, `EvaluationResponse`, `ConfirmedQuestion`, `QuestionResult`), `filter_empty_lines` (T3)

**Requirement**: UI-04, UI-06, UI-07

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `evaluate(request: EvaluationRequest) -> EvaluationResponse` issues `POST /evaluate` with `json=request.to_dict()`, then parses the response
- [x] The serialized body carries `response_document_id`, `statement_document_id`, `answer_key_document_id`, `response_transcription`, `answer_key_transcription`, and `questions` (each `{label, statement, max_score}`) — matching `09-api`'s `EvaluationRequest` field-for-field
- [x] Optional fields (`statement_document_id`, `answer_key_document_id`, `answer_key_transcription`) serialize to JSON `null` when `None`
- [x] The response parses into `EvaluationResponse` with a nested `EvaluationResult` (per-question `QuestionResult`s + totals); a `key_source="ai_derived"` result carries `derived_answer`
- [x] Raises `ApiError` (pt-BR) on non-2xx (e.g. a 400 for a missing/non-positive `max_score`)
- [x] Unit tests written (in `tests/test_ui_api_client.py`, using `httpx.MockTransport`): 6 test cases — `evaluate` builds `POST /evaluate` with a JSON body equal to the envelope; a request with `statement_document_id=None`/`answer_key_document_id=None`/`answer_key_transcription=None` serializes those as `null`; a request with two `ConfirmedQuestion`s serializes a two-item `questions` array with `label`/`statement`/`max_score`; `evaluate` parses a nested `EvaluationResponse` (two `QuestionResult`s); an `ai_derived` result parses with a non-null `derived_answer`; a 4xx response raises `ApiError` with the backend `detail` — compile, not executed
- [x] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [x] Test count: 6 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

---

### T6: Add `list_history()`, `get_history()`, and `export_report()` to `api_client.py`

**What**: The history list/get methods and the export method returning an `Export(content, media_type, filename)` for the report download.
**Where**: `src/ui/api_client.py`
**Depends on**: T2
**Reuses**: `src/ui/models.py` (`HistoryItem`, `HistoryRecord`, `Export`)

**Requirement**: UI-08, UI-11

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `list_history() -> list[HistoryItem]` issues `GET /history` and parses the list
- [x] `get_history(record_id: int) -> HistoryRecord` issues `GET /history/{record_id}` and parses the record (document refs, matched questions, per-question results)
- [x] `export_report(record_id: int, fmt: str) -> Export` issues `GET /history/{record_id}/export?format={fmt}` and returns `(content: bytes, media_type: str, filename: str)` (media type from the response `content-type`; filename from `Content-Disposition` when present, else a default `relatorio.{pdf|md}`)
- [x] All three raise `ApiError` (pt-BR) on non-2xx (including 404 unknown id and 400 bad format)
- [x] Unit tests written (in `tests/test_ui_api_client.py`, using `httpx.MockTransport`): 6 test cases — `list_history` parses two items; `get_history` parses a full record; `get_history` 404 raises `ApiError` with the backend `detail`; `export_report(format="pdf")` returns bytes + `application/pdf` + a `.pdf` filename; `export_report(format="md")` returns bytes + `text/markdown`; `export_report` 400 raises `ApiError` — compile, not executed
- [x] Build gate passes: `python -m compileall -q src tests && mypy src tests && pytest --collect-only -q`
- [x] Test count: 6 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: build

---

### T7: Add `src/ui/app.py` — page, sidebar, and response transcribe/edit step

**What**: The Streamlit script skeleton: pt-BR page config, sidebar with the health badge and mode selector (Redação UNESP disabled), the multi-file response uploader, and the **Transcrever** step that stores the `TranscriptionResponse` in `st.session_state` and renders the editable line-by-line table plus the "enunciado já está na resposta" checkbox.
**Where**: `src/ui/app.py`
**Depends on**: T6
**Reuses**: `src/ui/api_client.py` (`ApiClient` via `@st.cache_resource`), `src/ui/models.py`

**Requirement**: UI-02, UI-03

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `st.set_page_config` sets a pt-BR page title
- [x] Sidebar renders a pt-BR health badge from `client.health()` (status/gateway/keyring/database), showing a pt-BR connection error when unreachable (no traceback)
- [x] Sidebar renders a mode selector with **Questão Dissertativa** selected and **Redação UNESP** disabled (UI-10 deferred)
- [x] Response uploader accepts multiple PDF/image files (`st.file_uploader(accept_multiple_files=True)`)
- [x] **Transcrever** button calls `client.transcribe(document_type="response", files=...)` and stores the `TranscriptionResponse` in `st.session_state`
- [x] The transcription renders as an editable line-by-line table (`st.data_editor` over `{numero, texto}`), and a checkbox marks "enunciado já está na resposta" (embedded)
- [x] Every label, heading, and message is pt-BR
- [x] Compile gate passes: `python -m compileall -q src tests && mypy src tests`

**Tests**: none
**Gate**: compile

---

### T8: Add statement input (3 modes) + question confirmation checklist to `app.py`

**What**: The statement three-mode input (text box / multi-file uploader / embedded-in-response) and, when the statement is transcribed as a file, the **question confirmation checklist** — one `st.checkbox` per detected question — storing the confirmed set in `st.session_state`.
**Where**: `src/ui/app.py`
**Depends on**: T7
**Reuses**: `src/ui/api_client.py` (`transcribe`), `src/ui/models.py` (`DetectedQuestion`)

**Requirement**: UI-03, UI-04

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] Statement rendered as a radio (**Texto** / **Arquivo** / **Já está na resposta**) with a conditional text area (text) or multi-file PDF/image uploader (file); "embedded" reuses the response step's checkbox
- [x] File mode: **Transcrever enunciado** calls `client.transcribe(document_type="statement", files=...)` and stores the `TranscriptionResponse` (with `questions`) in `st.session_state`
- [x] When the statement yields detected `questions`, a checklist renders one `st.checkbox` per question (label + `texto`), default-checked; the user confirms which to grade (UI-04)
- [x] If no question is confirmed, a pt-BR prompt asks the user to confirm at least one (evaluate disabled until then)
- [x] Every label, heading, and message is pt-BR
- [x] Compile gate passes: `python -m compileall -q src tests && mypy src tests`

**Tests**: none
**Gate**: compile

---

### T9: Add answer-key upload/edit, per-question `max_score`, and evaluate/results step to `app.py`

**What**: The optional multi-file answer-key uploader with its editable transcription (alongside the response), the per-question `max_score` inputs, the **Avaliar** call, and the per-question results rendering (step feedback, partial credit, score, and the AI-derived answer when no key).
**Where**: `src/ui/app.py`
**Depends on**: T8
**Reuses**: `src/ui/api_client.py` (`transcribe`, `evaluate`, `filter_empty_lines`), `src/ui/models.py` (`ConfirmedQuestion`, `EvaluationRequest`, `Transcription`, `AI_DERIVED`)

**Requirement**: UI-05, UI-06, UI-07

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] An optional multi-file answer-key uploader (PDF/image) is provided; **Transcrever espelho** calls `client.transcribe(document_type="answer_key", files=...)` and renders its editable transcription alongside the response transcription (UI-05)
- [x] A `st.number_input` captures `max_score` (`> 0`) per confirmed question (UI-06)
- [x] **Avaliar** builds the edited `Transcription` for the response (and answer key when present) via `filter_empty_lines` (empty lines dropped, `total_linhas_validas`/`observacoes_visuais` passed through), then builds an `EvaluationRequest` and calls `client.evaluate(...)`; the result is stored in `st.session_state`
- [x] The `EvaluationRequest` maps each confirmed question to `ConfirmedQuestion(label, statement, max_score)` and carries the document ids + edited transcriptions
- [x] Results render per question: step-by-step feedback (title, maximum/awarded points, rationale), partial credit, and score (UI-07)
- [x] Model- and student-supplied text (feedback, rationale, transcription) is rendered with safe widgets (`st.text`/`st.markdown` with `unsafe_allow_html=False`; never `unsafe_allow_html=True`) so untrusted content cannot inject HTML/JS
- [x] When `result.key_source == AI_DERIVED` (or `derived_answer` present), the AI-derived answer is displayed per question (UI-07)
- [x] A backend/connection failure surfaces a pt-BR `st.error` (no traceback)
- [x] Every label, heading, and message is pt-BR
- [x] Compile gate passes: `python -m compileall -q src tests && mypy src tests`

**Tests**: none
**Gate**: compile

---

### T10: Add export download and history selector to `app.py`

**What**: The report-download buttons (PDF/Markdown) and the sidebar history selector (retrieve and display a past session's transcription and results).
**Where**: `src/ui/app.py`
**Depends on**: T9
**Reuses**: `src/ui/api_client.py` (`export_report`, `list_history`, `get_history`), `src/ui/models.py`

**Requirement**: UI-08, UI-11

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] After a successful evaluation, a **Baixar relatório** section offers PDF and Markdown `st.download_button`s that call `client.export_report(record_id, "pdf"|"md")` (UI-08)
- [x] Sidebar renders a history selector populated from `client.list_history()`; selecting a record calls `client.get_history(id)` and displays its matched questions and per-question results (UI-11)
- [x] A backend/connection failure surfaces a pt-BR `st.error` (no traceback)
- [x] Every label, heading, and message is pt-BR
- [x] Compile gate passes: `python -m compileall -q src tests && mypy src tests`

**Tests**: none
**Gate**: compile

---

### T11: Add the import-boundary architectural test

**What**: A unit test that walks `src/ui/` with `ast` and asserts (a) the expected modules exist and (b) no module imports a backend package — the executable form of UI-09.
**Where**: `tests/test_ui_import_boundary.py`
**Depends on**: T10
**Reuses**: `ast`, `pathlib` (stdlib); the eight forbidden packages named in UI-09

**Requirement**: UI-09

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] The test discovers every `.py` under `src/ui/` via `pathlib` and parses each with `ast`
- [ ] The test asserts `__init__.py`, `app.py`, `api_client.py`, and `models.py` are present
- [ ] The test collects every `ast.Import`/`ast.ImportFrom` and asserts none name a module under `src.core`, `src.gateway`, `src.vision`, `src.pipeline`, `src.db`, `src.export`, `src.api`, or `src.cli`
- [ ] The test never imports `src/ui/app.py` (static analysis only — avoids executing Streamlit); intra-package (`src.ui.*`), stdlib, and third-party (`httpx`, `streamlit`) imports are allowed
- [ ] Unit tests written: 3 test cases — expected modules present; no import of the six `AGENTS.md` backend packages (`core`/`gateway`/`vision`/`pipeline`/`db`/`export`); no import of `src.api`/`src.cli` — compile, not executed
- [ ] Build gate passes: `python -m compileall -q src tests && mypy src tests && pytest --collect-only -q`
- [ ] Test count: 3 test cases declared (no silent deletions)

**Tests**: unit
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
- [ ] Executed count matches the 52 unit tests authored (20 + 7 + 4 + 6 + 6 + 6 + 3), no deletions or skips
- [ ] Each fix is its own atomic commit; no test weakened, skipped, or deleted

**Tests**: run-only
**Gate**: test-unit

---

### T13: Full-suite run and count reconciliation

**What**: Run the full suite plus lint once; reconcile executed vs authored counts.
**Where**: project test suite
**Depends on**: T12
**Reuses**: Gate Check Commands (`test-all`)

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `pytest -q && ruff check . && ruff format --check .` exits 0
- [ ] Executed count = 52 (total authored across dev tasks); every skip justified

**Tests**: run-only
**Gate**: test-all

---

## Phase Execution Map

```
Phase 1 → Phase 2 → Phase 3 (Test Execution)

Phase 1:  T1 -> T2
          T1 -> T3
          T2 -> T4
          T3 -> T4
          T2 -> T5
          T3 -> T5
          T2 -> T6
Phase 2:  T7 -> T8
          T8 -> T9
          T9 -> T10
          T10 -> T11
Phase 3:  T12 -> T13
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
| T5 | T2, T3 | T2 → T5, T3 → T5 | ✅ Match |
| T6 | T2 | T2 → T6 | ✅ Match |
| T7 | T6 | (cross-phase, not drawn) | ✅ Match |
| T8 | T7 | T7 → T8 | ✅ Match |
| T9 | T8 | T8 → T9 | ✅ Match |
| T10 | T9 | T9 → T10 | ✅ Match |
| T11 | T10 | T10 → T11 | ✅ Match |
| T12 | T11 | (cross-phase, not drawn) | ✅ Match |
| T13 | T12 | T12 → T13 | ✅ Match |

---

## Test Co-location Validation

| Task | Code Layer Created/Modified | Matrix Requires | Task Says | Status |
| --- | --- | --- | --- | --- |
| T1: `models.py` wire-mirror dataclasses | wire-mirror dataclasses | unit | unit | ✅ OK |
| T2: `ApiClient` core + `ApiError` + `health()` | client core | unit | unit | ✅ OK |
| T3: `filter_empty_lines` | pure helper | unit | unit | ✅ OK |
| T4: `transcribe()` | client endpoint | unit | unit | ✅ OK |
| T5: `evaluate()` | client endpoint | unit | unit | ✅ OK |
| T6: `list_history()`/`get_history()`/`export_report()` | client endpoints | unit | unit | ✅ OK |
| T7: `app.py` response transcribe/edit glue | Streamlit widget glue | none | none | ✅ OK |
| T8: `app.py` statement/checklist glue | Streamlit widget glue | none | none | ✅ OK |
| T9: `app.py` answer-key/max_score/results glue | Streamlit widget glue | none | none | ✅ OK |
| T10: `app.py` export/history glue | Streamlit widget glue | none | none | ✅ OK |
| T11: import-boundary test | architectural test | unit | unit | ✅ OK |
| T12 | (no code layer) | run-only | run-only | ✅ OK |
| T13 | (no code layer) | run-only | run-only | ✅ OK |
