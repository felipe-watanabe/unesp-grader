# Text-Statement Subitem Detection Tasks

## Execution Protocol (MANDATORY -- do not skip)

Implement these tasks with the `tlc-spec-driven` skill: activate it by name and follow its Execute flow and Critical Rules. Do not search for skill files by filesystem path. The skill is the source of truth for the full flow (per-task cycle, sub-agent delegation, adequacy review, Verifier, discrimination sensor).

If the skill cannot be activated, STOP and tell the user - do not proceed without it.

---

**Design**: `.specs/features/13-text-subitems/design.md`
**Status**: Draft

---

## Test Coverage Matrix

> Generated from codebase sampling (AGENTS.md, `pyproject.toml`, existing tests). Guidelines found: `AGENTS.md` (pytest + mypy + ruff; integration marker `@pytest.mark.integration`).

| Code Layer | Required Test Type | Coverage Expectation | Location Pattern | Run Command (used only in the Test Execution phase) |
| --- | --- | --- | --- | --- |
| Pipeline logic (`detect_questions_from_text`) | unit | 1:1 to ACs; enumeration split, plain-text fallback, empty input | `tests/test_questions.py` | `.venv/bin/python -m pytest -q -m "not integration"` |
| API route (`/detect-questions`) | integration | happy path + edge (plain text) + error (missing body) | `tests/test_api_routes_detect_questions.py` | `.venv/bin/python -m pytest -q -m integration` |
| UI client (`ApiClient.detect_questions`) | unit | posts JSON, parses questions, propagates errors | `tests/test_ui_api_client.py` | `.venv/bin/python -m pytest -q -m "not integration"` |
| UI render (`app.py` checklist + wiring) | none | render behavior verified by inspection (no render-test harness in repo) | - | compile/build gate only |
| Schema (`DetectQuestionsRequest`) | none | single-field contract, compile gate only | - | compile/build gate only |

## Gate Check Commands

> Generated from codebase. Tests are written in every phase but executed only in the final Test Execution phase. Gates between phases validate build/compile of src and test sources; they never run a test.

| Gate Level | Where it applies | What it proves | Command |
| --- | --- | --- | --- |
| `compile` | Every dev task (default) | src + test sources build; no test executed | `.venv/bin/python -m compileall -q src tests && .venv/bin/python -m mypy src tests` |
| `build` | Last task of each dev phase | Whole project builds + tests collect; no test executed | `.venv/bin/python -m compileall -q src tests && .venv/bin/python -m mypy src tests && .venv/bin/python -m pytest --collect-only -q` |
| `test-unit` | Test Execution phase only | Unit tests pass | `.venv/bin/python -m pytest -q -m "not integration"` |
| `test-full` | Test Execution phase only | Integration tests pass | `.venv/bin/python -m pytest -q -m integration` |
| `test-all` | Test Execution phase only (final task) | Full suite + lint pass; executed count reconciles | `.venv/bin/python -m pytest -q && .venv/bin/ruff check . && .venv/bin/ruff format --check .` |

**Count command:** `.venv/bin/python -m pytest --collect-only -q`
**Compile command covers test sources:** yes - `compileall` and `mypy` both take `src tests`.

---

## Execution Plan

Phases are ordered and run sequentially - each phase completes before the next begins, and tasks within a phase execute in order.

### Phase 1: Pipeline

**Worker profile**: judgement

The pure detection helper that both the API and (indirectly) the UI rely on.

```
T1
```

### Phase 2: API

**Worker profile**: judgement

Expose detection over the loopback API.

```
T2 → T3
```

### Phase 3: UI

**Worker profile**: judgement

Client method, checklist generalization, and typed-mode wiring.

```
T4 → T5 → T6
```

### Phase 4: Test Execution

**Worker profile**: test-execution

Reserved final phase. The only place tests are executed.

```
T7 → T8 → T9
```

---

## Task Breakdown

### T1: Add `detect_questions_from_text` to the pipeline

**What**: A thin helper that splits raw statement text into lines, builds a synthetic `Transcription`, and delegates to the existing `detect_questions`.
**Where**: `src/pipeline/questions.py`
**Depends on**: None
**Reuses**: `detect_questions`, `Transcription`, `TranscriptionLine` (already imported in the module)
**Requirement**: TXT-01, TXT-05

**Tools**:

- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `detect_questions_from_text(text: str) -> list[Question]` defined; splits `text.splitlines()` into `TranscriptionLine` objects (dropping whitespace-only lines, `total_linhas_validas` computed) and returns `detect_questions(Transcription(...))`
- [x] Empty/whitespace text returns `[]`; plain text returns one unlabeled question (`label == ""`); enumerated text returns labeled questions
- [x] Unit tests written (≥4): numeric split, header+subitem split (`1a`/`1b`), plain-text single-unlabeled, empty input
- [x] Compile gate passes (tests compile, not executed): `.venv/bin/python -m compileall -q src tests && .venv/bin/python -m mypy src tests`
- [x] Test count: 4 new test functions declared (no silent deletions)

**Tests**: unit
**Gate**: build

**Commit**: `feat(questions): split typed statement text by enumeration`

---

### T2: Add the `DetectQuestionsRequest` schema

**What**: A request model carrying the raw statement text.
**Where**: `src/api/schemas.py`
**Depends on**: None
**Reuses**: existing `BaseModel` request schemas in the module
**Requirement**: TXT-05

**Tools**:

- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `DetectQuestionsRequest` defined with a single `text: str` field
- [x] Compile gate passes: `.venv/bin/python -m compileall -q src tests && .venv/bin/python -m mypy src tests`

**Tests**: none (schema layer)
**Gate**: compile

**Commit**: `feat(api): add the detect-questions request schema`

---

### T3: Add the `/detect-questions` endpoint

**What**: A `POST /api/v1/detect-questions` route returning `list[Question]`.
**Where**: `src/api/routes.py`
**Depends on**: T1, T2
**Reuses**: `detect_questions_from_text` from T1; `DetectQuestionsRequest` from T2; `Question` already imported in `routes.py`
**Requirement**: TXT-01, TXT-05

**Tools**:

- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `POST /api/v1/detect-questions` added, returning `detect_questions_from_text(payload.text)` with `response_model=list[Question]`; no DB/gateway/settings use
- [x] Integration tests written (≥3): enumerated split, plain-text single-unlabeled, missing-body 400
- [x] Build gate passes (last task of phase): `.venv/bin/python -m compileall -q src tests && .venv/bin/python -m mypy src tests && .venv/bin/python -m pytest --collect-only -q`
- [x] Test count: 3 new test functions declared (no silent deletions)

**Tests**: integration
**Gate**: build

**Commit**: `feat(api): expose question detection for raw text`

---

### T4: Add `ApiClient.detect_questions`

**What**: A client method that posts the typed text and parses the question list.
**Where**: `src/ui/api_client.py`
**Depends on**: T3
**Reuses**: `DetectedQuestion.from_dict`, `self._request`
**Requirement**: TXT-05

**Tools**:

- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `detect_questions(self, text: str) -> list[DetectedQuestion]` posts `POST /detect-questions` with `json={"text": text}` and returns `[DetectedQuestion.from_dict(item) for item in response.json()]`
- [x] Unit tests written (≥2): posts JSON and parses labels/texto; non-2xx raises `ApiError`
- [x] Compile gate passes: `.venv/bin/python -m compileall -q src tests && .venv/bin/python -m mypy src tests`
- [x] Test count: 2 new test functions declared (no silent deletions)

**Tests**: unit
**Gate**: compile

**Commit**: `feat(ui): call question detection from the API client`

---

### T5: Generalize the question checklist

**What**: Change `_render_question_checklist` to take a question list plus a key prefix (instead of a `TranscriptionResponse`), and switch checkbox keys to index-based.
**Where**: `src/ui/app.py`
**Depends on**: T4
**Reuses**: existing `_render_question_checklist` body
**Requirement**: TXT-03

**Tools**:

- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `_render_question_checklist(questions: list[DetectedQuestion], *, key_prefix: str)` defined; renders one `st.checkbox` per question with `key=f"{key_prefix}_{index}"`, all default-checked, appending checked questions to `STATE_CONFIRMED`
- [x] The single existing call site (in `_render_statement_step`) updated to `_render_question_checklist(list(statement.questions) if statement.questions else [], key_prefix=f"question_confirm_{statement.document_id}")`
- [x] Compile gate passes: `.venv/bin/python -m compileall -q src tests && .venv/bin/python -m mypy src tests`

**Tests**: none (UI render layer)
**Gate**: compile

**Commit**: `refactor(ui): generalize the question checklist by key prefix`

---

### T6: Wire typed-mode subitem detection

**What**: In `_render_statement_step` typed mode, detect subitems from the text, fall back to a single `1` question when unlabeled, and render the checklist.
**Where**: `src/ui/app.py`
**Depends on**: T5
**Reuses**: `_render_question_checklist` from T5; `client.detect_questions` from T4
**Requirement**: TXT-01, TXT-02, TXT-03, TXT-04

**Tools**:

- MCP: NONE
- Skill: NONE

**Done when**:

- [x] New session-state key `STATE_TEXT_QUESTIONS` added near the other `STATE_*` constants
- [x] A `_detect_text_questions(client, text)` helper caches `(text, questions)` in session state; on cache miss it calls `client.detect_questions(text)`; a single unlabeled result is relabeled to `label == "1"`; on `ApiError` it falls back to one question labeled `"1"`
- [x] Typed mode: empty/whitespace text keeps the existing warning and clears `STATE_CONFIRMED`; otherwise it detects, then calls `_render_question_checklist(questions, key_prefix="question_confirm_text")`
- [x] Build gate passes (last task of phase): `.venv/bin/python -m compileall -q src tests && .venv/bin/python -m mypy src tests && .venv/bin/python -m pytest --collect-only -q`

**Tests**: none (UI render layer)
**Gate**: build

**Commit**: `feat(ui): detect typed-statement subitems with a checklist`

---

### T7: Run unit tests and fix failures

**What**: Execute the unit suite; triage and fix every failure.
**Where**: project test suite (fixes touch only files implicated by a failure)
**Depends on**: T6
**Reuses**: Gate Check Commands (`test-unit`)

**Tools**:

- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `test-unit` exits 0: `.venv/bin/python -m pytest -q -m "not integration"`
- [x] Executed count matches the sum of unit tests authored in dev phases (no deletions, no skips)
- [x] Each fix is its own atomic commit; no test weakened, skipped, or deleted

**Tests**: run-only
**Gate**: test-unit

---

### T8: Run integration tests and fix failures

**What**: Execute the integration suite; triage and fix every failure.
**Where**: project test suite (fixes touch only files implicated by a failure)
**Depends on**: T7
**Reuses**: Gate Check Commands (`test-full`)

**Tools**:

- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `test-full` exits 0: `.venv/bin/python -m pytest -q -m integration`
- [x] Executed count matches the sum of integration tests authored (no deletions, no skips)

**Tests**: run-only
**Gate**: test-full

---

### T9: Full-suite run and count reconciliation

**What**: Run the full suite plus lint once; reconcile executed vs authored counts.
**Where**: project test suite
**Depends on**: T8
**Reuses**: Gate Check Commands (`test-all`)

**Tools**:

- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `test-all` exits 0: `.venv/bin/python -m pytest -q && .venv/bin/ruff check . && .venv/bin/ruff format --check .`
- [x] Executed count = total authored across all dev tasks; every skip justified

**Tests**: run-only
**Gate**: test-all

---

## Phase Execution Map

```
Phase 1 → Phase 2 → Phase 3 → Phase 4 (Test Execution)

Phase 1:  T1
Phase 2:  T2 ------→ T3
Phase 3:  T4 ------→ T5 ------→ T6
Phase 4:  T7 ------→ T8 ------→ T9
```

Execution is strictly sequential - there is no intra-phase parallelism. Each phase is delegated to a sub-agent (model `deepseek-flash`); the Verifier runs as a fresh sub-agent afterward.

---

## Task Granularity Check

| Task | Scope | Status |
| --- | --- | --- |
| T1: pipeline helper | 1 function | ✅ Granular |
| T2: request schema | 1 model | ✅ Granular |
| T3: endpoint | 1 endpoint | ✅ Granular |
| T4: client method | 1 function | ✅ Granular |
| T5: checklist generalization | 1 function + 1 call site | ✅ Granular |
| T6: typed-mode wiring | 1 step-function change | ✅ Granular |

## Diagram-Definition Cross-Check

| Task | Depends On (task body) | Diagram Shows | Status |
| --- | --- | --- | --- |
| T1 | None | - | ✅ Match |
| T2 | None | - | ✅ Match |
| T3 | T1, T2 | T2 → T3 (T1 implicit within phase) | ✅ Match |
| T4 | T3 | T3 → T4 | ✅ Match |
| T5 | T4 | T4 → T5 | ✅ Match |
| T6 | T5 | T5 → T6 | ✅ Match |
| T7 | T6 | T6 → T7 | ✅ Match |
| T8 | T7 | T7 → T8 | ✅ Match |
| T9 | T8 | T8 → T9 | ✅ Match |

## Test Co-location Validation

| Task | Code Layer Created/Modified | Matrix Requires | Task Says | Status |
| --- | --- | --- | --- | --- |
| T1: pipeline helper | Pipeline logic | unit | unit | ✅ OK |
| T2: request schema | Schema | none | none | ✅ OK |
| T3: endpoint | API route | integration | integration | ✅ OK |
| T4: client method | UI client | unit | unit | ✅ OK |
| T5: checklist generalization | UI render | none | none | ✅ OK |
| T6: typed-mode wiring | UI render | none | none | ✅ OK |
