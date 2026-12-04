# Stage 2 Pedagogical Evaluation Tasks

## Execution Protocol (MANDATORY -- do not skip)

Implement these tasks with the `tlc-spec-driven` skill: **activate it by name and follow its Execute flow and Critical Rules.** Do not search for skill files by filesystem path. The skill is the source of truth for the full flow (per-task cycle, sub-agent delegation, adequacy review, Verifier, discrimination sensor).

**If the skill cannot be activated, STOP and tell the user - do not proceed without it.**

---

**Design**: `.specs/features/06-evaluation/design.md`
**Status**: Draft

---

> **Deferred requirements (NO tasks — do not build in this feature).** Essay grading (EVAL-09..EVAL-14) and the text-only grading toggle (EVAL-15) are P2 and deferred per `AGENTS.md` ("Question grading is the MVP"). `ESSAY_GRADER_MODEL` and the Vunesp rubric remain unbuilt; `essay_grader_model` is already declared in `02-core` `Settings` for a future feature. This feature builds only the P1 question-grading scope (EVAL-01..EVAL-08).

---

## Test Coverage Matrix

> Generated from `AGENTS.md` (project guidelines: pytest + mypy + ruff; tests authored in every task, executed only in the final Test Execution phase) and the spec. `GatewayClient.complete` is mocked (`AsyncMock`); no live model calls, no network. All tests co-located in `tests/test_evaluator.py`.

| Code Layer | Required Test Type | Coverage Expectation | Location Pattern | Run Command (used only in the Test Execution phase) |
| --- | --- | --- | --- | --- |
| Enums & input model (`KeySource`, `EnunciadoSource`, `EnunciadoInput`) | unit | EVAL-05 (key-source flag values), EVAL-06/07/08 (enunciado modes) + the missing-enunciado edge (TEXT empty / FILE empty / embedded valid) | `tests/test_evaluator.py` | `pytest -q -m "not integration"` |
| Result schema (`StepFeedback`, `GradingResponse`, `GradingResult`) | unit | EVAL-03 (score/steps/feedback shape), EVAL-05 (`derived_answer` optional) + JSON round-trip + invalid-input errors | `tests/test_evaluator.py` | `pytest -q -m "not integration"` |
| Prompt (`SYSTEM_PROMPT`) | unit | EVAL-01 (step-by-step; derivations/units/concepts), EVAL-03 (proportional credit, pt-BR JSON), EVAL-04 (derive when no key) | `tests/test_evaluator.py` | `pytest -q -m "not integration"` |
| Model resolution (`resolve_grader_model`) | unit | EVAL-01 config-driven `stem_grader_model` + fail-fast when unset | `tests/test_evaluator.py` | `pytest -q -m "not integration"` |
| Message builder (`build_messages`) | unit | EVAL-02 (key images in payload), EVAL-06 (text), EVAL-07 (file images), EVAL-08 (embedded instruction) + student original always present + max_score | `tests/test_evaluator.py` | `pytest -q -m "not integration"` |
| Local helpers (`resolve_key_source`, `compute_total_score`, `build_empty_result`) | unit | EVAL-05 (deterministic flag), EVAL-03 (local total) + empty-transcription edge | `tests/test_evaluator.py` | `pytest -q -m "not integration"` |
| Orchestration (`grade_question`) | unit | EVAL-01/03/04/05 1:1 + empty-transcription + missing-enunciado + `supports_structured_outputs` forwarding (gateway mocked) | `tests/test_evaluator.py` | `pytest -q -m "not integration"` |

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

### Phase 1: Schema, prompt & model resolution

**Worker profile**: judgement

The data contract (enums, input model, result schemas), the pt-BR pedagogical grading prompt, and the config-driven grader-model resolver. This is EVAL-03/05 (schemas), EVAL-01/03/04 (prompt directives), and EVAL-01 (model selection).

```
T1 -> T2
T2 -> T3
T1 -> T4
```

### Phase 2: Message building & orchestration

**Worker profile**: judgement

The multimodal message builder (all three enunciado modes, answer-key images vs derive instruction, student originals), the deterministic local helpers, and the `grade_question()` entry point that ties them to `03-gateway`'s `complete()`. This is EVAL-02/06/07/08 (message builder), EVAL-03/05 (helpers), and EVAL-01/03/04/05 (orchestration).

```
T5 -> T7
T6 -> T7
```

### Phase 3: Test Execution

**Worker profile**: test-execution

Reserved final phase. The only place tests are executed.

```
T8 -> T9
```

---

## Task Breakdown

### T1: Add `KeySource`, `EnunciadoSource` + `EnunciadoInput` to `evaluator.py`

**What**: Create `src/pipeline/evaluator.py` with the answer-key source enum, the enunciado source enum, and the enunciado input model (with mode validation for the three sources).
**Where**: `src/pipeline/evaluator.py`
**Depends on**: None
**Reuses**: `src/pipeline/__init__.py` (package marker already created by `05-transcription`); `pydantic.BaseModel`/`Field`/`model_validator` (same pattern as `05-transcription`'s models)

**Requirement**: EVAL-05 (key-source flag values), EVAL-06, EVAL-07, EVAL-08 (enunciado modes + missing-enunciado rejection)

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `KeySource(str, Enum)` defined with `UPLOADED = "uploaded"` and `AI_DERIVED = "ai_derived"`
- [ ] `EnunciadoSource(str, Enum)` defined with `TEXT = "text"`, `FILE = "file"`, `EMBEDDED = "embedded"`
- [ ] `EnunciadoInput(BaseModel)` defined with `source: EnunciadoSource`, `text: str | None = None`, and `image_data_urls: list[str]` defaulting to `[]`
- [ ] `@model_validator(mode="after")` raises a Pydantic `ValidationError` (pt-BR message) when `source == TEXT` and `text` is empty, and when `source == FILE` and `image_data_urls` is empty; `EMBEDDED` requires neither
- [ ] Unit tests written (in `tests/test_evaluator.py`): 8 test cases — `KeySource` members/values; `EnunciadoSource` members/values; `TEXT` with text valid; `TEXT` with empty text → `ValidationError`; `TEXT` with no text → `ValidationError`; `FILE` with images valid; `FILE` with no images → `ValidationError`; `EMBEDDED` with no text/images valid — compile, not executed
- [ ] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [ ] Test count: 8 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

---

### T2: Add result schemas (`StepFeedback`, `GradingResponse`, `GradingResult`) to `evaluator.py`

**What**: The three result models: the per-step feedback, the model's grading response, and the caller-facing result with the deterministic key-source flag and local total.
**Where**: `src/pipeline/evaluator.py`
**Depends on**: T1
**Reuses**: `src/pipeline/evaluator.py` (`KeySource`), `pydantic.BaseModel`

**Requirement**: EVAL-03, EVAL-05

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `StepFeedback(BaseModel)` defined with `step: int`, `title: str`, `maximum_points: float`, `awarded_points: float`, `rationale: str`
- [ ] `GradingResponse(BaseModel)` defined with `steps: list[StepFeedback]`, `feedback: str`, `derived_answer: str | None = None` (defaults `None`)
- [ ] `GradingResult(BaseModel)` defined with `key_source: KeySource`, `derived_answer: str | None = None`, `total_score: float`, `maximum_score: float`, `steps: list[StepFeedback]`, `feedback: str`
- [ ] `GradingResponse.model_validate_json(...)` parses `{"steps": [{"step": 1, "title": "...", "maximum_points": 2.0, "awarded_points": 1.5, "rationale": "..."}], "feedback": "...", "derived_answer": null}`; `GradingResult` likewise parses the full spec shape
- [ ] Unit tests written (in `tests/test_evaluator.py`): 6 test cases — `StepFeedback` exposes its five fields; `GradingResponse` round-trips the spec JSON shape; `GradingResponse.derived_answer` defaults to `None`; `GradingResult` round-trips the full shape; `GradingResult.derived_answer` defaults to `None`; a `GradingResponse` missing `steps` raises a Pydantic `ValidationError` — compile, not executed
- [ ] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [ ] Test count: 6 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

---

### T3: Add pt-BR `SYSTEM_PROMPT` to `evaluator.py`

**What**: The pt-BR pedagogical grading system prompt encoding the step-by-step, units/derivation/conceptual-accuracy, proportional-credit, and pt-BR-JSON directives.
**Where**: `src/pipeline/evaluator.py`
**Depends on**: T2
**Reuses**: `src/pipeline/evaluator.py` (`GradingResponse`/`StepFeedback` field names, referenced by value not re-typed)

**Requirement**: EVAL-01, EVAL-03, EVAL-04

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `SYSTEM_PROMPT` is a pt-BR string (no English) instructing the model to: grade step by step, enumerating steps `[E01]`, `[E02]`, …; verify math/science derivations, units, and conceptual accuracy; award proportional partial credit per step; and return pt-BR JSON `{steps, feedback, derived_answer}`
- [ ] The prompt instructs that `derived_answer` is filled only when no answer key is supplied (derive the correct answer then grade against it)
- [ ] The prompt references the `steps`/`feedback`/`derived_answer` field names and the pt-BR requirement for rationale and feedback
- [ ] Unit tests written (in `tests/test_evaluator.py`): 6 test cases — `SYSTEM_PROMPT` is non-empty and pt-BR; prompt instructs step-by-step grading with `[E01]` enumeration; prompt instructs verifying derivations, units, and conceptual accuracy; prompt instructs proportional partial credit; prompt instructs the JSON shape (`steps`/`feedback`/`derived_answer`) in pt-BR; prompt instructs deriving the correct answer when no key is supplied — compile, not executed
- [ ] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [ ] Test count: 6 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

---

### T4: Add `resolve_grader_model()` + `EvaluationConfigError` to `evaluator.py`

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
- [ ] Build gate passes: `python -m compileall -q src tests && mypy src tests && pytest --collect-only -q`
- [ ] Test count: 3 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: build

---

### T5: Add `build_messages()` to `evaluator.py`

**What**: `build_messages()` — assemble the multimodal message list (system prompt + user text/image parts) from the transcription, student colour originals, enunciado mode, and answer-key presence.
**Where**: `src/pipeline/evaluator.py`
**Depends on**: T1, T3
**Reuses**: `src/pipeline/evaluator.py` (`SYSTEM_PROMPT`, `EnunciadoInput`, `EnunciadoSource`), `src/pipeline/transcriber.py` (`Transcription`)

**Requirement**: EVAL-02, EVAL-06, EVAL-07, EVAL-08

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `build_messages(*, transcription: Transcription, student_image_data_urls: list[str], enunciado: EnunciadoInput, answer_key_data_urls: list[str] | None, max_score: float) -> list[dict]` is defined
- [ ] Returns a system message `{"role": "system", "content": SYSTEM_PROMPT}` followed by a user message whose `content` is a list of text/image parts
- [ ] Emits a pt-BR instruction text part carrying `max_score`, then a text part with the transcription formatted as `[L{numero:02d}] {texto}` per line (via a private `_format_transcription`)
- [ ] Emits the student colour originals as `image_url` parts (always, for P1), preceded by a pt-BR label text part
- [ ] Enunciado `TEXT` → a text part with the enunciado text; `FILE` → a pt-BR label text part plus `image_url` parts for each enunciado image; `EMBEDDED` → a pt-BR text part instructing extraction from the transcription + original image
- [ ] Answer key present → a pt-BR label text part plus `image_url` parts for each key image; absent (`None`/empty) → a pt-BR text part instructing derivation (fill `derived_answer`)
- [ ] Unit tests written (in `tests/test_evaluator.py`, building `Transcription` fixtures in-test): 10 test cases — first message is `role="system"` with `content == SYSTEM_PROMPT`; second message is `role="user"` with a list `content`; transcription text appears with `[L01]`-style line numbers; `TEXT` mode → enunciado text present in a text part; `FILE` mode → enunciado images present as `image_url` parts; `EMBEDDED` mode → a text part instructs extraction; answer key present → key images present as `image_url` parts plus a key label; answer key absent → a text part instructs derivation; student originals always present as `image_url` parts; `max_score` appears in an instruction text part — compile, not executed
- [ ] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [ ] Test count: 10 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

---

### T6: Add local helpers (`resolve_key_source`, `compute_total_score`, `build_empty_result`) + `EvaluationInputError` to `evaluator.py`

**What**: The deterministic helpers: the key-source flag, the local total-score sum, the empty-response result, and the missing-enunciado error type.
**Where**: `src/pipeline/evaluator.py`
**Depends on**: T2
**Reuses**: `src/pipeline/evaluator.py` (`KeySource`, `StepFeedback`, `GradingResult`)

**Requirement**: EVAL-05, EVAL-03

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `resolve_key_source(answer_key_data_urls: list[str] | None) -> KeySource` returns `UPLOADED` when the list is non-empty, else `AI_DERIVED`
- [ ] `compute_total_score(steps: list[StepFeedback]) -> float` returns `sum(s.awarded_points for s in steps)`
- [ ] `EMPTY_RESPONSE_FEEDBACK` module constant holds a pt-BR rationale for an empty response
- [ ] `build_empty_result(key_source: KeySource, maximum_score: float) -> GradingResult` returns a `GradingResult` with `total_score = 0.0`, empty `steps`, `feedback == EMPTY_RESPONSE_FEEDBACK`, and `derived_answer = None`
- [ ] `EvaluationInputError(Exception)` defined with a clear pt-BR message for a missing enunciado
- [ ] Unit tests written (in `tests/test_evaluator.py`): 6 test cases — `resolve_key_source(None)` → `AI_DERIVED`; `resolve_key_source([])` → `AI_DERIVED`; `resolve_key_source(["data:..."])` → `UPLOADED`; `compute_total_score` sums `awarded_points`; `compute_total_score([])` → `0.0`; `build_empty_result` yields zero score + pt-BR feedback + `key_source` preserved — compile, not executed
- [ ] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [ ] Test count: 6 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

---

### T7: Add `grade_question()` entry point to `evaluator.py`

**What**: `grade_question()` — the public Stage 2 entry point: validate the enunciado, short-circuit empty transcriptions, resolve the key source and model, build messages, call `03-gateway`'s `complete()`, and compose the `GradingResult`.
**Where**: `src/pipeline/evaluator.py`
**Depends on**: T4, T5, T6
**Reuses**: `src/gateway/client.py` (`GatewayClient.complete`), `resolve_grader_model` (T4), `build_messages` (T5), `resolve_key_source`/`compute_total_score`/`build_empty_result` (T6), `GradingResponse`/`GradingResult` (T2), `EnunciadoInput` (T1)

**Requirement**: EVAL-01, EVAL-03, EVAL-04, EVAL-05

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `async grade_question(*, transcription: Transcription, student_image_data_urls: list[str], enunciado: EnunciadoInput | None, answer_key_data_urls: list[str] | None, max_score: float, client: GatewayClient, settings: Settings | None = None, supports_structured_outputs: bool = False) -> GradingResult` is defined
- [ ] Raises `EvaluationInputError` when `enunciado` is `None` (before any other work)
- [ ] Empty `transcription.linhas` → returns `build_empty_result(resolve_key_source(...), max_score)` without calling `client.complete`
- [ ] Otherwise resolves `key_source` and the model, calls `build_messages`, and invokes `client.complete(messages, model=<resolved>, response_model=GradingResponse, supports_structured_outputs=<flag>)`
- [ ] Composes the `GradingResult` with `key_source` (deterministic), `derived_answer` (passed through), `total_score = compute_total_score(steps)`, `maximum_score = max_score`, and the model's `steps`/`feedback`
- [ ] Unit tests written (in `tests/test_evaluator.py`, mocking `GatewayClient.complete` with `AsyncMock`): 7 test cases — empty transcription → zero-score result and `complete()` never called; uploaded key → `key_source == UPLOADED`, `derived_answer is None`, `complete()` called with `response_model=GradingResponse` and the resolved model; no key → `key_source == AI_DERIVED` and `derived_answer` passed through from the model; `total_score` equals the local sum of `awarded_points`; missing enunciado (`None`) → `EvaluationInputError`; `supports_structured_outputs` forwarded to `complete()`; `maximum_score` echoed in the result — compile, not executed
- [ ] Build gate passes: `python -m compileall -q src tests && mypy src tests && pytest --collect-only -q`
- [ ] Test count: 7 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: build

---

### T8: Run unit tests and fix failures

**What**: Execute the unit suite; triage and fix every failure.
**Where**: project test suite (fixes touch only files implicated by a failure)
**Depends on**: T7
**Reuses**: Gate Check Commands (`test-unit`)

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `pytest -q -m "not integration"` exits 0
- [ ] Executed count matches the 46 unit tests authored (8 + 6 + 6 + 3 + 10 + 6 + 7), no deletions or skips
- [ ] Each fix is its own atomic commit; no test weakened, skipped, or deleted

**Tests**: run-only
**Gate**: test-unit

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

- [ ] `pytest -q && ruff check . && ruff format --check .` exits 0
- [ ] Executed count = 46 (total authored across dev tasks); every skip justified

**Tests**: run-only
**Gate**: test-all

---

## Phase Execution Map

```
Phase 1 → Phase 2 → Phase 3 (Test Execution)

Phase 1:  T1, T2, T3, T4
Phase 2:  T5, T6, T7
Phase 3:  T8, T9
```

Execution is strictly sequential - there is no intra-phase parallelism. A single agent works one task at a time, in order.

---

## Diagram-Definition Cross-Check

| Task | Depends On (task body) | Diagram Shows | Status |
| --- | --- | --- | --- |
| T1 | None | (start) | ✅ Match |
| T2 | T1 | T1 → T2 | ✅ Match |
| T3 | T2 | T2 → T3 | ✅ Match |
| T4 | T1 | T1 → T4 | ✅ Match |
| T5 | T1, T3 | (cross-phase, not drawn) | ✅ Match |
| T6 | T2 | (cross-phase, not drawn) | ✅ Match |
| T7 | T4, T5, T6 | T5 → T7, T6 → T7 (T4 cross-phase) | ✅ Match |
| T8 | T7 | (cross-phase, not drawn) | ✅ Match |
| T9 | T8 | T8 → T9 | ✅ Match |

---

## Test Co-location Validation

| Task | Code Layer Created/Modified | Matrix Requires | Task Says | Status |
| --- | --- | --- | --- | --- |
| T1: `KeySource` + `EnunciadoSource` + `EnunciadoInput` | enums & input model | unit | unit | ✅ OK |
| T2: `StepFeedback` + `GradingResponse` + `GradingResult` | result schema | unit | unit | ✅ OK |
| T3: `SYSTEM_PROMPT` | prompt | unit | unit | ✅ OK |
| T4: `resolve_grader_model` | model resolution | unit | unit | ✅ OK |
| T5: `build_messages` | message builder | unit | unit | ✅ OK |
| T6: `resolve_key_source`/`compute_total_score`/`build_empty_result` | local helpers | unit | unit | ✅ OK |
| T7: `grade_question` | orchestration | unit | unit | ✅ OK |
| T8 | (no code layer) | run-only | run-only | ✅ OK |
| T9 | (no code layer) | run-only | run-only | ✅ OK |
