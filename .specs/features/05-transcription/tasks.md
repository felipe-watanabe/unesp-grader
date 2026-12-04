# Stage 1 Diplomatic Transcription Tasks

## Execution Protocol (MANDATORY -- do not skip)

Implement these tasks with the `tlc-spec-driven` skill: **activate it by name and follow its Execute flow and Critical Rules.** Do not search for skill files by filesystem path. The skill is the source of truth for the full flow (per-task cycle, sub-agent delegation, adequacy review, Verifier, discrimination sensor).

**If the skill cannot be activated, STOP and tell the user - do not proceed without it.**

---

**Design**: none — 05-transcription is a Medium feature; no separate `design.md` is warranted. Design decisions are recorded inline below and in each task.

**Status**: Draft

---

## Inline design decisions

- **Modules & API**: two modules under `src/pipeline/`. `transcriber.py` owns verbatim transcription — Pydantic models `TranscriptionLine` / `Transcription`, marker constants `RASURA_MARKER` / `ILEGIVEL_MARKER` / `FIGURA_MARKER`, `SYSTEM_PROMPT`, and the functions `resolve_ocr_model`, `build_messages`, `compute_total_linhas_validas`, `transcribe`. `questions.py` owns question structure — Pydantic model `Question`, and the functions `parse_enumeration`, `detect_questions`, `match_sections`. `src/pipeline/__init__.py` is an empty package marker. Downstream (`06-evaluation`, `09-api`) imports via `from src.pipeline.transcriber import Transcription, transcribe` and `from src.pipeline.questions import Question, detect_questions, match_sections`.
- **Document-type agnosticism — DECIDED**: `transcribe()` transcribes any document — statement, student response, or answer key — identically; it takes no document-type parameter. Question detection is a *separate* function the caller (`06-evaluation`) applies only to the statement transcription; `match_sections()` is applied to the response and the answer-key transcriptions. The answer key is therefore just another document this module transcribes (per spec Out-of-Scope: "the answer key is transcribed like any document; it is not graded").
- **Question detection is deterministic — DECIDED (flagged open)**: `detect_questions()` is a local enumeration/string pass over already-transcribed lines — no LLM call. Because the statement is transcribed first, boundary detection by enumeration is a plain text operation. (An LLM-based detector would be more robust to noisy OCR but is not built; see Open decisions.)
- **Input contract**: `transcribe()` accepts one or more **enhanced** grayscale CLAHE data URLs from `04-vision` (`ProcessedImageDataUrls.enhanced`). Stage 1 OCR consumes the enhanced derivative; Stage 2 consumes the colour original (per 04-vision's decided contract). Line numbering is continuous across pages.
- **Schema**: `TranscriptionLine(numero: int, texto: str)`; `Transcription(linhas: list[TranscriptionLine], total_linhas_validas: int, observacoes_visuais: list[str])`. The `response_model` handed to the gateway is `Transcription`, so the gateway derives the JSON schema at call time via `model_json_schema()`.
- **Line labeling**: the system prompt instructs the model to enumerate physical lines `[L01]`, `[L02]`, …; `numero` is the authoritative 1-based index and `texto` is the verbatim line content (no label prefix). The `[L0N]` label is the enumeration mechanism, not a field.
- **Markers — DECIDED**: `RASURA_MARKER = "[RASURA]"`, `ILEGIVEL_MARKER = "[ILEGÍVEL]"`, and `FIGURA_MARKER = "[FIGURA]"` are module constants referenced by the prompt. The model returns them inline inside `texto` (e.g. `"resposta [RASURA] errada"`, `"gráfico [FIGURA] da função"`).
- **`total_linhas_validas` — DECIDED (computed locally)**: derived by the transcriber from the parsed `linhas`, never trusted from the model (the model may hallucinate a wrong count). A line is valid iff it is non-blank AND not fully crossed-out (every whitespace-delimited token is `[RASURA]`) AND not fully illegible (every token is `[ILEGÍVEL]`). Partially crossed-out and partially illegible lines count. The model's own `total_linhas_validas` field is ignored and overwritten.
- **Model selection**: `resolve_ocr_model()` reads `settings.ocr_model`; when empty, walks `settings.ocr_model_fallbacks` (a comma-separated string added to `02-core`'s `Settings`, empty by default; overridable via env/`.env`, e.g. `"deepseek-flash"`). Raises `TranscriptionConfigError` (a local `Exception` subclass) when nothing resolves.
- **Structured outputs**: `transcribe()` calls `GatewayClient.complete(..., response_model=Transcription, supports_structured_outputs=<flag>)`. The flag defaults to `False` (the gateway's `json_object` fallback, its decided default) and is overridable; local Pydantic v2 validation runs on both paths inside the gateway.
- **Multi-page**: `transcribe()` issues one `complete()` call per page (preserving per-page physical-line fidelity), merges `linhas` in page order, and renumbers continuously (page 2 starts at `N1 + 1`).
- **Language**: `SYSTEM_PROMPT` is written in pt-BR (per `AGENTS.md`). All code, docstrings, comments, logs, and tests are English.

## Open decisions (surface before Execute — do not silently resolve)

1. **Question detection mechanism**: chosen a deterministic enumeration pass (`detect_questions`, no LLM call). Alternative: an LLM-based detector for noisy OCR. Confirm deterministic is acceptable for the MVP.
2. **`Question` output schema**: chosen `Question(label: str, texto: str)`; `detect_questions()` returns `list[Question]`. Confirm the field name `texto` (vs `texto_questao`/`enunciado`).
3. **Enumeration grammar (TRSC-08 delimiters)**: chosen numeric `1.` (dot), alphanumeric `1a`/`1b` (optional trailing `.`/`)`), alphabetic `a)` (paren), roman `I.`/`II.` (dot). Confirm whether numeric should also accept `1)` and alphabetic `a.` — the spec examples use `1.` and `a)` only.
4. **`match_sections()` output schema (TRSC-09)**: chosen `dict[str, str]` mapping `label -> section text`. Alternatives: `list[Question]` (reuse), or a dedicated `MatchedSection` model. Confirm, and whether the section text includes the label line or only the body.
5. **Statement vs response/key distinction**: chosen that the caller (not `transcribe()`) decides which transcription to feed `detect_questions()` / `match_sections()`; `transcribe()` stays document-type-agnostic. Confirm no document-type argument is needed.
6. **Leading preamble lines** (statement header before the first enumeration, e.g. "Questões"): chosen to be prepended to the first question's `texto`. Alternative: discarded. Confirm.
7. **Unlabeled-question label value** (edge case "no recognizable enumeration"): chosen `label=""` with `texto` = the whole joined statement. Alternative: a sentinel like `"__UNLABELED__"`. Confirm.
8. **`observacoes_visuais` shape**: chosen `list[str]` (empty list when none). A single free-text `str` (or a fixed set of boolean flags) are alternatives. Confirm `list[str]`.
9. **`[L01]` label vs `numero`**: chosen that `numero` is authoritative and `[L01]` is prompt-level enumeration. If the label must literally appear in `texto`, the schema/normalization changes.

## Test Coverage Matrix

> Generated from `AGENTS.md` (project guidelines: pytest + mypy + ruff; tests authored in every task, executed only in the final Test Execution phase) and the spec. `GatewayClient.complete` is mocked (`AsyncMock`); no live model calls, no network. Question detection and matching are pure string functions — no mocking needed. All transcription tests co-located in `tests/test_transcriber.py`; all question tests in `tests/test_questions.py`.

| Code Layer | Required Test Type | Coverage Expectation | Location Pattern | Run Command (used only in the Test Execution phase) |
| --- | --- | --- | --- | --- |
| Transcription schema (`TranscriptionLine`, `Transcription`) | unit | TRSC-05 1:1 schema shape; JSON round-trip via `model_validate_json`; invalid item → Pydantic `ValidationError` | `tests/test_transcriber.py` | `pytest -q -m "not integration"` |
| Prompt & markers (`SYSTEM_PROMPT`, `RASURA_MARKER`, `ILEGIVEL_MARKER`, `FIGURA_MARKER`) | unit | TRSC-01..04 + TRSC-10 directives present (line-by-line `[L01]`, verbatim, `[RASURA]`, `[ILEGÍVEL]`, `[FIGURA]`); pt-BR; markers exact | `tests/test_transcriber.py` | `pytest -q -m "not integration"` |
| Model resolution (`resolve_ocr_model`) | unit | TRSC-06 + config-driven `ocr_model_fallbacks` chain + fail-fast when nothing resolves | `tests/test_transcriber.py` | `pytest -q -m "not integration"` |
| Enumeration recognition (`Question`, `parse_enumeration`) | unit | TRSC-08: all four enumeration styles (numeric/alphanumeric/alphabetic/roman) recognized; non-enumeration → `None` | `tests/test_questions.py` | `pytest -q -m "not integration"` |
| Question detection (`detect_questions`) | unit | TRSC-07/08: boundary grouping into `{label, texto}`; multi-line bodies; single-unlabeled edge; empty-lines edge | `tests/test_questions.py` | `pytest -q -m "not integration"` |
| Section matching (`match_sections`) | unit | TRSC-09: label matching; multi-line section grouping; out-of-order labels; missing-section edge | `tests/test_questions.py` | `pytest -q -m "not integration"` |
| Message builder (`build_messages`) | unit | Correct multimodal message shape (system + user image data URL) | `tests/test_transcriber.py` | `pytest -q -m "not integration"` |
| Validity computation (`compute_total_linhas_validas`) | unit | TRSC-05 + blank/fully-crossed-out/fully-illegible edges + partial-counted; empty → 0 | `tests/test_transcriber.py` | `pytest -q -m "not integration"` |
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

The transcription data contract, the pt-BR diplomatic system prompt (with the `[RASURA]`/`[ILEGÍVEL]`/`[FIGURA]` markers), and the config-driven OCR model resolver. This is TRSC-01..04 (prompt directives), TRSC-05 (schema), TRSC-06 (model selection), and TRSC-10 (figure marker).

```
T1 -> T2
T1 -> T3
```

### Phase 2: Question detection & matching

**Worker profile**: judgement

The deterministic enumeration recognizer and the two entry points that turn a transcribed statement into `{label, texto}` questions and that match response/answer-key sections to those questions by label. This is TRSC-07, TRSC-08, TRSC-09.

```
T4 -> T5
T4 -> T6
```

### Phase 3: Transcription orchestration

**Worker profile**: judgement

The multimodal message builder, the local `total_linhas_validas` computation, and the `transcribe()` entry point that ties them to `03-gateway`'s `complete()`. This is TRSC-01, TRSC-05, TRSC-06 plus the multi-page edge case.

```
T7 -> T9
T8 -> T9
```

### Phase 4: Test Execution

**Worker profile**: test-execution

Reserved final phase. The only place tests are executed.

```
T10 -> T11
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

### T2: Add pt-BR `SYSTEM_PROMPT` + markers (`RASURA`, `ILEGIVEL`, `FIGURA`) to `transcriber.py`

**What**: The pt-BR diplomatic system prompt and the three marker constants `RASURA_MARKER` / `ILEGIVEL_MARKER` / `FIGURA_MARKER` that the prompt references.
**Where**: `src/pipeline/transcriber.py`
**Depends on**: T1
**Reuses**: `src/pipeline/transcriber.py` (module/package, schema field names from T1)

**Requirement**: TRSC-01, TRSC-02, TRSC-03, TRSC-04, TRSC-10

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `RASURA_MARKER = "[RASURA]"`, `ILEGIVEL_MARKER = "[ILEGÍVEL]"`, and `FIGURA_MARKER = "[FIGURA]"` module constants defined
- [ ] `SYSTEM_PROMPT` is a pt-BR string (no English) instructing the model to: transcribe line by line matching the physical lines, enumerating each `[L01]`, `[L02]`, …; preserve every spelling, accentuation, punctuation, capitalization, and hyphenation error verbatim (never auto-correct); mark crossed-out words with the `RASURA_MARKER`; mark illegible words with the `ILEGIVEL_MARKER`; mark embedded images/drawings with the `FIGURA_MARKER` at their location; and return JSON with `linhas` (`numero`/`texto`), `total_linhas_validas`, and `observacoes_visuais`
- [ ] The prompt references `RASURA_MARKER`, `ILEGIVEL_MARKER`, and `FIGURA_MARKER` by value (not hardcoded duplicates)
- [ ] Unit tests written (in `tests/test_transcriber.py`): 6 test cases — `SYSTEM_PROMPT` is non-empty and pt-BR; prompt instructs physical-line enumeration with `[L01]`/`[L02]` labels; prompt mandates verbatim preservation (spelling/accentuation/punctuation/capitalization/hyphenation); prompt mandates `[RASURA]` for crossed-out and `[ILEGÍVEL]` for illegible text; prompt mandates `[FIGURA]` for embedded images/drawings; the three marker constants equal their exact strings and all appear in the prompt — compile, not executed
- [ ] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [ ] Test count: 6 test cases declared (no silent deletions)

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

### T4: Create `src/pipeline/questions.py` + `Question` + `parse_enumeration()`

**What**: Create the `Question` Pydantic model and `parse_enumeration()`, the enumeration recognizer that maps a line's leading text to a question label for the four styles (numeric, alphanumeric, alphabetic, roman) or `None`.
**Where**: `src/pipeline/questions.py`
**Depends on**: T1
**Reuses**: 01-platform scaffolding (`pydantic` dependency); `pydantic.BaseModel` (same pattern as `TranscriptionLine`)

**Requirement**: TRSC-08

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `Question(BaseModel)` defined with `label: str` and `texto: str`
- [ ] `parse_enumeration(texto: str) -> str | None` returns the normalized label (trailing `.`/`)` stripped) when the line begins with a recognized enumeration, else `None`
- [ ] Recognizes the four styles per spec: numeric (`1.`, `2.`), alphanumeric (`1a`, `1b`), alphabetic (`a)`, `b)`), and roman (`I.`, `II.`)
- [ ] A line with no leading enumeration (e.g. `"resposta qualquer"`) returns `None`
- [ ] Unit tests written (in `tests/test_questions.py`): 8 test cases — `Question` validates a valid `label`/`texto` instance; `"1. Resolva..."` → `"1"`; `"1a Faça..."` → `"1a"`; `"1b ..."` → `"1b"`; `"a) ..."` → `"a"`; `"b) ..."` → `"b"`; `"I. ..."` → `"I"` and `"II. ..."` → `"II"`; a non-enumeration line → `None` — compile, not executed
- [ ] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [ ] Test count: 8 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

---

### T5: Add `detect_questions()` to `questions.py`

**What**: `detect_questions()` — split a transcribed statement into `Question` objects by enumeration boundaries, grouping each question's multi-line body and returning the single-unlabeled-question edge case.
**Where**: `src/pipeline/questions.py`
**Depends on**: T1, T4
**Reuses**: `src/pipeline/transcriber.py` (`Transcription`), `src/pipeline/questions.py` (`Question`, `parse_enumeration`)

**Requirement**: TRSC-07, TRSC-08

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `detect_questions(transcription: Transcription) -> list[Question]` walks `transcription.linhas` in order; a line whose `texto` starts with a recognized enumeration (via `parse_enumeration`) begins a new question; subsequent non-enumeration lines append to the current question's `texto`
- [ ] Each returned `Question.label` is the recognized label and `.texto` is the concatenated question body (enumeration text preserved verbatim)
- [ ] A statement with no recognized enumeration returns a single unlabeled question (`label == ""`, `texto` = the joined statement lines)
- [ ] An empty `linhas` returns an empty list
- [ ] Unit tests written (in `tests/test_questions.py`, `Transcription` built in-test): 6 test cases — a statement with `1.`/`2.`/`3.` returns three questions with correct labels and text; a question body spanning multiple physical lines is grouped into one question; mixed styles (`1.`, `1a`, `a)`, `I.`) all detected with correct labels; no enumeration → single unlabeled question; question text preserves spelling/formatting verbatim; empty `linhas` → empty list — compile, not executed
- [ ] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [ ] Test count: 6 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

---

### T6: Add `match_sections()` to `questions.py`

**What**: `match_sections()` — match a response's answer sections (or an answer key's sections) to the detected questions by their labels.
**Where**: `src/pipeline/questions.py`
**Depends on**: T1, T4
**Reuses**: `src/pipeline/transcriber.py` (`Transcription`), `src/pipeline/questions.py` (`Question`, `parse_enumeration`)

**Requirement**: TRSC-09

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `match_sections(transcription: Transcription, questions: list[Question]) -> dict[str, str]` walks the transcription and, for each line that begins with one of the questions' labels (via `parse_enumeration`), starts a section; following lines group into that section until the next label
- [ ] The returned dict maps each matched label to its concatenated section text
- [ ] A question with no matching section is absent from the result
- [ ] Sections whose labels appear in a different order than the `questions` list still map correctly by label
- [ ] Unit tests written (in `tests/test_questions.py`, `Transcription` + `Question` built in-test): 5 test cases — response sections labeled `1)`/`2)` map to questions `"1"`/`"2"` with correct text; a section spanning multiple lines is grouped until the next label; sections in a different order than the questions still map by label; a question with no matching section is absent; alphanumeric labels (`1a`, `1b`) match correctly — compile, not executed
- [ ] Build gate passes: `python -m compileall -q src tests && mypy src tests && pytest --collect-only -q`
- [ ] Test count: 5 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: build

---

### T7: Add `build_messages()` to `transcriber.py`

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

### T8: Add `compute_total_linhas_validas()` + blank/rasura/ilegível helpers

**What**: The local `total_linhas_validas` computation: count lines that are non-blank, not fully crossed-out, and not fully illegible.
**Where**: `src/pipeline/transcriber.py`
**Depends on**: T1, T2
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

### T9: Add `transcribe()` entry point

**What**: `transcribe()` — the public Stage 1 entry point: resolve the OCR model, call `03-gateway`'s `complete()` per page, merge lines with continuous numbering, and overwrite `total_linhas_validas` with the local computation.
**Where**: `src/pipeline/transcriber.py`
**Depends on**: T3, T7, T8
**Reuses**: `src/gateway/client.py` (`GatewayClient.complete`), `resolve_ocr_model` (T3), `build_messages` (T7), `compute_total_linhas_validas` (T8)

**Requirement**: TRSC-01, TRSC-05, TRSC-06

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `async transcribe(enhanced_data_urls: list[str], *, client: GatewayClient, settings: Settings | None = None, supports_structured_outputs: bool = False) -> Transcription` is defined
- [ ] For each page (in order) it builds messages via `build_messages` and calls `client.complete(messages, model=<resolved>, response_model=Transcription, supports_structured_outputs=<flag>)`
- [ ] Multi-page `linhas` are merged in page order and renumbered continuously (page 2 lines start at `N1 + 1`); a single page keeps 1-based numbering
- [ ] `total_linhas_validas` is recomputed via `compute_total_linhas_validas` over the merged `linhas` (the model's own value is ignored)
- [ ] `linhas` contents are returned verbatim (no auto-correction, `[FIGURA]` markers included) and `observacoes_visuais` are passed through
- [ ] Unit tests written (in `tests/test_transcriber.py`, mocking `GatewayClient.complete` with `AsyncMock`): 5 test cases — single page → one `complete()` call with the resolved model + `response_model=Transcription`, result returned; two pages → two calls in order and continuous numbering (page 2 starts at `N1+1`); `total_linhas_validas` recomputed locally (a wrong model value is overridden); a deliberate spelling error in the model's `texto` is passed through unchanged; `supports_structured_outputs` is forwarded to `complete()` — compile, not executed
- [ ] Build gate passes: `python -m compileall -q src tests && mypy src tests && pytest --collect-only -q`
- [ ] Test count: 5 test cases declared (no silent deletions)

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
- [ ] Executed count matches the 50 unit tests authored (4 + 6 + 4 + 8 + 6 + 5 + 4 + 8 + 5), no deletions or skips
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
- [ ] Executed count = 50 (total authored across dev tasks); every skip justified

**Tests**: run-only
**Gate**: test-all

---

## Phase Execution Map

```
Phase 1 → Phase 2 → Phase 3 → Phase 4 (Test Execution)

Phase 1:  T1 -> T2
          T1 -> T3
Phase 2:  T4 -> T5
          T4 -> T6
Phase 3:  T7 -> T9
          T8 -> T9
Phase 4:  T10 -> T11
```

Execution is strictly sequential - there is no intra-phase parallelism. A single agent works one task at a time, in order.

---

## Diagram-Definition Cross-Check

| Task | Depends On (task body) | Diagram Shows | Status |
| --- | --- | --- | --- |
| T1 | None | (start) | ✅ Match |
| T2 | T1 | T1 → T2 | ✅ Match |
| T3 | T1 | T1 → T3 | ✅ Match |
| T4 | T1 | (cross-phase, not drawn) | ✅ Match |
| T5 | T1, T4 | T4 → T5 (T1 cross-phase) | ✅ Match |
| T6 | T1, T4 | T4 → T6 (T1 cross-phase) | ✅ Match |
| T7 | T2 | (cross-phase, not drawn) | ✅ Match |
| T8 | T1, T2 | (cross-phase, not drawn) | ✅ Match |
| T9 | T3, T7, T8 | T7 → T9, T8 → T9 (T3 cross-phase) | ✅ Match |
| T10 | T9 | (cross-phase, not drawn) | ✅ Match |
| T11 | T10 | T10 → T11 | ✅ Match |

---

## Test Co-location Validation

| Task | Code Layer Created/Modified | Matrix Requires | Task Says | Status |
| --- | --- | --- | --- | --- |
| T1: `TranscriptionLine` + `Transcription` | transcription schema | unit | unit | ✅ OK |
| T2: `SYSTEM_PROMPT` + markers | prompt & markers | unit | unit | ✅ OK |
| T3: `resolve_ocr_model` | model resolution | unit | unit | ✅ OK |
| T4: `Question` + `parse_enumeration` | enumeration recognition | unit | unit | ✅ OK |
| T5: `detect_questions` | question detection | unit | unit | ✅ OK |
| T6: `match_sections` | section matching | unit | unit | ✅ OK |
| T7: `build_messages` | message builder | unit | unit | ✅ OK |
| T8: `compute_total_linhas_validas` | validity computation | unit | unit | ✅ OK |
| T9: `transcribe` | orchestration | unit | unit | ✅ OK |
| T10 | (no code layer) | run-only | run-only | ✅ OK |
| T11 | (no code layer) | run-only | run-only | ✅ OK |
