# Stage 1 Diplomatic Transcription Tasks

## Execution Protocol (MANDATORY -- do not skip)

Implement these tasks with the `tlc-spec-driven` skill: **activate it by name and follow its Execute flow and Critical Rules.** Do not search for skill files by filesystem path. The skill is the source of truth for the full flow (per-task cycle, sub-agent delegation, adequacy review, Verifier, discrimination sensor).

**If the skill cannot be activated, STOP and tell the user - do not proceed without it.**

---

**Design**: none — 05-transcription is a Medium feature; no separate `design.md` is warranted. Design decisions are recorded inline below and in each task.

**Status**: Draft

---

## Inline design decisions

- **Module & API**: one module `src/pipeline/transcriber.py` with two Pydantic models (`TranscriptionLine`, `Transcription`), three module constants (`SYSTEM_PROMPT`, `RASURA_MARKER`, `ILEGIVEL_MARKER`), and four functions (`resolve_ocr_model`, `build_messages`, `compute_total_linhas_validas`, `transcribe`). `src/pipeline/__init__.py` is an empty package marker. Downstream (`06-evaluation`, `07-persistence`, `09-api`) imports via `from src.pipeline.transcriber import Transcription, transcribe`.
- **Input contract**: `transcribe()` accepts one or more **enhanced** grayscale CLAHE data URLs from `04-vision` (`ProcessedImageDataUrls.enhanced`). Stage 1 OCR consumes the enhanced derivative; Stage 2 consumes the colour original (per 04-vision's decided contract).
- **Schema**: `TranscriptionLine(numero: int, texto: str)`; `Transcription(linhas: list[TranscriptionLine], total_linhas_validas: int, observacoes_visuais: list[str])`. The `response_model` handed to the gateway is `Transcription`, so the gateway derives the JSON schema at call time via `model_json_schema()`.
- **Line labeling**: the system prompt instructs the model to enumerate physical lines `[L01]`, `[L02]`, …; `numero` is the authoritative 1-based index and `texto` is the verbatim line content (no label prefix). The `[L0N]` label is the enumeration mechanism, not a field.
- **Markers — DECIDED**: `RASURA_MARKER = "[RASURA]"` and `ILEGIVEL_MARKER = "[ILEGÍVEL]"` are module constants referenced by the prompt. The model returns them inline inside `texto` (e.g. `"resposta [RASURA] errada"`).
- **`total_linhas_validas` — DECIDED (computed locally)**: derived by the transcriber from the parsed `linhas`, never trusted from the model (the model may hallucinate a wrong count). A line is valid iff it is non-blank AND not fully crossed-out (every whitespace-delimited token is `[RASURA]`) AND not fully illegible (every token is `[ILEGÍVEL]`). Partially crossed-out and partially illegible lines count. The model's own `total_linhas_validas` field is ignored and overwritten.
- **Model selection**: `resolve_ocr_model()` reads `settings.ocr_model`; when empty, walks `settings.ocr_model_fallbacks` (a comma-separated string added to `02-core`'s `Settings`, e.g. `"google/gemini-4-argon,google/gemini-3.8-flash"`). Raises `TranscriptionConfigError` (a local `Exception` subclass) when nothing resolves.
- **Structured outputs**: `transcribe()` calls `GatewayClient.complete(..., response_model=Transcription, supports_structured_outputs=<flag>)`. The flag defaults to `False` (the gateway's `json_object` fallback, its decided default) and is overridable; local Pydantic v2 validation runs on both paths inside the gateway.
- **Multi-page**: `transcribe()` issues one `complete()` call per page (preserving per-page physical-line fidelity), merges `linhas` in page order, and renumbers continuously (page 2 starts at `N1 + 1`).
- **Language**: `SYSTEM_PROMPT` is written in pt-BR (per `AGENTS.md`). All code, docstrings, comments, logs, and tests are English.

## Open decisions (surface before Execute — do not silently resolve)

1. **`observacoes_visuais` shape**: chosen `list[str]` (empty list when none). A single free-text `str` (or a fixed set of boolean flags) are alternatives. Confirm `list[str]`.
2. **`[L01]` label vs `numero`**: chosen that `numero` is authoritative and `[L01]` is prompt-level enumeration. If the label must literally appear in `texto`, the schema/normalization changes.

## Test Coverage Matrix

> Generated from `AGENTS.md` (project guidelines: pytest + mypy + ruff; tests authored in every task, executed only in the final Test Execution phase) and the spec. `GatewayClient.complete` is mocked (`AsyncMock`); no live model calls, no network. All tests co-located in `tests/test_transcriber.py`.

| Code Layer | Required Test Type | Coverage Expectation | Location Pattern | Run Command (used only in the Test Execution phase) |
| --- | --- | --- | --- | --- |
| Transcription schema (`TranscriptionLine`, `Transcription`) | unit | TRSC-05 1:1 schema shape; JSON round-trip via `model_validate_json`; invalid item → Pydantic `ValidationError` | `tests/test_transcriber.py` | `pytest -q -m "not integration"` |
| Prompt & markers (`SYSTEM_PROMPT`, `RASURA_MARKER`, `ILEGIVEL_MARKER`) | unit | TRSC-01..04 directives present (line-by-line `[L01]`, verbatim, `[RASURA]`, `[ILEGÍVEL]`); pt-BR; markers exact | `tests/test_transcriber.py` | `pytest -q -m "not integration"` |
| Model resolution (`resolve_ocr_model`) | unit | TRSC-06 + config-driven `ocr_model_fallbacks` chain + fail-fast when nothing resolves | `tests/test_transcriber.py` | `pytest -q -m "not integration"` |
| Message builder (`build_messages`) | unit | Correct multimodal message shape (system + user image data URL) | `tests/test_transcriber.py` | `pytest -q -m "not integration"` |
| Validity computation (`compute_total_linhas_validas`) | unit | TRSC-05 + both listed edge cases (blank, empty) + success criteria (blank/fully-crossed-out excluded, partial counted) | `tests/test_transcriber.py` | `pytest -q -m "not integration"` |
| Orchestration (`transcribe`) | unit | TRSC-01/05/06 1:1 + multi-page renumbering + verbatim pass-through + local total (model value ignored) | `tests/test_transcriber.py` | `pytest -q -m "not integration"` |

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

### Phase 1: Schema, prompt & model selection

**Worker profile**: judgement

The transcription data contract, the pt-BR diplomatic system prompt (with the `[RASURA]`/`[ILEGÍVEL]` markers), and the config-driven OCR model resolver. This is TRSC-01..04 (prompt directives), TRSC-05 (schema), and TRSC-06 (model selection).

```
T1 -> T2
T1 -> T3
```

### Phase 2: Message building & transcription

**Worker profile**: judgement

The multimodal message builder, the local `total_linhas_validas` computation, and the `transcribe()` entry point that ties them to `03-gateway`'s `complete()`. This is TRSC-01, TRSC-05, TRSC-06 plus the multi-page edge case.

```
T4 -> T6
T5 -> T6
```

### Phase 3: Test Execution

**Worker profile**: test-execution

Reserved final phase. The only place tests are executed.

```
T7 -> T8
```

---

## Task Breakdown

### T1: Create `src/pipeline` package + Pydantic models (`TranscriptionLine`, `Transcription`)

**What**: Create the `src/pipeline` package and the two Pydantic v2 models that define the transcription contract: `TranscriptionLine(numero, texto)` and `Transcription(linhas, total_linhas_validas, observacoes_visuais)`.
**Where**: `src/pipeline/transcriber.py`
**Depends on**: None
**Reuses**: 01-platform scaffolding (`pyproject.toml` with `pydantic` dependency, `src/__init__.py`); `pydantic.BaseModel` (same pattern as `03-gateway`'s caller-supplied `response_model`)

**Requirement**: TRSC-05

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `src/pipeline/__init__.py` empty package marker exists
- [ ] `TranscriptionLine(BaseModel)` defined with `numero: int` and `texto: str`
- [ ] `Transcription(BaseModel)` defined with `linhas: list[TranscriptionLine]`, `total_linhas_validas: int`, and `observacoes_visuais: list[str]` (default empty list)
- [ ] `Transcription.model_validate_json(...)` parses the exact spec shape `{"linhas": [{"numero": 1, "texto": "..."}], "total_linhas_validas": N, "observacoes_visuais": [...]}`
- [ ] Unit tests written (in `tests/test_transcriber.py`): 4 test cases — `TranscriptionLine` exposes `numero:int`/`texto:str` and validates a valid instance; `Transcription` exposes the three fields with `observacoes_visuais` defaulting to `[]`; `model_validate_json` round-trips the spec JSON shape; an item with a missing/ill-typed `numero` raises a Pydantic `ValidationError` — compile, not executed
- [ ] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [ ] Test count: 4 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

---

### T2: Add pt-BR `SYSTEM_PROMPT` + markers to `transcriber.py`

**What**: The pt-BR diplomatic system prompt and the two marker constants `RASURA_MARKER` / `ILEGIVEL_MARKER` that the prompt references.
**Where**: `src/pipeline/transcriber.py`
**Depends on**: T1
**Reuses**: `src/pipeline/transcriber.py` (module/package, schema field names from T1)

**Requirement**: TRSC-01, TRSC-02, TRSC-03, TRSC-04

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `RASURA_MARKER = "[RASURA]"` and `ILEGIVEL_MARKER = "[ILEGÍVEL]"` module constants defined
- [ ] `SYSTEM_PROMPT` is a pt-BR string (no English) instructing the model to: transcribe line by line matching the physical lines, enumerating each `[L01]`, `[L02]`, …; preserve every spelling, accentuation, punctuation, capitalization, and hyphenation error verbatim (never auto-correct); mark crossed-out words with the `RASURA_MARKER`; mark illegible words with the `ILEGIVEL_MARKER`; and return JSON with `linhas` (`numero`/`texto`), `total_linhas_validas`, and `observacoes_visuais`
- [ ] The prompt references `RASURA_MARKER` and `ILEGIVEL_MARKER` by value (not hardcoded duplicates)
- [ ] Unit tests written (in `tests/test_transcriber.py`): 5 test cases — `SYSTEM_PROMPT` is non-empty and pt-BR; prompt instructs physical-line enumeration with `[L01]`/`[L02]` labels; prompt mandates verbatim preservation (spelling/accentuation/punctuation/capitalization/hyphenation); prompt mandates `[RASURA]` for crossed-out and `[ILEGÍVEL]` for illegible text; `RASURA_MARKER == "[RASURA]"` and `ILEGIVEL_MARKER == "[ILEGÍVEL]"` and both appear in the prompt — compile, not executed
- [ ] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [ ] Test count: 5 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

---

### T3: Add `resolve_ocr_model()` + `TranscriptionConfigError`

**What**: The config-driven OCR model resolver: read `OCR_MODEL` from settings, falling back through the config-driven `ocr_model_fallbacks` chain, failing fast when nothing resolves.
**Where**: `src/pipeline/transcriber.py`
**Depends on**: T1
**Reuses**: `src/core/config.py` (`Settings`, `get_settings`, incl. the `ocr_model_fallbacks` field added by `02-core`)

**Requirement**: TRSC-06

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `TranscriptionConfigError(Exception)` defined with a clear message naming the missing `OCR_MODEL`
- [ ] `resolve_ocr_model(settings: Settings | None = None) -> str` returns `settings.ocr_model` when non-empty, else the first non-empty entry of the comma-separated `settings.ocr_model_fallbacks` (split on `,`, whitespace-trimmed)
- [ ] Raises `TranscriptionConfigError` when `settings.ocr_model` is empty and `ocr_model_fallbacks` yields no non-empty entry
- [ ] Unit tests written (in `tests/test_transcriber.py`, using a `Settings` built in-test, no network): 4 test cases — non-empty `ocr_model` returned as-is; empty `ocr_model` → first `ocr_model_fallbacks` entry; multi-entry fallback chain skips blank entries (e.g. `"a,, b"` → `a`); empty model + empty fallbacks → `TranscriptionConfigError` — compile, not executed
- [ ] Build gate passes: `python -m compileall -q src tests && mypy src tests && pytest --collect-only -q`
- [ ] Test count: 4 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: build

---

### T4: Add `build_messages()` to `transcriber.py`

**What**: `build_messages()` — construct the multimodal message list (system prompt + one enhanced image data URL) for a single page.
**Where**: `src/pipeline/transcriber.py`
**Depends on**: T2
**Reuses**: `src/pipeline/transcriber.py` (`SYSTEM_PROMPT`)

**Requirement**: TRSC-01

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `build_messages(enhanced_data_url: str) -> list[dict]` returns a system message (`{"role": "system", "content": SYSTEM_PROMPT}`) followed by a user message carrying the image
- [ ] The user message content is the OpenAI multimodal shape `[{"type": "image_url", "image_url": {"url": <enhanced_data_url>}}]`
- [ ] The enhanced data URL is embedded verbatim (no mutation/truncation)
- [ ] Unit tests written (in `tests/test_transcriber.py`): 4 test cases — first message is `role="system"` with `content == SYSTEM_PROMPT`; second message is `role="user"`; user content is an `image_url` part whose `url` equals the input data URL; the data URL is embedded byte-for-byte — compile, not executed
- [ ] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [ ] Test count: 4 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

---

### T5: Add `compute_total_linhas_validas()` + blank/rasura/ilegível helpers

**What**: The local `total_linhas_validas` computation: count lines that are non-blank, not fully crossed-out, and not fully illegible.
**Where**: `src/pipeline/transcriber.py`
**Depends on**: T1
**Reuses**: `src/pipeline/transcriber.py` (`TranscriptionLine`, `RASURA_MARKER`, `ILEGIVEL_MARKER`)

**Requirement**: TRSC-05

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `_is_blank(texto: str) -> bool` returns `True` when `texto.strip() == ""`
- [ ] `_is_fully_rasurada(texto: str) -> bool` returns `True` when every whitespace-delimited token of `texto` equals `RASURA_MARKER`
- [ ] `_is_fully_ilegivel(texto: str) -> bool` returns `True` when every whitespace-delimited token of `texto` equals `ILEGIVEL_MARKER`
- [ ] `compute_total_linhas_validas(linhas: list[TranscriptionLine]) -> int` returns the count of lines that are non-blank AND not fully crossed-out AND not fully illegible (partially crossed-out / partially illegible lines count)
- [ ] Unit tests written (in `tests/test_transcriber.py`): 8 test cases — blank line (`""` and whitespace) excluded; fully crossed-out line (`"[RASURA]"` and `"[RASURA] [RASURA]"`) excluded; fully illegible line (`"[ILEGÍVEL]"` and `"[ILEGÍVEL] [ILEGÍVEL]"`) excluded; partially crossed-out line (`"resposta [RASURA] correta"`) counted; partially illegible line (`"resposta [ILEGÍVEL] correta"`) counted; a normal line counted; empty `linhas` → `0`; a mixed list yields the correct total — compile, not executed
- [ ] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [ ] Test count: 8 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

---

### T6: Add `transcribe()` entry point

**What**: `transcribe()` — the public Stage 1 entry point: resolve the OCR model, call `03-gateway`'s `complete()` per page, merge lines with continuous numbering, and overwrite `total_linhas_validas` with the local computation.
**Where**: `src/pipeline/transcriber.py`
**Depends on**: T3, T4, T5
**Reuses**: `src/gateway/client.py` (`GatewayClient.complete`), `resolve_ocr_model` (T3), `build_messages` (T4), `compute_total_linhas_validas` (T5)

**Requirement**: TRSC-01, TRSC-05, TRSC-06

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `async transcribe(enhanced_data_urls: list[str], *, client: GatewayClient, settings: Settings | None = None, supports_structured_outputs: bool = False) -> Transcription` is defined
- [ ] For each page (in order) it builds messages via `build_messages` and calls `client.complete(messages, model=<resolved>, response_model=Transcription, supports_structured_outputs=<flag>)`
- [ ] Multi-page `linhas` are merged in page order and renumbered continuously (page 2 lines start at `N1 + 1`); a single page keeps 1-based numbering
- [ ] `total_linhas_validas` is recomputed via `compute_total_linhas_validas` over the merged `linhas` (the model's own value is ignored)
- [ ] `linhas` contents are returned verbatim (no auto-correction) and `observacoes_visuais` are passed through
- [ ] Unit tests written (in `tests/test_transcriber.py`, mocking `GatewayClient.complete` with `AsyncMock`): 5 test cases — single page → one `complete()` call with the resolved model + `response_model=Transcription`, result returned; two pages → two calls in order and continuous numbering (page 2 starts at `N1+1`); `total_linhas_validas` recomputed locally (a wrong model value is overridden); a deliberate spelling error in the model's `texto` is passed through unchanged; `supports_structured_outputs` is forwarded to `complete()` — compile, not executed
- [ ] Build gate passes: `python -m compileall -q src tests && mypy src tests && pytest --collect-only -q`
- [ ] Test count: 5 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: build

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

- [ ] `pytest -q -m "not integration"` exits 0
- [ ] Executed count matches the 30 unit tests authored (4 + 5 + 4 + 4 + 8 + 5), no deletions or skips
- [ ] Each fix is its own atomic commit; no test weakened, skipped, or deleted

**Tests**: run-only
**Gate**: test-unit

---

### T8: Full-suite run and count reconciliation

**What**: Run the full suite plus lint once; reconcile executed vs authored counts.
**Where**: project test suite
**Depends on**: T7
**Reuses**: Gate Check Commands (`test-all`)

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `pytest -q && ruff check . && ruff format --check .` exits 0
- [ ] Executed count = 30 (total authored across dev tasks); every skip justified

**Tests**: run-only
**Gate**: test-all

---

## Phase Execution Map

```
Phase 1 -> Phase 2 -> Phase 3 (Test Execution)

Phase 1:  T1, T2, T3
Phase 2:  T4, T5, T6
Phase 3:  T7, T8
```

Execution is strictly sequential - there is no intra-phase parallelism. A single agent works one task at a time, in order.

---

## Diagram-Definition Cross-Check

| Task | Depends On (task body) | Diagram Shows | Status |
| --- | --- | --- | --- |
| T1 | None | (start) | ✅ Match |
| T2 | T1 | T1 → T2 | ✅ Match |
| T3 | T1 | T1 → T3 | ✅ Match |
| T4 | T2 | (cross-phase, not drawn) | ✅ Match |
| T5 | T1 | (cross-phase, not drawn) | ✅ Match |
| T6 | T3, T4, T5 | T4 → T6, T5 → T6 (T3 cross-phase) | ✅ Match |
| T7 | T6 | (cross-phase, not drawn) | ✅ Match |
| T8 | T7 | T7 → T8 | ✅ Match |

---

## Test Co-location Validation

| Task | Code Layer Created/Modified | Matrix Requires | Task Says | Status |
| --- | --- | --- | --- | --- |
| T1: `TranscriptionLine` + `Transcription` | transcription schema | unit | unit | ✅ OK |
| T2: `SYSTEM_PROMPT` + markers | prompt & markers | unit | unit | ✅ OK |
| T3: `resolve_ocr_model` | model resolution | unit | unit | ✅ OK |
| T4: `build_messages` | message builder | unit | unit | ✅ OK |
| T5: `compute_total_linhas_validas` | validity computation | unit | unit | ✅ OK |
| T6: `transcribe` | orchestration | unit | unit | ✅ OK |
| T7 | (no code layer) | run-only | run-only | ✅ OK |
| T8 | (no code layer) | run-only | run-only | ✅ OK |
