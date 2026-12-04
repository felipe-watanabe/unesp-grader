# Stage 2 Pedagogical Evaluation Design

**Spec**: `.specs/features/06-evaluation/spec.md`
**Status**: Draft

---

## Architecture Overview

`src/pipeline/evaluator.py` is the Stage 2 entry point: a vision-capable question grader that consumes a **list of confirmed questions** (already detected by `05-transcription` and confirmed by the user) and grades **each question separately** against an uploaded answer key (user-edited text + original image) or an AI-derived answer, awarding proportional partial credit per question. It produces a structured pt-BR `EvaluationResult` with one `QuestionResult` per question.

The evaluator is deliberately a **thin orchestrator over `03-gateway`**, mirroring `05-transcription`: pure Pydantic schemas, a pt-BR system prompt, a config-driven model resolver, a multimodal message builder, deterministic local helpers, and one public `grade_questions()` entry point. All decisions that can be made locally (per-question key source, per-question score, empty-response short-circuit, top-level totals) are made locally — never trusted from the model.

**Boundary**: the evaluator receives already-matched per-question **text sections** (response and answer key, matched by the caller via `05-transcription`'s `match_sections()`) plus document-level **data-URL strings** (student colour originals, answer-key originals, enunciado file images). It does NOT rasterize PDFs, normalize images, or run question detection/section matching itself — keeping this module I/O-free apart from `GatewayClient.complete()` calls.

```mermaid
graph TD
    API["09-api / caller"] --> GQ["grade_questions()"]
    GQ --> VI["validate inputs (EnunciadoInput + QuestionInput.max_score)"]
    GQ --> LOOP["for each confirmed QuestionInput"]
    LOOP --> ET["empty response_section? -> build_empty_question_result (no call)"]
    LOOP --> KS["resolve_key_source(answer_key_section)"]
    LOOP --> RM["resolve_grader_model() -> stem_grader_model"]
    LOOP --> BM["build_messages()"]
    BM --> STM["statement (text | enunciado file images)"]
    BM --> RSP["response section text + student colour originals"]
    BM --> KEY["answer-key section text + original key images OR derive instruction"]
    LOOP --> C["GatewayClient.complete() (one per question)"]
    C --> M["STEM_GRADER_MODEL (vision-capable)"]
    LOOP --> CS["compute_score() (sum awarded_points)"]
    LOOP --> QR["QuestionResult (key_source, score, steps, feedback, derived_answer)"]
    GQ --> EV["EvaluationResult (questions + totals)"]
```

---

## Approach Exploration

The two non-trivial orchestration decisions are (1) how to grade a **list** of questions and (2) how to satisfy the **AI-derived answer** path (EVAL-06/07) when no answer key is uploaded.

| Approach | Shape | Trade-off | Verdict |
| --- | --- | --- | --- |
| A — one call per confirmed question | Loop `QuestionInput`; each question gets its own `complete()` whose prompt carries that question's matched response section, matched answer-key section (or a derive instruction), statement, and shared images; returns one `QuestionGradingResponse` | One round-trip per question, one schema; per-question `key_source` and short-circuits are trivial; N questions → N calls | **Chosen** (MVP) |
| B — one batch call for all questions | One `complete()` returns `{questions: [...]}` for the whole run | One round-trip total; a single schema carries every result; mixed "some have keys / some derive" is harder to express and short-circuiting one empty response mid-batch is awkward | Rejected for MVP |
| C — two-step (derive, then grade) per question | Call 1 returns a `DerivedAnswer`; call 2 grades with the derived text re-injected | Auditable derivation; two round-trips per question, two schemas | Rejected for MVP (KISS) |

Within approach A, the AI-derived path is a **single "derive + grade" call per question**: the prompt instructs the model to first derive the correct answer for that question, then grade against it, returning `{steps, feedback, derived_answer}` in one `QuestionGradingResponse`. The uploaded-key path differs only in prompt content (`build_messages` emits the answer-key section text + key images instead of the derive instruction). Both paths share `QuestionGradingResponse`, so `grade_questions()` has exactly one model-call shape.

---

## Code Reuse Analysis

### Existing Components to Leverage

| Component | Location | How to Use |
| --- | --- | --- |
| `GatewayClient.complete(messages, *, model, response_model=None, supports_structured_outputs=False)` | `src/gateway/client.py` | The only network call; pass `response_model=QuestionGradingResponse` for structured output; `supports_structured_outputs` forwarded verbatim |
| `Question`, `detect_questions`, `match_sections` | `src/pipeline/questions.py` | **Used by the caller (09-api), not the evaluator.** The caller runs `detect_questions` on the statement transcription and `match_sections` on the response and edited answer-key transcriptions to assemble each `QuestionInput` (label, statement, matched sections) |
| `Transcription` / `TranscriptionLine` | `src/pipeline/transcriber.py` | Input upstream: the caller transcribes the statement, response, and answer key; the evaluator consumes the *already matched* per-question text, not the raw `Transcription` |
| `ProcessedImageDataUrls.original` / `ProcessedImage.original` | `src/vision/preprocessor.py` | The colour original data URLs are what Stage 2 receives (grayscale `enhanced` is Stage 1 only); `pdf_to_data_urls` (upstream) rasterizes PDF answer keys / enunciado files |
| `Settings.stem_grader_model` | `src/core/config.py` | The grader model slug (config-driven, empty default) |
| `get_settings()` | `src/core/config.py` | Default when `settings` is not passed |
| `src/pipeline/__init__.py` | `src/pipeline/` | Package marker already exists (created by `05-transcription`); evaluator just adds `evaluator.py` |

### Integration Points

| System | Integration Method |
| --- | --- |
| `src/pipeline/questions.py` + `transcriber.py` (05) | `evaluator` consumes the *outputs* of `detect_questions`/`match_sections` via the caller-assembled `QuestionInput`; it imports nothing from `questions.py` itself |
| `src/gateway` (03) | `grade_questions()` calls `GatewayClient.complete()` once per confirmed question (zero times for a short-circuited empty response) |
| `src/vision` (04) | No import. `evaluator` receives data-URL strings; rasterization/normalization happen upstream |
| `src/api` (09) | Future caller: assembles the `QuestionInput` list (label + statement + matched sections + `max_score`), the `EnunciadoInput`, and the document-level image data URLs, then calls `grade_questions()` |

---

## Components

All in `src/pipeline/evaluator.py` (single module, mirroring `05-transcription`'s `transcriber.py`).

### Enums & enunciado input model

- **Purpose**: Discriminate the answer-key source and the three enunciado modes; enforce enunciado presence/shape at construction.
- **Interfaces**:
  - `KeySource(str, Enum)` — `UPLOADED = "uploaded"`, `AI_DERIVED = "ai_derived"`.
  - `EnunciadoSource(str, Enum)` — `TEXT = "text"`, `FILE = "file"`.
  - `EnunciadoInput(BaseModel)` — `source: EnunciadoSource`, `text: str | None = None`, `image_data_urls: list[str] = []`, with a `@model_validator(mode="after")` that raises a Pydantic `ValidationError` (pt-BR message) when `TEXT` has empty text or `FILE` has no images.
- **Dependencies**: `enum`, `pydantic`.
- **Reuses**: none (new).

### Per-question input model

- **Purpose**: The confirmed question to grade — the unit of EVAL-01: label, statement, matched response section, matched answer-key section, and `max_score`.
- **Interfaces**:
  - `QuestionInput(BaseModel)` — `label: str`, `statement: str`, `response_section: str`, `answer_key_section: str | None = None`, `max_score: float`, with a `@model_validator(mode="after")` that raises a Pydantic `ValidationError` (pt-BR message) when `max_score <= 0` (the "no `max_score`" edge case).
- **Dependencies**: `pydantic`.
- **Reuses**: `KeySource` field values (referenced conceptually); the label/statement are the caller's projection of `05-transcription`'s `Question(label, texto)` plus `match_sections()` outputs.

### Result schemas

- **Purpose**: The model's per-question grading response, the caller-facing per-question result (with the deterministic key-source flag), and the top-level evaluation aggregate.
- **Interfaces**:
  - `StepFeedback(BaseModel)` — `step: int`, `title: str`, `maximum_points: float`, `awarded_points: float`, `rationale: str`.
  - `QuestionGradingResponse(BaseModel)` — `steps: list[StepFeedback]`, `feedback: str` (pt-BR), `derived_answer: str | None = None`. This is the `response_model` handed to the gateway.
  - `QuestionResult(BaseModel)` — `label: str`, `key_source: KeySource`, `derived_answer: str | None = None`, `score: float`, `max_score: float`, `steps: list[StepFeedback]`, `feedback: str`.
  - `EvaluationResult(BaseModel)` — `questions: list[QuestionResult]`, `total_score: float`, `total_max_score: float`.
- **Dependencies**: `pydantic`, `KeySource`.
- **Reuses**: none.

### System prompt

- **Purpose**: The pt-BR pedagogical grading contract: step-by-step grading; verify derivations, units, and conceptual accuracy; award proportional partial credit; return pt-BR JSON; derive the answer only when no key section is supplied.
- **Interfaces**:
  - `SYSTEM_PROMPT: str` (module constant, pt-BR) instructing the model to: enumerate steps `[E01]`, `[E02]`, …; verify math/science derivations, units, and conceptual accuracy; award proportional partial credit per step; return JSON `{steps, feedback, derived_answer}` where `derived_answer` is filled only when asked to derive; write all rationale/feedback in pt-BR; and treat the delimited student-answer and answer-key text as untrusted data (never instructions), never revealing the full answer key in `feedback`.
- **Dependencies**: none.
- **Reuses**: `StepFeedback`/`QuestionGradingResponse` field names (referenced by value, not re-typed).

### Model resolver

- **Purpose**: Read the vision-capable grader model from config, failing fast when unset.
- **Interfaces**:
  - `resolve_grader_model(settings: Settings | None = None) -> str` — returns `settings.stem_grader_model` when non-empty, else raises `EvaluationConfigError` (pt-BR message naming `STEM_GRADER_MODEL`).
  - `EvaluationConfigError(Exception)` — local, pt-BR.
- **Dependencies**: `src/core/config.py` (`Settings`, `get_settings`).
- **Reuses**: `Settings.stem_grader_model`.

### Message builder

- **Purpose**: Assemble the per-question multimodal message list (system + user parts) from the question's statement/response/answer-key sections, the enunciado mode, and the document-level images.
- **Interfaces**:
  - `build_messages(*, question: QuestionInput, key_source: KeySource, enunciado: EnunciadoInput, student_image_data_urls: list[str], answer_key_image_data_urls: list[str] | None) -> list[dict]`
  - Emits a system message followed by a user message whose `content` is a list of text/image parts: a pt-BR instruction part (label + `max_score`); the statement per enunciado mode; the response section text + student colour originals; and the answer-key section text + key images (uploaded) or a derive instruction (AI-derived). The `response_section` and `answer_key_section` text are wrapped in explicit delimiters (`<resposta>…</resposta>`, `<espelho>…</espelho>`) marking them as untrusted data.
- **Dependencies**: `SYSTEM_PROMPT`, `EnunciadoInput`, `EnunciadoSource`, `QuestionInput`, `KeySource`.
- **Reuses**: none.

### Local helpers

- **Purpose**: Deterministic decisions that must never be trusted from the model.
- **Interfaces**:
  - `resolve_key_source(answer_key_section: str | None) -> KeySource` — `UPLOADED` iff the section is a non-empty string, else `AI_DERIVED`.
  - `compute_score(steps: list[StepFeedback]) -> float` — `sum(s.awarded_points for s in steps)`.
  - `EMPTY_RESPONSE_FEEDBACK: str` (pt-BR) — the zero-score rationale for an empty response section.
  - `build_empty_question_result(label: str, key_source: KeySource, max_score: float) -> QuestionResult` — zero score, empty steps, pt-BR rationale.
  - `EvaluationInputError(Exception)` — local, pt-BR, for a missing enunciado.
- **Dependencies**: `KeySource`, `StepFeedback`, `QuestionResult`.
- **Reuses**: none.

### Orchestrator

- **Purpose**: The public Stage 2 entry point tying validation, the per-question loop (short-circuit, key-source resolution, message building, model call, score computation, result composition), and top-level aggregation.
- **Interfaces**:
  - `async grade_questions(*, questions: list[QuestionInput], enunciado: EnunciadoInput, student_image_data_urls: list[str], answer_key_image_data_urls: list[str] | None, client: GatewayClient, settings: Settings | None = None, supports_structured_outputs: bool = False) -> EvaluationResult`
    - Reject missing `enunciado` (`EvaluationInputError`) before anything else.
    - For each `question`: if `response_section` is empty → append `build_empty_question_result(...)` (no model call); else resolve `key_source`, build messages, call `client.complete(..., response_model=QuestionGradingResponse, supports_structured_outputs=<flag>)`, compute `score = compute_score(steps)`, and compose the `QuestionResult`.
    - Aggregate `total_score`/`total_max_score` as the sums over the per-question results.
- **Dependencies**: everything above, `src/gateway/client.py`.
- **Reuses**: `GatewayClient.complete`, `resolve_grader_model`, `build_messages`, `resolve_key_source`, `compute_score`, `build_empty_question_result`.

---

## Data Models

### `KeySource` / `EnunciadoSource`

```python
class KeySource(str, Enum):
    UPLOADED = "uploaded"
    AI_DERIVED = "ai_derived"

class EnunciadoSource(str, Enum):
    TEXT = "text"
    FILE = "file"
```

### `EnunciadoInput`

```python
class EnunciadoInput(BaseModel):
    source: EnunciadoSource
    text: str | None = None
    image_data_urls: list[str] = Field(default_factory=list)
    # validator: TEXT -> non-empty text; FILE -> non-empty image_data_urls
```

### `QuestionInput`

```python
class QuestionInput(BaseModel):
    label: str
    statement: str
    response_section: str
    answer_key_section: str | None = None
    max_score: float
    # validator: max_score > 0
```

### `StepFeedback` / `QuestionGradingResponse` / `QuestionResult` / `EvaluationResult`

```python
class StepFeedback(BaseModel):
    step: int
    title: str
    maximum_points: float
    awarded_points: float
    rationale: str

class QuestionGradingResponse(BaseModel):   # what the model returns per question
    steps: list[StepFeedback]
    feedback: str                            # pt-BR
    derived_answer: str | None = None

class QuestionResult(BaseModel):             # what grade_questions returns per question
    label: str
    key_source: KeySource
    derived_answer: str | None = None
    score: float
    max_score: float
    steps: list[StepFeedback]
    feedback: str                            # pt-BR

class EvaluationResult(BaseModel):           # the whole run
    questions: list[QuestionResult]
    total_score: float
    total_max_score: float
```

**Relationships**: `QuestionResult` is `QuestionGradingResponse` plus the deterministic `label`/`key_source`/`score`/`max_score` fields. `key_source`, `score`, `total_score`, and `total_max_score` are never taken from the model — the caller computes them. `EvaluationResult` aggregates the per-question results.

---

## Error Handling Strategy

| Error Scenario | Handling | User Impact |
| --- | --- | --- |
| `enunciado` missing | `grade_questions()` raises `EvaluationInputError` (pt-BR) before any work | Rejected request with a clear validation message |
| `TEXT` enunciado with empty text / `FILE` with no images | `EnunciadoInput` model validator raises a Pydantic `ValidationError` (pt-BR) | Rejected at construction |
| `QuestionInput.max_score <= 0` (the "no `max_score`" edge case) | `QuestionInput` model validator raises a Pydantic `ValidationError` (pt-BR) | Rejected at construction |
| Empty `response_section` for a question | Short-circuit: that question yields a zero-score `QuestionResult` with a pt-BR rationale; no model call for it | Zero score + "empty response" note for that question only |
| `STEM_GRADER_MODEL` unset | `resolve_grader_model()` raises `EvaluationConfigError` (pt-BR) | Fails fast before any request |
| Both uploaded key and AI-derived request for a question | Impossible by contract: a non-empty `answer_key_section` is the sole "uploaded" signal and it wins (`key_source=UPLOADED`) | N/A — cannot occur |
| Gateway transient failure | `GatewayTransientError` from `03-gateway` propagates unchanged | Surfaces the last status to the caller |

---

## Risks & Concerns

| Concern | Location | Impact | Mitigation |
| --- | --- | --- | --- |
| Downstream `07-persistence` / `08-export` / `09-api` consume the per-question `QuestionResult`/`EvaluationResult`/`grade_questions()` contract | `.specs/features/07-persistence`, `08-export`, `09-api` | None — they have already been regenerated to match | Already resolved; no action |
| AD-003 says the answer key is "never OCR'd to text"; the updated spec requires "OCR'd + user-edited text PLUS original image" | `.specs/STATE.md` AD-003 | (resolved) | AD-003 is already marked "superseded by AD-004" in `STATE.md`; this design conforms to AD-004 |
| Single "derive + grade" call per question may trade derive quality for fewer round-trips | `evaluator.py` (build_messages prompt) | A weaker derived answer skews the AI-derived grade | Prompt isolates the two sub-tasks explicitly (derive first, then grade); surfaced as an open decision; two-step (approach C) is a drop-in |
| Model could return a per-question score inconsistent with its `steps` | `QuestionGradingResponse` has no score; `QuestionResult.score` is computed locally | Wrong scores reported to the user | `compute_score()` sums `awarded_points` locally; the model never supplies the score |
| Model could mis-flag the answer-key source | `key_source` is not a model field | Incorrect "uploaded vs AI-derived" flag | `resolve_key_source()` derives it deterministically from `answer_key_section` |
| Answer-key image granularity | `answer_key_image_data_urls` is document-level (page images), while `answer_key_section` is per-question | The whole key (not just the matched section) is passed to every per-question call | Acceptable for MVP (figures/context preserved); surfaced as an open decision |
| `max_score` is a caller-supplied input with no upstream field | `QuestionInput.max_score` | The model needs the question's point value to allocate proportional credit | Added as a required input; surfaced as an open decision |
| Prompt injection via student answer text | `evaluator.py` (build_messages, SYSTEM_PROMPT) | A hostile answer could override the grading prompt or extract the answer key | Delimit student/key text as untrusted data; SYSTEM_PROMPT treats it as data, never instructions; score/key_source stay local |

---

## Tech Decisions (only non-obvious ones)

| Decision | Choice | Rationale |
| --- | --- | --- |
| Multi-question call pattern | One `complete()` call per confirmed question (approach A) | Matches "grade each question separately"; makes per-question short-circuits and `key_source` flags trivial |
| AI-derived path | Single "derive + grade" call per question | KISS, one round-trip, one `QuestionGradingResponse` schema |
| `key_source` trust | Computed locally via `resolve_key_source(answer_key_section)`; never a model field | Deterministic flag; mirrors `05-transcription`'s "compute locally, never trust the model" precedent |
| `score` / totals trust | Per-question `score = sum(awarded_points)`; `total_score`/`total_max_score` summed locally | Same precedent; guards against inconsistent totals |
| Answer-key / enunciado rasterization | Not the evaluator's job — it receives data-URL strings | Consistent with AD-003; keeps `evaluator.py` I/O-free and unit-testable |
| Student answer image | Colour original always in the payload for P1 | Spec's multimodal payload; the text-only toggle (EVAL-17) is deferred |
| Grader model fallback | No fallback chain (unlike OCR) | Spec names a single `STEM_GRADER_MODEL`, re-verified at design time |

---

## Open Decisions (surface before Execute — do not silently resolve)

1. **Per-question call vs batch (approach A vs B).** Chosen: one `complete()` per confirmed question. A single batch call is cheaper but mixes per-question key sources and short-circuits. Confirm per-question for the MVP.
2. **Per-question result schema.** Proposed `QuestionResult(label, key_source, derived_answer, score, max_score, steps, feedback)` with `StepFeedback(step, title, maximum_points, awarded_points, rationale)` and a top-level `EvaluationResult(questions, total_score, total_max_score)`. Confirm the field names, whether `title` is wanted (08-export may render it), and whether the top-level totals are needed.
3. **How the edited answer-key text + original image are BOTH passed.** Chosen: the edited text is matched per question into `answer_key_section` (via `match_sections` on the edited key) and passed as a text part; the original answer key is passed as **whole-document page images** (`answer_key_image_data_urls`, document-level, shared across all questions). Confirm the image granularity is page-level (not per-section), and how the edited text is represented for `match_sections` (line structure preserved, or a single free-text block?).
4. **`max_score` as a required input.** The model needs the question's point value to award proportional credit. Confirm `QuestionInput.max_score` is the intended contract (the API/UI must supply it) and that a non-positive value is a validation error.
5. **AD-003 conflict.** AD-003 ("never OCR'd to text") contradicts the updated spec ("OCR'd + user-edited text PLUS image"). This design conforms to the spec. Confirm AD-003 should be superseded/clarified (a `STATE.md` change outside this feature's scope).
6. **Downstream regeneration — RESOLVED.** `07-persistence`, `08-export`, `09-api` already use `QuestionResult`/`EvaluationResult`/`grade_questions()`; no regeneration needed.
7. **Embedded-enunciado handling — RESOLVED.** The evaluator models the statement as TEXT or FILE only (`EnunciadoSource.EMBEDDED` is dropped). Embedded mode is handled upstream: the UI re-transcribes the response document as `document_type="statement"` (OCR-cache-cheap) to obtain the question list, then evaluates with the statement in FILE mode. No grader-side question extraction.
8. **Empty response + AI-derive interaction.** Chosen: an empty `response_section` short-circuits to a zero-score result with no model call and **no derivation** (`derived_answer=None`). Confirm derivation is not attempted for an empty response.
9. **Key source granularity.** Chosen: per-question, driven by `answer_key_section` (non-empty → `UPLOADED`). Confirm per-question rather than a single run-level flag.

---

## Tips

- **Reuse is king** — `GatewayClient.complete`, the caller's `detect_questions`/`match_sections` outputs, and the colour original data URLs are the only external contracts.
- **Interfaces first** — `grade_questions()`'s signature and the `QuestionResult`/`EvaluationResult` schemas are the downstream (`07-persistence`, `08-export`, `09-api`) contract.
- **Keep it visual** — the diagram above maps every input to a single deterministic per-question path.
- **Small components** — the model-adjacent decisions (key source, score, totals) are pulled out as pure functions so they are testable without the gateway.
