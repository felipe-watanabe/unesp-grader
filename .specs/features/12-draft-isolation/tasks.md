# Draft Isolation Tasks

## Execution Protocol (MANDATORY -- do not skip)

Implement these tasks with the `tlc-spec-driven` skill: **activate it by name and follow its Execute flow and Critical Rules.** Do not search for skill files by filesystem path. The skill is the source of truth for the full flow (per-task cycle, sub-agent delegation, adequacy review, Verifier, discrimination sensor).

**If the skill cannot be activated, STOP and tell the user - do not proceed without it.**

---

**Design**: `.specs/features/12-draft-isolation/design.md`
**Status**: Draft

---

## Test Coverage Matrix

> Generated from codebase (`AGENTS.md`, existing `tests/test_transcriber.py`, `tests/test_cache_key.py`, `tests/test_api_routes_transcribe.py`, `tests/test_ui_api_client.py`, `tests/test_ui_models.py`), project guidelines, and spec - confirm before Execute. Guidelines found: `AGENTS.md` (pytest + mypy + ruff; integration marker `@pytest.mark.integration`).

| Code Layer | Required Test Type | Coverage Expectation | Location Pattern | Run Command |
| --- | --- | --- | --- | --- |
| Pipeline transcriber (domain) | unit | Draft rule present/absent per flag; `caixa_isolada` default + multi-page merge; 1:1 to DRFT-02/03/06 | `tests/test_transcriber.py` | `pytest -q -m "not integration"` |
| Cache key | unit | Flag reflected in the key; on/off keys differ | `tests/test_cache_key.py` | `pytest -q -m "not integration"` |
| API route | integration | Flag default + forwarded to pipeline and cache key | `tests/test_api_routes_transcribe.py` | `pytest -q -m integration` |
| UI api_client | unit | `ignore_drafts` form field sent (present/absent) | `tests/test_ui_api_client.py` | `pytest -q -m "not integration"` |
| UI wire models | unit | `caixa_isolada` parsed (True/False/None) | `tests/test_ui_models.py` | `pytest -q -m "not integration"` |
| UI app (Streamlit) | none | compile/build gate only (no Streamlit render tests in repo) | - | compile gate only |

## Gate Check Commands

> Generated from `AGENTS.md` - confirm before Execute.

> **Tests are written in every phase but executed only in the final Test Execution phase.** Gates between phases validate build/compile of src and test sources - they never run a test.

| Gate Level | Where it applies | What it proves | Command |
| --- | --- | --- | --- |
| `compile` | Every dev task (default) | src + test sources build; no test is executed | `python -m compileall -q src tests && mypy src tests` |
| `build` | Last task of each dev phase | Whole project builds + tests collected; no test is executed | `python -m compileall -q src tests && mypy src tests && pytest --collect-only -q` |
| `test-unit` | Test Execution phase only | Unit tests pass | `pytest -q -m "not integration"` |
| `test-full` | Test Execution phase only | Integration tests pass | `pytest -q -m integration` |
| `test-all` | Test Execution phase only (final) | Full suite + lint; executed count reconciles with authored count | `pytest -q && ruff check . && ruff format --check .` |

**Count command:** `pytest --collect-only -q`
**Compile command covers test sources:** yes - `compileall` and `mypy` both take `src tests`.

---

## Execution Plan

Phases are ordered and run sequentially - each phase completes before the next begins, and tasks within a phase execute in order.

### Phase 1: Pipeline core

**Worker profile**: judgement

```
T1
T2
```

### Phase 2: API

**Worker profile**: judgement

```
T3
```

### Phase 3: UI

**Worker profile**: judgement

```
T4 → T6
T5 → T6
```

### Phase 4: Test Execution

**Worker profile**: test-execution

```
T7 → T8 → T9
```

---

## Task Breakdown

### T1: Add draft-ignore filtering and box-isolation report to the transcriber

**What**: Add an `ignore_drafts` flag and a `caixa_isolada` field to the transcription pipeline: a conditional prompt rule, the model field, and the plumbing through `build_messages` and `transcribe`.
**Where**: `src/pipeline/transcriber.py`
**Depends on**: None
**Reuses**: existing `Transcription`, `SYSTEM_PROMPT`, `TranscriptionLine`, `transcribe`.

**Requirement**: DRFT-02, DRFT-03, DRFT-06

**Tools**:

- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `Transcription.caixa_isolada: bool | None = None` added
- [x] `build_messages(enhanced_data_url, *, ignore_drafts=False)` appends the pt-BR draft-ignore rule and the `caixa_isolada` output field only when the flag is set
- [x] `transcribe(..., ignore_drafts=False)` threads the flag and merges `caixa_isolada` across pages (`all(...)`, `None` when off)
- [x] Unit tests written in `tests/test_transcriber.py` for the rule present/absent, the field default, and the multi-page merge
- [x] Compile gate passes: `python -m compileall -q src tests && mypy src tests` (tests compile, not executed)
- [x] Test count: >= 4 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

**Commit**: `feat(transcriber): add draft-ignore filtering and box-isolation report`

---

### T2: Include the draft flag in the OCR cache key

**What**: Extend `cache_key_for` so the composed key disambiguates transcriptions by `ignore_drafts`.
**Where**: `src/db/cache_key.py`
**Depends on**: None
**Reuses**: existing `cache_key_for` format and docstring.

**Requirement**: DRFT-02

**Tools**:

- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `cache_key_for(..., *, ignore_drafts=False)` appends an unambiguous draft component
- [x] Unit tests written in `tests/test_cache_key.py` asserting the flag appears in the key and on/off keys differ
- [x] Existing `test_key_contains_all_components_in_fixed_order` updated to the new key format (it currently asserts the exact 3-component string)
- [x] Build gate passes: `python -m compileall -q src tests && mypy src tests && pytest --collect-only -q` (last task of phase; tests compile, not executed)
- [x] Test count: >= 2 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: build

**Commit**: `feat(cache): include the draft flag in the OCR cache key`

---

### T3: Thread the ignore-drafts flag through the transcribe endpoint

**What**: Add an `ignore_drafts` form field to `POST /transcribe` and forward it to `run_transcription` and `cache_key_for`.
**Where**: `src/api/routes.py`
**Depends on**: T1, T2
**Reuses**: `run_transcription`, `cache_key_for`, `resolve_ocr_model`.

**Requirement**: DRFT-02

**Tools**:

- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `transcribe(..., ignore_drafts: Annotated[bool, Form()] = False, ...)` accepts the flag
- [x] The flag reaches `run_transcription(...)` and `cache_key_for(...)`
- [x] Integration tests written in `tests/test_api_routes_transcribe.py` covering the default and the forwarded flag
- [x] Build gate passes: `python -m compileall -q src tests && mypy src tests && pytest --collect-only -q` (last task of phase; tests compile, not executed)
- [x] Test count: >= 2 test cases declared (no silent deletions)

**Tests**: integration
**Gate**: build

**Commit**: `feat(api): thread the ignore-drafts flag through the transcribe endpoint`

---

### T4: Send the ignore-drafts flag from the API client

**What**: Add an `ignore_drafts` parameter to `ApiClient.transcribe` and include it in the multipart form.
**Where**: `src/ui/api_client.py`
**Depends on**: None
**Reuses**: existing `transcribe` multipart construction.

**Requirement**: DRFT-02

**Tools**:

- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `transcribe(*, document_type, files, ignore_drafts=False)` adds the form field
- [x] Unit tests written in `tests/test_ui_api_client.py` asserting the field is present when set and absent when omitted
- [x] Compile gate passes: `python -m compileall -q src tests && mypy src tests` (tests compile, not executed)
- [x] Test count: >= 2 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

**Commit**: `feat(ui): send the ignore-drafts flag from the API client`

---

### T5: Mirror the box-isolation field in the UI wire models

**What**: Add `caixa_isolada` to the UI `Transcription` mirror so the UI can read the fallback signal.
**Where**: `src/ui/models.py`
**Depends on**: None
**Reuses**: existing `Transcription` dataclass mirror.

**Requirement**: DRFT-06

**Tools**:

- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `Transcription.caixa_isolada: bool | None = None` added and parsed in `from_dict`
- [x] Unit tests written in `tests/test_ui_models.py` for True/False/None parsing
- [x] Existing `test_transcription_round_trips_nested_lines` and `test_evaluation_request_to_dict_emits_full_envelope_with_nulls` updated to include `caixa_isolada` in the expected dicts (they assert exact `to_dict()` equality)
- [x] Compile gate passes: `python -m compileall -q src tests && mypy src tests` (tests compile, not executed)
- [x] Test count: >= 2 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

**Commit**: `feat(ui): mirror the box-isolation field in the wire models`

---

### T6: Add the ignore-drafts toggle and fallback notice to the response step

**What**: Render the "ignorar rascunhos" checkbox (default on), forward the flag on the response and embedded statement calls (and `False` on the uploaded statement and answer key), and show the notice when `caixa_isolada` is `False`.
**Where**: `src/ui/app.py`
**Depends on**: T4, T5
**Reuses**: `STATE_*` session keys; `_render_response_step`, `_render_statement_step`, `_render_answer_key_step`.

**Requirement**: DRFT-01, DRFT-05, DRFT-06

**Tools**:

- MCP: NONE
- Skill: NONE

**Done when**:

- [x] Checkbox "Ignorar rascunhos (fora da caixa de resposta)" added to the response step with `value=True`
- [x] The checkbox value is forwarded as `ignore_drafts` on the response transcribe and on the embedded "detectar questões" transcribe
- [x] `ignore_drafts=False` is passed on the uploaded statement (FILE) and answer key transcribe calls
- [x] A pt-BR warning is shown when the response or embedded-statement transcription reports `caixa_isolada is False`
- [x] Build gate passes: `python -m compileall -q src tests && mypy src tests && pytest --collect-only -q` (last task of phase; no render tests authored - layer is `none`)
- [x] Test count: 0 new test cases (UI app layer is `none` per the matrix)

**Tests**: none
**Gate**: build

**Commit**: `feat(ui): add the ignore-drafts toggle and fallback notice`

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

- [x] `test-unit` command exits 0: `pytest -q -m "not integration"` (430 passed, 77 deselected)
- [x] Executed count matches the sum of unit tests authored in dev phases (no deletions, no skips)
- [x] Each fix is its own atomic commit; no test weakened, skipped, or deleted (no fixes needed)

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

- [x] `test-full` command exits 0: `pytest -q -m integration` (77 passed, 430 deselected)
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

- [x] `test-all` command exits 0: `pytest -q && ruff check . && ruff format --check .` (507 passed; 63 files formatted)
- [x] Executed count = total authored across all dev tasks; every skip justified (507 executed = 507 collected = 430 unit + 77 integration; 0 skipped)

**Tests**: run-only
**Gate**: test-all

---

## Phase Execution Map

```
Phase 1 → Phase 2 → Phase 3 → Phase 4 (Test Execution)

Phase 1:  T1      T2
Phase 2:  T3
Phase 3:  T4 ──→ T6
          T5 ──→ T6
Phase 4:  T7 ──→ T8 ──→ T9
```

Execution is strictly sequential - there is no intra-phase parallelism. A single agent works one task at a time, in order.

**Batching**: 6 dev tasks total (T1-T6), fitting a single ~7-task batch; execution runs inline with no sub-agents. The Test Execution phase (T7-T9) always runs last as its own batch, then the Verifier.
