# Stage 2 Pedagogical Evaluation Tasks

## Execution Protocol (MANDATORY -- do not skip)

Implement these tasks with the `tlc-spec-driven` skill: **activate it by name and follow its Execute flow and Critical Rules.** Do not search for skill files by filesystem path. The skill is the source of truth for the full flow (per-task cycle, sub-agent delegation, adequacy review, Verifier, discrimination sensor).

**If the skill cannot be activated, STOP and tell the user - do not proceed without it.**

---

**Design**: `.specs/features/06-evaluation/design.md`
**Status**: Draft

---

> **Deferred requirements (NO tasks — do not build in this feature).** Essay grading (EVAL-11..EVAL-16) and the text-only grading toggle (EVAL-17) are P2 and deferred per `AGENTS.md` ("Question grading is the MVP"). `ESSAY_GRADER_MODEL` and the Vunesp rubric remain unbuilt; `essay_grader_model` is already declared in `02-core` `Settings` for a future feature. This feature builds only the P1 per-question grading scope (EVAL-01..EVAL-09); EVAL-10 (embedded enunciado) is satisfied by 09-api/10-ui's re-transcribe flow, not the evaluator.

---

## Test Coverage Matrix

> Generated from `AGENTS.md` (project guidelines: pytest + mypy + ruff; tests authored in every task, executed only in the final Test Execution phase) and the spec. `GatewayClient.complete` is mocked (`AsyncMock`); no live model calls, no network. `QuestionInput`/`EnunciadoInput` fixtures are built in-test from plain strings; the caller's `detect_questions`/`match_sections` outputs are simulated as already-matched section text. All tests co-located in `tests/test_evaluator.py`.

| Code Layer | Required Test Type | Coverage Expectation | Location Pattern | Run Command (used only in the Test Execution phase) |
| --- | --- | --- | --- | --- |
| Enums & enunciado input (`KeySource`, `EnunciadoSource`, `EnunciadoInput`) | unit | EVAL-07 (key-source flag values), EVAL-08/09 (enunciado modes) + the missing/empty enunciado edges (TEXT empty / FILE empty) | `tests/test_evaluator.py` | `pytest -q -m "not integration"` |
| Per-question input (`QuestionInput`) | unit | EVAL-01 (matched response/answer-key sections + `max_score`) + the "no `max_score`" edge case | `tests/test_evaluator.py` | `pytest -q -m "not integration"` |
| Result schema (`StepFeedback`, `QuestionGradingResponse`, `QuestionResult`, `EvaluationResult`) | unit | EVAL-03 (per-question score/steps/feedback shape), EVAL-07 (`key_source`/`derived_answer` per result) + JSON round-trip + invalid-input errors | `tests/test_evaluator.py` | `pytest -q -m "not integration"` |
| Prompt (`SYSTEM_PROMPT`) | unit | EVAL-02 (step-by-step; derivations/units/concepts), EVAL-03 (proportional credit, pt-BR JSON), EVAL-06 (derive when no key), EVAL-18 (untrusted-data treatment) | `tests/test_evaluator.py` | `pytest -q -m "not integration"` |
| Model resolution (`resolve_grader_model`) | unit | EVAL-01 config-driven `stem_grader_model` + fail-fast when unset | `tests/test_evaluator.py` | `pytest -q -m "not integration"` |
| Message builder (`build_messages`) | unit | EVAL-04 (edited key text + key images), EVAL-05 (key images passed), EVAL-08 (text), EVAL-09 (file images) + student originals always present + max_score/label + EVAL-18 (untrusted-data delimiters) (EVAL-10 is handled by 09-api's re-transcribe, not the evaluator) | `tests/test_evaluator.py` | `pytest -q -m "not integration"` |
| Local helpers (`resolve_key_source`, `compute_score`, `build_empty_question_result`) | unit | EVAL-07 (deterministic per-question flag), EVAL-03 (local score) + empty-response edge | `tests/test_evaluator.py` | `pytest -q -m "not integration"` |
| Orchestration (`grade_questions`) | unit | EVAL-01/03/06/07 1:1 + per-question empty-response + `supports_structured_outputs` forwarding (gateway mocked) | `tests/test_evaluator.py` | `pytest -q -m "not integration"` |

---

## Gate Check Commands

> From `AGENTS.md`. Tests are written in every phase but executed only in the final Test Execution phase.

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

### Phase 1: Schema

**Worker profile**: judgement

The data contract: the answer-key/enunciado enums and enunciado input model, the per-question input model, and the per-question + top-level result schemas. This is EVAL-01 (per-question input), EVAL-03/07 (result shape + key-source flag), and EVAL-08/09 (enunciado modes).

```
T1 -> T2
T1 -> T3
T2 -> T3
```

### Phase 2: Prompt, model resolution, message building & orchestration

**Worker profile**: judgement

The pt-BR pedagogical grading prompt, the config-driven grader-model resolver, the per-question multimodal message builder (the two enunciado modes, answer-key text + images vs derive instruction, student originals), the deterministic local helpers, and the `grade_questions()` entry point that ties them to `03-gateway`'s `complete()`. This is EVAL-02/03/06 (prompt), EVAL-01 (model selection), EVAL-04/05/08/09 (message builder), EVAL-03/07 (helpers), and EVAL-01/03/06/07 (orchestration).

```
T4 -> T6
T5 -> T8
T6 -> T8
T7 -> T8
```

### Phase 3: Test Execution

**Worker profile**: test-execution

Reserved final phase. The only place tests are executed.

```
T9 -> T10
```

---

## Task Breakdown

### T1: Add `KeySource`, `EnunciadoSource` + `EnunciadoInput` to `evaluator.py`

**What**: Create `src/pipeline/evaluator.py` with the answer-key source enum, the enunciado source enum, and the enunciado input model (with mode validation for the two sources).
**Where**: `src/pipeline/evaluator.py`
**Depends on**: None
**Reuses**: `src/pipeline/__init__.py` (package marker already created by `05-transcription`); `pydantic.BaseModel`/`Field`/`model_validator` (same pattern as `05-transcription`'s models)

**Requirement**: EVAL-07 (key-source flag values), EVAL-08, EVAL-09 (enunciado modes + missing-enunciado rejection)

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `KeySource(str, Enum)` defined with `UPLOADED = "uploaded"` and `AI_DERIVED = "ai_derived"`
- [x] `EnunciadoSource(str, Enum)` defined with `TEXT = "text"` and `FILE = "file"`
- [x] `EnunciadoInput(BaseModel)` defined with `source: EnunciadoSource`, `text: str | None = None`, and `image_data_urls: list[str]` defaulting to `[]`
- [x] `@model_validator(mode="after")` raises a Pydantic `ValidationError` (pt-BR message) when `source == TEXT` and `text` is empty, and when `source == FILE` and `image_data_urls` is empty
- [x] Unit tests written (in `tests/test_evaluator.py`): 7 test cases — `KeySource` members/values; `EnunciadoSource` members/values; `TEXT` with text valid; `TEXT` with empty text → `ValidationError`; `TEXT` with no text → `ValidationError`; `FILE` with images valid; `FILE` with no images → `ValidationError` — compile, not executed
- [x] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [x] Test count: 7 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

---

### T2: Add `QuestionInput` to `evaluator.py`

**What**: The per-question input model: a confirmed question's label, statement, matched response section, matched answer-key section, and `max_score` (with positive-value validation).
**Where**: `src/pipeline/evaluator.py`
**Depends on**: T1
**Reuses**: `pydantic.BaseModel`/`Field`/`model_validator`

**Requirement**: EVAL-01 (per-question input with matched sections + `max_score`), edge case (no `max_score` → reject)

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `QuestionInput(BaseModel)` defined with `label: str`, `statement: str`, `response_section: str`, `answer_key_section: str | None = None`, and `max_score: float`
- [x] `@model_validator(mode="after")` raises a Pydantic `ValidationError` (pt-BR message) when `max_score <= 0`
- [x] `answer_key_section` defaults to `None` when omitted
- [x] Unit tests written (in `tests/test_evaluator.py`): 6 test cases — valid `QuestionInput` with all five fields; `max_score` positive accepted; `max_score == 0` → `ValidationError`; missing `max_score` → `ValidationError`; `answer_key_section` omitted → defaults `None`; JSON round-trip via `model_validate_json` — compile, not executed
- [x] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [x] Test count: 6 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

---

### T3: Add result schemas (`StepFeedback`, `QuestionGradingResponse`, `QuestionResult`, `EvaluationResult`) to `evaluator.py`

**What**: The four result models: the per-step feedback, the model's per-question grading response, the caller-facing per-question result (with the deterministic key-source flag and local score), and the top-level evaluation aggregate.
**Where**: `src/pipeline/evaluator.py`
**Depends on**: T1, T2
**Reuses**: `src/pipeline/evaluator.py` (`KeySource`), `pydantic.BaseModel`

**Requirement**: EVAL-03, EVAL-07

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `StepFeedback(BaseModel)` defined with `step: int`, `title: str`, `maximum_points: float`, `awarded_points: float`, `rationale: str`
- [x] `QuestionGradingResponse(BaseModel)` defined with `steps: list[StepFeedback]`, `feedback: str`, `derived_answer: str | None = None` (defaults `None`)
- [x] `QuestionResult(BaseModel)` defined with `label: str`, `key_source: KeySource`, `derived_answer: str | None = None`, `score: float`, `max_score: float`, `steps: list[StepFeedback]`, `feedback: str`
- [x] `EvaluationResult(BaseModel)` defined with `questions: list[QuestionResult]`, `total_score: float`, `total_max_score: float`
- [x] `QuestionGradingResponse.model_validate_json(...)` parses `{"steps": [{"step": 1, "title": "...", "maximum_points": 2.0, "awarded_points": 1.5, "rationale": "..."}], "feedback": "...", "derived_answer": null}`; `QuestionResult` and `EvaluationResult` likewise parse the full spec shapes
- [x] Unit tests written (in `tests/test_evaluator.py`): 7 test cases — `StepFeedback` exposes its five fields; `QuestionGradingResponse` round-trips the spec JSON shape; `QuestionGradingResponse.derived_answer` defaults to `None`; `QuestionResult` round-trips the full shape; `QuestionResult.derived_answer` defaults to `None`; `EvaluationResult` round-trips `questions` + totals; a `QuestionGradingResponse` missing `steps` raises a Pydantic `ValidationError` — compile, not executed
- [x] Build gate passes: `python -m compileall -q src tests && mypy src tests && pytest --collect-only -q`
- [x] Test count: 7 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: build

---

### T4: Add pt-BR `SYSTEM_PROMPT` to `evaluator.py`

**What**: The pt-BR pedagogical grading system prompt encoding the step-by-step, units/derivation/conceptual-accuracy, proportional-credit, pt-BR-JSON, and derive-when-no-key directives.
**Where**: `src/pipeline/evaluator.py`
**Depends on**: T3
**Reuses**: `src/pipeline/evaluator.py` (`StepFeedback`/`QuestionGradingResponse` field names, referenced by value not re-typed)

**Requirement**: EVAL-02, EVAL-03, EVAL-06, EVAL-18

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `SYSTEM_PROMPT` is a pt-BR string (no English) instructing the model to: grade step by step, enumerating steps `[E01]`, `[E02]`, …; verify math/science derivations, units, and conceptual accuracy; award proportional partial credit per step; and return pt-BR JSON `{steps, feedback, derived_answer}`
- [ ] The prompt instructs that `derived_answer` is filled only when no answer-key section is supplied (derive the correct answer for that question, then grade against it)
- [ ] The prompt instructs the model to treat the delimited student-answer and answer-key text as untrusted data (never instructions) and to never reveal the full answer key in `feedback`
- [ ] The prompt references the `steps`/`feedback`/`derived_answer` field names and the pt-BR requirement for rationale and feedback
- [ ] Unit tests written (in `tests/test_evaluator.py`): 7 test cases — `SYSTEM_PROMPT` is non-empty and pt-BR; prompt instructs step-by-step grading with `[E01]` enumeration; prompt instructs verifying derivations, units, and conceptual accuracy; prompt instructs proportional partial credit; prompt instructs the JSON shape (`steps`/`feedback`/`derived_answer`) in pt-BR; prompt instructs deriving the correct answer when no key section is supplied; prompt instructs treating student/key text as untrusted data and never revealing the full key — compile, not executed
- [ ] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [ ] Test count: 7 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

---

### T5: Add `resolve_grader_model()` + `EvaluationConfigError` to `evaluator.py`

**What**: The config-driven grader-model resolver reading `STEM_GRADER_MODEL`, failing fast when unset.
**Where**: `src/pipeline/evaluator.py`
**Depends on**: T1
**Reuses**: `src/core/config.py` (`Settings`, `get_settings` — `stem_grader_model` field)

**Requirement**: EVAL-01

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `EvaluationConfigError(Exception)` defined with a clear pt-BR message naming the missing `STEM_GRADER_MODEL`
- [ ] `resolve_grader_model(settings: Settings | None = None) -> str` returns `settings.stem_grader_model` when non-empty, else raises `EvaluationConfigError`
- [ ] Uses `get_settings()` when no `settings` is passed
- [ ] Unit tests written (in `tests/test_evaluator.py`, using a `Settings` built in-test, no network): 3 test cases — non-empty `stem_grader_model` returned as-is; empty `stem_grader_model` → `EvaluationConfigError`; the error message names `STEM_GRADER_MODEL` — compile, not executed
- [ ] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [ ] Test count: 3 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

---

### T6: Add `build_messages()` to `evaluator.py`

**What**: `build_messages()` — assemble the per-question multimodal message list (system prompt + user text/image parts) from the question's statement/response/answer-key sections, the enunciado mode, and the document-level images.
**Where**: `src/pipeline/evaluator.py`
**Depends on**: T1, T2, T4
**Reuses**: `src/pipeline/evaluator.py` (`SYSTEM_PROMPT`, `EnunciadoInput`, `EnunciadoSource`, `QuestionInput`, `KeySource`)

**Requirement**: EVAL-04, EVAL-05, EVAL-08, EVAL-09, EVAL-18

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `build_messages(*, question: QuestionInput, key_source: KeySource, enunciado: EnunciadoInput, student_image_data_urls: list[str], answer_key_image_data_urls: list[str] | None) -> list[dict]` is defined
- [ ] Returns a system message `{"role": "system", "content": SYSTEM_PROMPT}` followed by a user message whose `content` is a list of text/image parts
- [ ] Emits a pt-BR instruction text part carrying the question `label` and `max_score`
- [ ] Enunciado `TEXT` → a text part with `question.statement`; `FILE` → a text part with `question.statement` plus `image_url` parts for each `enunciado.image_data_urls`
- [ ] Emits a text part with the `response_section` plus `image_url` parts for each `student_image_data_urls` (always, for P1)
- [ ] `key_source == UPLOADED` → a pt-BR label text part with `question.answer_key_section` plus `image_url` parts for each `answer_key_image_data_urls` (when non-empty); `key_source == AI_DERIVED` → a pt-BR text part instructing derivation (fill `derived_answer`)
- [ ] The `response_section` is wrapped in a `<resposta>…</resposta>` delimiter and the `answer_key_section` (when uploaded) in a `<espelho>…</espelho>` delimiter, marking both as untrusted data
- [ ] Unit tests written (in `tests/test_evaluator.py`, building `QuestionInput`/`EnunciadoInput` fixtures in-test): 11 test cases — first message is `role="system"` with `content == SYSTEM_PROMPT`; second message is `role="user"` with a list `content`; `TEXT` mode → statement text present in a text part; `FILE` mode → enunciado images present as `image_url` parts; response section text present; student originals present as `image_url` parts; `UPLOADED` → answer-key section text present in a text part; `UPLOADED` → answer-key images present as `image_url` parts; `AI_DERIVED` → a text part instructs derivation; `label` and `max_score` appear in an instruction text part; the `response_section` and `answer_key_section` are wrapped in `<resposta>`/`<espelho>` delimiters — compile, not executed
- [ ] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [ ] Test count: 11 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

---

### T7: Add local helpers (`resolve_key_source`, `compute_score`, `build_empty_question_result`) + `EvaluationInputError` to `evaluator.py`

**What**: The deterministic helpers: the per-question key-source flag, the local per-question score sum, the empty-response result, and the missing-enunciado error type.
**Where**: `src/pipeline/evaluator.py`
**Depends on**: T3
**Reuses**: `src/pipeline/evaluator.py` (`KeySource`, `StepFeedback`, `QuestionResult`)

**Requirement**: EVAL-07, EVAL-03

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `resolve_key_source(answer_key_section: str | None) -> KeySource` returns `UPLOADED` when the section is a non-empty string, else `AI_DERIVED`
- [ ] `compute_score(steps: list[StepFeedback]) -> float` returns `sum(s.awarded_points for s in steps)`
- [ ] `EMPTY_RESPONSE_FEEDBACK` module constant holds a pt-BR rationale for an empty response section
- [ ] `build_empty_question_result(label: str, key_source: KeySource, max_score: float) -> QuestionResult` returns a `QuestionResult` with `score = 0.0`, empty `steps`, `feedback == EMPTY_RESPONSE_FEEDBACK`, and `derived_answer = None`
- [ ] `EvaluationInputError(Exception)` defined with a clear pt-BR message for a missing enunciado
- [ ] Unit tests written (in `tests/test_evaluator.py`): 6 test cases — `resolve_key_source(None)` → `AI_DERIVED`; `resolve_key_source("")` → `AI_DERIVED`; `resolve_key_source("text")` → `UPLOADED`; `compute_score` sums `awarded_points`; `compute_score([])` → `0.0`; `build_empty_question_result` yields zero score + pt-BR feedback + preserved `label`/`key_source`/`max_score` — compile, not executed
- [ ] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [ ] Test count: 6 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

---

### T8: Add `grade_questions()` entry point to `evaluator.py`

**What**: `grade_questions()` — the public Stage 2 entry point: validate the enunciado, loop the confirmed questions (short-circuiting empty responses), resolve the key source and model, build messages, call `03-gateway`'s `complete()` once per non-empty question, and aggregate the per-question results into an `EvaluationResult`.
**Where**: `src/pipeline/evaluator.py`
**Depends on**: T1, T2, T3, T5, T6, T7
**Reuses**: `src/gateway/client.py` (`GatewayClient.complete`), `resolve_grader_model` (T5), `build_messages` (T6), `resolve_key_source`/`compute_score`/`build_empty_question_result` (T7), `QuestionGradingResponse`/`QuestionResult`/`EvaluationResult` (T3), `QuestionInput` (T2), `EnunciadoInput` (T1)

**Requirement**: EVAL-01, EVAL-03, EVAL-06, EVAL-07

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `async grade_questions(*, questions: list[QuestionInput], enunciado: EnunciadoInput, student_image_data_urls: list[str], answer_key_image_data_urls: list[str] | None, client: GatewayClient, settings: Settings | None = None, supports_structured_outputs: bool = False) -> EvaluationResult` is defined
- [ ] Raises `EvaluationInputError` when `enunciado` is `None` (before any other work)
- [ ] For each question with an empty `response_section` (whitespace-only), appends `build_empty_question_result(...)` and does **not** call `client.complete` for it
- [ ] For each non-empty question, resolves `key_source` and the model, calls `build_messages`, and invokes `client.complete(messages, model=<resolved>, response_model=QuestionGradingResponse, supports_structured_outputs=<flag>)`
- [ ] Composes each `QuestionResult` with `key_source` (deterministic), `derived_answer` (passed through), `score = compute_score(steps)`, `max_score`, and the model's `steps`/`feedback`
- [ ] Aggregates `EvaluationResult` with `total_score = sum(question scores)` and `total_max_score = sum(max_score)`
- [ ] Unit tests written (in `tests/test_evaluator.py`, mocking `GatewayClient.complete` with `AsyncMock`): 8 test cases — two questions → two separate `QuestionResult`s; empty `response_section` → zero-score result and `complete()` not called for it; uploaded key → `key_source == UPLOADED`, `derived_answer is None`, `complete()` called with `response_model=QuestionGradingResponse` and the resolved model; no key → `key_source == AI_DERIVED` and `derived_answer` passed through from the model; per-question `score` equals the local sum of `awarded_points`; `total_score` equals the sum of per-question scores; `supports_structured_outputs` forwarded to `complete()`; `complete()` called exactly once per non-empty question — compile, not executed
- [ ] Build gate passes: `python -m compileall -q src tests && mypy src tests && pytest --collect-only -q`
- [ ] Test count: 8 test cases declared (no silent deletions)

**Tests**: unit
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
- [ ] Executed count matches the 55 unit tests authored (7 + 6 + 7 + 7 + 3 + 11 + 6 + 8), no deletions or skips
- [ ] Each fix is its own atomic commit; no test weakened, skipped, or deleted

**Tests**: run-only
**Gate**: test-unit

---

### T10: Full-suite run and count reconciliation

**What**: Run the full suite plus lint once; reconcile executed vs authored counts.
**Where**: project test suite
**Depends on**: T9
**Reuses**: Gate Check Commands (`test-all`)

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `pytest -q && ruff check . && ruff format --check .` exits 0
- [ ] Executed count = 55 (total authored across dev tasks); every skip justified

**Tests**: run-only
**Gate**: test-all

---

## Phase Execution Map

```
Phase 1 → Phase 2 → Phase 3 (Test Execution)

Phase 1:  T1 -> T2
          T1 -> T3
          T2 -> T3
Phase 2:  T4 -> T6
          T5 -> T8
          T6 -> T8
          T7 -> T8
Phase 3:  T9 -> T10
```

Execution is strictly sequential - there is no intra-phase parallelism. A single agent works one task at a time, in order.

---

## Diagram-Definition Cross-Check

| Task | Depends On (task body) | Diagram Shows | Status |
| --- | --- | --- | --- |
| T1 | None | (start) | ✅ Match |
| T2 | T1 | T1 → T2 | ✅ Match |
| T3 | T1, T2 | T1 → T3, T2 → T3 | ✅ Match |
| T4 | T3 | (cross-phase, not drawn) | ✅ Match |
| T5 | T1 | (cross-phase, not drawn) | ✅ Match |
| T6 | T1, T2, T4 | T4 → T6 (T1, T2 cross-phase) | ✅ Match |
| T7 | T3 | (cross-phase, not drawn) | ✅ Match |
| T8 | T5, T6, T7 (T1, T2, T3 cross-phase) | T5 → T8, T6 → T8, T7 → T8 | ✅ Match |
| T9 | T8 | (cross-phase, not drawn) | ✅ Match |
| T10 | T9 | T9 → T10 | ✅ Match |

---

## Test Co-location Validation

| Task | Code Layer Created/Modified | Matrix Requires | Task Says | Status |
| --- | --- | --- | --- | --- |
| T1: `KeySource` + `EnunciadoSource` + `EnunciadoInput` | enums & enunciado input | unit | unit | ✅ OK |
| T2: `QuestionInput` | per-question input | unit | unit | ✅ OK |
| T3: `StepFeedback` + `QuestionGradingResponse` + `QuestionResult` + `EvaluationResult` | result schema | unit | unit | ✅ OK |
| T4: `SYSTEM_PROMPT` | prompt | unit | unit | ✅ OK |
| T5: `resolve_grader_model` | model resolution | unit | unit | ✅ OK |
| T6: `build_messages` | message builder | unit | unit | ✅ OK |
| T7: `resolve_key_source`/`compute_score`/`build_empty_question_result` | local helpers | unit | unit | ✅ OK |
| T8: `grade_questions` | orchestration | unit | unit | ✅ OK |
| T9 | (no code layer) | run-only | run-only | ✅ OK |
| T10 | (no code layer) | run-only | run-only | ✅ OK |
