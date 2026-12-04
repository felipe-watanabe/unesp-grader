# Stage 2 Pedagogical Evaluation Design

**Spec**: `.specs/features/06-evaluation/spec.md`
**Status**: Draft

---

## Architecture Overview

`src/pipeline/evaluator.py` is the Stage 2 entry point: a vision-capable question grader that consumes the outputs of Stage 1 (`05-transcription`), the colour original images of `04-vision`, and the question statement (`enunciado`) from one of three sources, then produces a structured pt-BR `GradingResult`. It does not rasterize PDFs or normalize images itself — it receives **data-URL strings** that upstream (`04-vision`, `09-api`) already prepared, keeping this module I/O-free apart from one `GatewayClient.complete()` call.

The evaluator is deliberately a **thin orchestrator over `03-gateway`**, mirroring `05-transcription`: pure Pydantic schemas, a pt-BR system prompt, a config-driven model resolver, a multimodal message builder, deterministic local helpers, and one public `grade_question()` entry point. All decisions that can be made locally (answer-key source flag, total-score sum, empty-response short-circuit) are made locally — never trusted from the model.

```mermaid
graph TD
    API["09-api / caller"] --> GQ["grade_question()"]
    GQ --> EI["EnunciadoInput validation (text|file|embedded)"]
    GQ --> KSR["resolve_key_source() (deterministic)"]
    GQ --> ET["empty-transcription short-circuit"]
    GQ --> RM["resolve_grader_model() -> stem_grader_model"]
    GQ --> BM["build_messages()"]
    BM --> TR["Transcription (05-transcription)"]
    BM --> SA["student answer colour originals (04-vision)"]
    BM --> EN["enunciado text / image(s)"]
    BM --> AK["answer-key colour originals (04-vision) OR derive instruction"]
    GQ --> C["GatewayClient.complete() (03-gateway)"]
    C --> M["STEM_GRADER_MODEL (vision-capable)"]
    GQ --> CS["compute_total_score() (sum of awarded)"]
    GQ --> GR["GradingResult (pt-BR JSON)"]
```

---

## Approach Exploration

The single non-trivial orchestration decision is how to satisfy the **AI-derived answer** path (EVAL-04/EVAL-05) when no answer key is uploaded.

| Approach | Shape | Trade-off | Verdict |
| --- | --- | --- | --- |
| A — single "derive + grade" call | One `complete()` whose prompt instructs the model to first derive the correct answer, then grade against it, returning `{steps, feedback, derived_answer}` in one `GradingResponse` | One round-trip, one schema, lowest latency/cost; the derive and grade share context; slight risk that the merged task degrades either half | **Chosen** (MVP) |
| B — two-step (derive, then grade) | Call 1 returns a `DerivedAnswer`; call 2 grades with the derived text injected as a reference | Cleaner separation and lets the caller audit the derived answer before grading; two round-trips, two schemas | Rejected for MVP (KISS) |
| C — two-step with text re-injection | Like B, but the derived answer is re-injected as a text block into the grading prompt | Same auditability as B; still two round-trips | Rejected for MVP |

The same single-call pattern is reused for the uploaded-key path — the only difference is the prompt content (`build_messages` emits either the answer-key images or the derive instruction). Both paths share `GradingResponse`, so `grade_question()` has exactly one model-call shape.

---

## Code Reuse Analysis

### Existing Components to Leverage

| Component | Location | How to Use |
| --- | --- | --- |
| `GatewayClient.complete(messages, *, model, response_model=None, supports_structured_outputs=False)` | `src/gateway/client.py` | The only network call; pass `response_model=GradingResponse` for structured output; `supports_structured_outputs` forwarded verbatim |
| `Transcription` / `TranscriptionLine` | `src/pipeline/transcriber.py` | Input: `transcription.linhas` is formatted into the prompt as `[Lnn] texto` |
| `ProcessedImageDataUrls.original` / `ProcessedImage.original` | `src/vision/preprocessor.py` | The colour original data URLs are what Stage 2 receives (grayscale `enhanced` is Stage 1 only) |
| `Settings.stem_grader_model` | `src/core/config.py` | The grader model slug (config-driven, empty default) |
| `get_settings()` | `src/core/config.py` | Default when `settings` is not passed |
| `src/pipeline/__init__.py` | `src/pipeline/` | Package marker already exists (created by `05-transcription`); evaluator just adds `evaluator.py` |

### Integration Points

| System | Integration Method |
| --- | --- |
| `src/pipeline/transcriber.py` (05) | `evaluator` consumes `Transcription`; both live in `src/pipeline/` |
| `src/gateway` (03) | `grade_question()` calls `GatewayClient.complete()` exactly once (or zero times on the empty-response short-circuit) |
| `src/vision` (04) | No import. `evaluator` receives data-URL strings; rasterization/normalization happen upstream |
| `src/api` (09) | Future caller: assembles `transcription` + colour original data URLs + `EnunciadoInput` + answer-key data URLs, then calls `grade_question()` |

---

## Components

All in `src/pipeline/evaluator.py` (single module, mirroring `05-transcription`'s `transcriber.py`).

### Enums & input model

- **Purpose**: Discriminate the answer-key source and the three enunciado modes; enforce enunciado presence at construction.
- **Interfaces**:
  - `KeySource(str, Enum)` — `UPLOADED = "uploaded"`, `AI_DERIVED = "ai_derived"`.
  - `EnunciadoSource(str, Enum)` — `TEXT = "text"`, `FILE = "file"`, `EMBEDDED = "embedded"`.
  - `EnunciadoInput(BaseModel)` — `source: EnunciadoSource`, `text: str | None = None`, `image_data_urls: list[str] = []`, with a `@model_validator(mode="after")` that raises a Pydantic `ValidationError` (pt-BR message) when `TEXT` has empty text or `FILE` has no images. `EMBEDDED` requires neither.
- **Dependencies**: `enum`, `pydantic`.
- **Reuses**: none (new).

### Result schemas

- **Purpose**: The model's grading response and the caller-facing result with the deterministic key-source flag.
- **Interfaces**:
  - `StepFeedback(BaseModel)` — `step: int`, `title: str`, `maximum_points: float`, `awarded_points: float`, `rationale: str`.
  - `GradingResponse(BaseModel)` — `steps: list[StepFeedback]`, `feedback: str` (pt-BR), `derived_answer: str | None = None`. This is the `response_model` handed to the gateway.
  - `GradingResult(BaseModel)` — `key_source: KeySource`, `derived_answer: str | None = None`, `total_score: float`, `maximum_score: float`, `steps: list[StepFeedback]`, `feedback: str`.
- **Dependencies**: `pydantic`, `KeySource`.
- **Reuses**: none.

### System prompt

- **Purpose**: The pt-BR pedagogical grading contract: step-by-step grading; verify derivations, units, and conceptual accuracy; award proportional partial credit; return pt-BR JSON.
- **Interfaces**:
  - `SYSTEM_PROMPT: str` (module constant, pt-BR) instructing the model to: enumerate steps `[E01]`, `[E02]`, …; verify math/science derivations, units, and conceptual accuracy; award proportional partial credit per step; return JSON `{steps, feedback, derived_answer}` where `derived_answer` is filled only when asked to derive; write all rationale/feedback in pt-BR.
- **Dependencies**: none.
- **Reuses**: `StepFeedback`/`GradingResponse` field names (referenced by value, not re-typed).

### Model resolver

- **Purpose**: Read the vision-capable grader model from config, failing fast when unset.
- **Interfaces**:
  - `resolve_grader_model(settings: Settings | None = None) -> str` — returns `settings.stem_grader_model` when non-empty, else raises `EvaluationConfigError` (pt-BR message naming `STEM_GRADER_MODEL`).
  - `EvaluationConfigError(Exception)` — local, pt-BR.
- **Dependencies**: `src/core/config.py` (`Settings`, `get_settings`).
- **Reuses**: `Settings.stem_grader_model`.

### Message builder

- **Purpose**: Assemble the multimodal message list (system + user parts) from the transcription, student colour originals, enunciado mode, and answer-key presence.
- **Interfaces**:
  - `build_messages(*, transcription: Transcription, student_image_data_urls: list[str], enunciado: EnunciadoInput, answer_key_data_urls: list[str] | None, max_score: float) -> list[dict]`
  - `_format_transcription(transcription: Transcription) -> str` — `"[L{numero:02d}] {texto}"` per line, joined by newlines.
- **Dependencies**: `SYSTEM_PROMPT`, `EnunciadoInput`, `Transcription`.
- **Reuses**: `Transcription.linhas`.

### Local helpers

- **Purpose**: Deterministic decisions that must never be trusted from the model.
- **Interfaces**:
  - `resolve_key_source(answer_key_data_urls: list[str] | None) -> KeySource` — `UPLOADED` iff the list is non-empty, else `AI_DERIVED`.
  - `compute_total_score(steps: list[StepFeedback]) -> float` — `sum(awarded_points)`.
  - `EMPTY_RESPONSE_FEEDBACK: str` (pt-BR) — the zero-score rationale for an empty transcription.
  - `build_empty_result(key_source: KeySource, maximum_score: float) -> GradingResult` — zero score, empty steps, pt-BR rationale.
  - `EvaluationInputError(Exception)` — local, pt-BR, for a missing `enunciado`.
- **Dependencies**: `KeySource`, `StepFeedback`, `GradingResult`.
- **Reuses**: none.

### Orchestrator

- **Purpose**: The public Stage 2 entry point tying validation, short-circuit, resolution, message building, and the single model call together.
- **Interfaces**:
  - `async grade_question(*, transcription: Transcription, student_image_data_urls: list[str], enunciado: EnunciadoInput | None, answer_key_data_urls: list[str] | None, max_score: float, client: GatewayClient, settings: Settings | None = None, supports_structured_outputs: bool = False) -> GradingResult`
    - Reject missing `enunciado` (`EvaluationInputError`) before anything else.
    - Short-circuit: empty `transcription.linhas` → `build_empty_result` (no model call).
    - Resolve `key_source`, resolve the model, build messages, call `client.complete(..., response_model=GradingResponse, supports_structured_outputs=<flag>)`, compute `total_score` locally, and compose the `GradingResult` (attaching the deterministic `key_source` and passing through `derived_answer`).
- **Dependencies**: everything above, `src/gateway/client.py`.
- **Reuses**: `GatewayClient.complete`, `resolve_grader_model`, `build_messages`, `resolve_key_source`, `compute_total_score`, `build_empty_result`.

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
    EMBEDDED = "embedded"
```

### `EnunciadoInput`

```python
class EnunciadoInput(BaseModel):
    source: EnunciadoSource
    text: str | None = None
    image_data_urls: list[str] = Field(default_factory=list)
    # validator: TEXT -> non-empty text; FILE -> non-empty image_data_urls
```

### `StepFeedback` / `GradingResponse` / `GradingResult`

```python
class StepFeedback(BaseModel):
    step: int
    title: str
    maximum_points: float
    awarded_points: float
    rationale: str

class GradingResponse(BaseModel):          # what the model returns
    steps: list[StepFeedback]
    feedback: str                            # pt-BR
    derived_answer: str | None = None

class GradingResult(BaseModel):            # what grade_question returns
    key_source: KeySource
    derived_answer: str | None = None
    total_score: float
    maximum_score: float
    steps: list[StepFeedback]
    feedback: str                            # pt-BR
```

**Relationships**: `GradingResult` is `GradingResponse` plus the deterministic `key_source`/`maximum_score`/`total_score` fields. `key_source` and `total_score` are never taken from the model — the caller computes them.

---

## Error Handling Strategy

| Error Scenario | Handling | User Impact |
| --- | --- | --- |
| `enunciado is None` (missing, not embedded) | `grade_question()` raises `EvaluationInputError` (pt-BR) before any work | Rejected request with a clear validation message |
| `TEXT` enunciado with empty text / `FILE` with no images | `EnunciadoInput` model validator raises a Pydantic `ValidationError` (pt-BR) | Rejected at construction |
| Empty transcription | Short-circuit: `build_empty_result()` returns a zero-score `GradingResult` with a pt-BR rationale; no model call | Zero score + "empty response" note |
| `STEM_GRADER_MODEL` unset | `resolve_grader_model()` raises `EvaluationConfigError` (pt-BR) | Fails fast before any request |
| Both uploaded key and AI-derived request | Impossible by contract: absence of `answer_key_data_urls` is the sole derive trigger; when key images are present they win (`key_source=UPLOADED`) | N/A — cannot occur |
| Gateway transient failure | `GatewayTransientError` from `03-gateway` propagates unchanged | Surfaces the last status to the caller |

---

## Risks & Concerns

| Concern | Location | Impact | Mitigation |
| --- | --- | --- | --- |
| Single "derive + grade" call may trade derive quality for fewer round-trips | `evaluator.py` (build_messages prompt) | A weaker derived answer skews the AI-derived grade | Prompt isolates the two sub-tasks explicitly (derive first, then grade); surfaced as an open decision; two-step (approach B) is a drop-in if quality regresses |
| Model could return a `total_score` inconsistent with its `steps` | `GradingResponse` has no `total_score`; `GradingResult.total_score` is computed locally | Wrong totals reported to the user | `compute_total_score()` sums `awarded_points` locally; the model never supplies the total |
| Model could mis-flag the answer-key source | `key_source` is not a model field | Incorrect "uploaded vs AI-derived" flag | `resolve_key_source()` derives it deterministically from the input |
| No answer-key presence beyond "list empty" | `answer_key_data_urls: list[str] \| None` | Ambiguity between "no key" and "empty key" | Both `None` and `[]` mean AI-derived (documented); there is no separate derive flag |
| `max_score` is an undocumented spec input | `grade_question(max_score=...)` | The model needs the question's point value to allocate proportional credit | Added as a required input; surfaced as an open decision |

---

## Tech Decisions (only non-obvious ones)

| Decision | Choice | Rationale |
| --- | --- | --- |
| AI-derived path | Single "derive + grade" call (approach A) | KISS, one round-trip, one `GradingResponse` schema |
| `key_source` trust | Computed locally via `resolve_key_source()`; never a model field | Deterministic flag; mirrors `05-transcription`'s "compute locally, never trust the model" precedent |
| `total_score` trust | Computed locally as `sum(awarded_points)`; `GradingResponse` has no total | Same precedent; guards against inconsistent totals |
| Answer-key / enunciado rasterization | Not the evaluator's job — it receives data-URL strings | Consistent with AD-003; keeps `evaluator.py` I/O-free and unit-testable |
| Student answer image | Colour original always in the payload for P1 | Spec's multimodal payload; the text-only toggle (EVAL-15) is deferred |
| Grader model fallback | No fallback chain (unlike OCR) | Spec names a single `STEM_GRADER_MODEL`, re-verified at design time |

---

## Open Decisions (surface before Execute — do not silently resolve)

1. **Single "solve + grade" call vs two-step for the AI-derived answer.** Chosen: single call (approach A). A two-step (derive then grade, approach B) is more auditable at the cost of a second round-trip. Confirm single-call for the MVP.
2. **Exact partial-credit result schema.** Proposed `StepFeedback(step, title, maximum_points, awarded_points, rationale)`; `GradingResult` with `total_score` (local sum), `maximum_score` (input), `steps`, `feedback` (pt-BR), plus `key_source`/`derived_answer`. Confirm the field names and that `title` is wanted (08-export may render it).
3. **`max_score` as a required input.** The model needs the question's point value to award proportional credit. Confirm `grade_question(max_score=...)` is the intended contract (the API/UI must supply it).
4. **Embedded-enunciado instruction wording.** Proposed pt-BR: the prompt instructs the grader to reconstruct the question from the transcription plus the student's original image before grading. Confirm the exact wording and that no separate "embedded enunciado image" is passed.
5. **No grader-model fallback chain.** Proposed: `STEM_GRADER_MODEL` only, `EvaluationConfigError` when unset (no fallback list like OCR). Confirm a fallback chain is not needed for the grader.

---

## Tips

- **Reuse is king** — `GatewayClient.complete`, `Transcription`, and the colour original data URLs are the only external contracts.
- **Interfaces first** — `grade_question()`'s signature and the `GradingResult` schema are the downstream (`07-persistence`, `08-export`, `09-api`) contract.
- **Keep it visual** — the diagram above maps every input to a single deterministic path.
- **Small components** — the two model-adjacent decisions (key source, total score) are pulled out as pure functions so they are testable without the gateway.
