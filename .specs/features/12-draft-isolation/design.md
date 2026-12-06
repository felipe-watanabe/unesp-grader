# Draft Isolation Design

**Spec**: `.specs/features/12-draft-isolation/spec.md`
**Status**: Draft

---

## Architecture Overview

The filter is **model-assisted**, not deterministic pixel masking: the OCR model already receives the page image and reads printed vs handwritten better than CV heuristics. When the user enables "ignorar rascunhos", the transcription prompt gains a rule to ignore handwriting outside the answer box, and the model reports whether it managed to isolate the box (`caixa_isolada`). The flag threads UI → API → pipeline and becomes part of the OCR cache key so the same image with different settings never collides.

```mermaid
graph TD
    A[UI checkbox: ignorar rascunhos] --> B[ApiClient.transcribe ignore_drafts]
    B --> C[POST /api/v1/transcribe ignore_drafts form]
    C --> D[transcribe pipeline ignore_drafts]
    D --> E[build_messages + draft rule]
    E --> F[OCR model -> Transcription + caixa_isolada]
    C --> G[cache_key_for + ignore_drafts]
    F --> H[UI notice when caixa_isolada=false]
```

---

## Code Reuse Analysis

### Existing Components to Leverage

| Component | Location | How to Use |
| --- | --- | --- |
| `Transcription` / `transcribe` / `build_messages` | `src/pipeline/transcriber.py` | Add `ignore_drafts` param + `caixa_isolada` field + a conditional prompt rule |
| `cache_key_for` | `src/db/cache_key.py` | Add the draft flag to the composed key |
| `transcribe` route | `src/api/routes.py` | Add the `ignore_drafts` form field; thread to `run_transcription` and `cache_key_for` |
| `ApiClient.transcribe` | `src/ui/api_client.py` | Add `ignore_drafts` to the multipart form |
| `Transcription` mirror | `src/ui/models.py` | Mirror the `caixa_isolada` field |
| Response step + embedded statement detection | `src/ui/app.py` | Add the checkbox; pass the flag on both the response and the embedded "detectar questões" calls; render the notice |

### Integration Points

| System | Integration Method |
| --- | --- |
| OCR cache | `cache_key_for` gains a draft-flag component (correctness: same image, on vs off, must not collide) |
| DB persistence | `Transcription.model_dump_json()` / `model_validate_json()`; `caixa_isolada` defaults to `None`, so old cached/session JSON round-trips without a migration |

---

## Components

### Transcriber prompt + model (`src/pipeline/transcriber.py`)

- **Purpose**: Conditionally instruct the OCR model to ignore out-of-box handwriting and report whether it isolated the box.
- **Location**: `src/pipeline/transcriber.py`
- **Interfaces**:
  - `build_messages(enhanced_data_url: str, *, ignore_drafts: bool = False) -> list[dict]` — append the draft rule and the `caixa_isolada` output field only when `ignore_drafts` is set.
  - `transcribe(enhanced_data_urls, *, client, settings, supports_structured_outputs=False, ignore_drafts=False) -> Transcription` — pass the flag through; merge `caixa_isolada` across pages (`all(...)`; `None` when `ignore_drafts` is off).
  - `Transcription.caixa_isolada: bool | None = None` — `True` = box isolated, `False` = could not isolate (full page), `None` = not requested.
- **Dependencies**: `GatewayClient`.
- **Reuses**: existing `Transcription`, `SYSTEM_PROMPT`, `TranscriptionLine`.

### OCR cache key (`src/db/cache_key.py`)

- **Purpose**: Disambiguate cached transcriptions by the draft flag.
- **Location**: `src/db/cache_key.py`
- **Interfaces**: `cache_key_for(image_sha256, ocr_model, preprocessor_version, *, ignore_drafts: bool = False) -> str`.
- **Reuses**: existing key format; appends one unambiguous component.

### Transcribe endpoint (`src/api/routes.py`)

- **Purpose**: Accept and forward `ignore_drafts`.
- **Location**: `src/api/routes.py`
- **Interfaces**: `transcribe(..., ignore_drafts: Annotated[bool, Form()] = False, ...)`.
- **Dependencies**: transcriber, cache key.
- **Reuses**: existing `run_transcription` call.

### UI client + mirror (`src/ui/api_client.py`, `src/ui/models.py`)

- **Purpose**: Send the flag; parse the isolation signal.
- **Interfaces**: `ApiClient.transcribe(*, document_type, files, ignore_drafts=False)`; `Transcription.caixa_isolada: bool | None = None` on the dataclass mirror.
- **Reuses**: existing `FilePayload`, `Transcription` mirror.

### UI response step (`src/ui/app.py`)

- **Purpose**: Render the checkbox (default on), forward the flag on the response transcription and the embedded statement detection, and show the notice.
- **Location**: `src/ui/app.py`
- **Interfaces**: `_render_response_step`, `_render_statement_step` (embedded branch).
- **Reuses**: `STATE_*` session keys; `client.transcribe`.
- **Scope enforcement**: the UI is the only layer that knows the user's intent, so it passes the flag explicitly — `ignore_drafts` from the checkbox on the response call and on the embedded "detectar questões" call (which reuses the response files with `document_type="statement"`), and `ignore_drafts=False` on the uploaded statement (FILE mode) and answer key calls. The API trusts the flag as passed.

---

## Data Models

### `Transcription` (extended)

```python
class Transcription(BaseModel):
    linhas: list[TranscriptionLine]
    total_linhas_validas: int
    observacoes_visuais: list[str] = Field(default_factory=list)
    caixa_isolada: bool | None = None  # NEW: True/False/None (None = not requested)
```

**Relationships**: Serialized verbatim into `transcription_cache.transcription_json` and grading-session JSON; `None` default keeps old payloads valid.

---

## Error Handling Strategy

| Error Scenario | Handling | User Impact |
| --- | --- | --- |
| Model cannot isolate the answer box | Model transcribes the full page and sets `caixa_isolada=false` | UI shows "não foi possível isolar a caixa de resposta; transcrevendo a página inteira" |
| Ignore-drafts disabled | `caixa_isolada` stays `None`; no rule added; no notice | None (current behavior) |
| Multi-page: some pages lack a box | `caixa_isolada` merges to `False`; each page falls back individually | Notice shown; transcription still complete |

---

## Risks & Concerns

| Concern | Location (file:line) | Impact | Mitigation |
| --- | --- | --- | --- |
| Prompt-based filtering is probabilistic, not deterministic | `src/pipeline/transcriber.py` | The model may misjudge the box or printed-vs-handwritten | Graceful fallback (`caixa_isolada=false` → full page + notice); the user already reviews the transcription before grading |
| Cache-key format gains a component | `src/db/cache_key.py` | Existing cached entries become orphans (one-time re-transcribe) | Acceptable — the cache is non-authoritative; the flag is mandatory to prevent a real collision |
| New field ripples to DB JSON and the UI mirror | `Transcription` model | Old serialized transcriptions lack the field | `None` default on both sides; `model_validate_json` tolerates absence |
| Embedded statement detection must also honor the flag | `src/ui/app.py` (embedded branch) | Drafts could still pollute enunciado detection if forgotten | Explicit task (T6) + a test asserting the flag is forwarded on the embedded path |
| Flag must not leak to the uploaded enunciado or espelho | `src/ui/app.py` (FILE/answer-key branches) | Filtering a printed enunciado or gabarito would be wrong (scope: response only) | UI passes `ignore_drafts=False` on those calls; noted in the UI component |

---

## Tech Decisions (only non-obvious ones)

| Decision | Choice | Rationale |
| --- | --- | --- |
| Filtering mechanism | Model-assisted (prompt rule + `caixa_isolada` report) | The OCR model already reads the image and distinguishes printed vs handwritten; CV classification is fragile |
| API default for `ignore_drafts` | `False` at the endpoint; UI checkbox defaults to checked | Backward-compatible for direct API callers; the product default (ignore) lives in the UI |
| Fallback signal | Structured `caixa_isolada` bool (not free-text observation) | Testable and machine-checkable; free-text matching is fragile |
| Field language | Model output field `caixa_isolada` is pt-BR; code flag `ignore_drafts` is English | Matches the existing split: JSON feedback fields pt-BR, code/schemas English |
