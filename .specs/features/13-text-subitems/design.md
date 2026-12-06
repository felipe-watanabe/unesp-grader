# Text-Statement Subitem Detection — Design

## Architecture

The typed-statement path currently short-circuits into a single synthetic question.
This feature reuses the existing deterministic question detector (`src/pipeline/questions.py`
`detect_questions`) for typed text, exposing it to the UI over the loopback API so the
import boundary (`src/ui/` must not import `src/pipeline/`) holds.

```
typed text ──▶ POST /api/v1/detect-questions {"text": ...}
                     │
                     ▼
        detect_questions_from_text(text)      # new thin helper in src/pipeline/questions.py
                     │ splits text into TranscriptionLine list
                     ▼
              detect_questions(transcription) # existing grammar, unchanged
                     │
                     ▼
              list[Question] ──▶ UI DetectedQuestion list ──▶ checklist ──▶ STATE_CONFIRMED
```

## Components

1. **`src/pipeline/questions.py`** — add `detect_questions_from_text(text) -> list[Question]`.
   Splits the text into lines, drops whitespace-only lines, builds a synthetic
   `Transcription` (with a computed `total_linhas_validas`), and delegates to
   `detect_questions` — so whitespace-only input yields `[]`. No change to the
   existing grammar or `detect_questions` itself.

2. **`src/api/schemas.py`** — add `DetectQuestionsRequest` (a single `text: str` field).

3. **`src/api/routes.py`** — add `POST /api/v1/detect-questions` returning `list[Question]`.
   Pure: no DB, no gateway, no settings. Reuses the helper directly.

4. **`src/ui/api_client.py`** — add `detect_questions(text) -> list[DetectedQuestion]`,
   posting JSON and parsing the `Question` wire shape into the existing `DetectedQuestion`
   mirror (label / texto / enunciado).

5. **`src/ui/app.py`** — generalize `_render_question_checklist` to take a question list
   plus a key prefix (instead of a `TranscriptionResponse`), and wire the typed mode:
   detect on text change (cached by text), fall back to a single `label == "1"` question
   when the detector returns one unlabeled question, and render the checklist.

## Key decisions

- **Index-based checkbox keys** (`f"{key_prefix}_{index}"`) replace the label-based keys,
  making the checklist immune to duplicate-label collisions. The file/embedded call site
  passes `key_prefix=f"question_confirm_{statement.document_id}"`; typed mode passes
  `key_prefix="question_confirm_text"`.
- **Fallback relabel in the UI**, not the backend: the detector's empty label is
  semantically correct ("no enumeration"); the `1` label is a typed-mode presentation
  default applied only when the detector returns a single unlabeled question.
- **Detection cache** keyed by the raw text (`(text, [questions])` in session state)
  avoids re-hitting the API on unrelated reruns (checkbox toggles); a text change
  re-detects.
- **API-failure fallback**: when `client.detect_questions` raises `ApiError`, the
  typed mode falls back to the legacy behavior (one question labeled `1`) so the
  mode keeps working while the loopback server is unreachable.

## Non-goals

No AI, no OCR, no new UI models, no change to file/embedded detection or to the
evaluation request/response contracts.
