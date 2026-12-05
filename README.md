# unesp-grader

[English](README.md) · [Português](README.pt-BR.md)

Local-first, cross-platform desktop app for grading **UNESP 2nd-phase (Vunesp) open-ended questions**. It transcribes a student's handwritten answer, then grades it step by step against an uploaded answer key (or an AI-derived answer), awarding proportional partial credit with pt-BR feedback.

Windows 10/11 · Ubuntu Linux · macOS

---

## Architecture

Strictly decoupled client-server, loopback only (`127.0.0.1`):

| Process | Address | Role |
| --- | --- | --- |
| FastAPI backend | `127.0.0.1:8000` | Versioned REST (`/api/v1/...`), grading pipeline, persistence, export |
| Streamlit UI | `127.0.0.1:8501` | Thin HTTP client (`httpx`), fully pt-BR |
| CLI orchestrator | — | Launches both as subprocesses, waits for health, opens the browser |

The **import boundary** forbids `src/ui/` from importing any backend package, so a Flutter or Tauri client can later replace the UI without rewriting business logic.

## Features (current MVP — question grading)

- Upload the student's answer as a **PDF or image**
- Provide the question statement three ways: **typed text**, **PDF/image upload**, or **embedded in the answer document**
- Diplomatic transcription, line by line, verbatim (`[RASURA]` / `[ILEGÍVEL]` markers)
- Upload the **answer key** (PDF/image) — or let **AI derive the answer** when none is provided
- Step-by-step grade with **partial credit** and pt-BR feedback
- Export a **PDF** (`fpdf2`) or **Markdown** report

Essay grading (Vunesp rubric, 0–28) is a **deferred, future feature**.

## Tech stack

Python 3.12+ via `uv` · FastAPI + Pydantic v2 · Streamlit · `openai` (AsyncOpenAI) · `httpx` · Pillow + `opencv-python-headless` · `pymupdf` · `fpdf2` · `aiosqlite` · `keyring` · `tenacity` · `platformdirs`

## Quickstart

```bash
# Windows PowerShell, Ubuntu bash, or macOS zsh
uv sync
uv run unesp-grader              # start API + UI, opens the browser
uv run unesp-grader api-only     # backend only (for external clients)
uv run unesp-grader set-secrets  # store gateway credentials securely
```

## Model configuration

Models are set in `.env` (see `.env.example`): `OCR_MODEL` (transcription), `STEM_GRADER_MODEL` (question grading), `ESSAY_GRADER_MODEL` (essay, future). The gateway is selected via `GATEWAY_PROVIDER`.

**DeepSeek** (first-class provider):

```env
GATEWAY_PROVIDER=deepseek
GATEWAY_API_KEY=sk-...
OCR_MODEL=deepseek-flash
STEM_GRADER_MODEL=deepseek-flash
```

`deepseek-flash` is vision-capable (use it for OCR and grading); `deepseek-v4-pro` is text-only. OpenRouter uses `provider/model` slugs; DeepSeek and generic providers use bare model names.

## Project layout

```
src/
├── cli.py              # orchestrator (subprocess + health gate + shutdown)
├── core/               # config + secrets manager
├── gateway/            # managed AI gateway client (AsyncOpenAI wrapper)
├── vision/             # image + PDF preprocessing (EXIF/resize/CLAHE/rasterize)
├── pipeline/           # transcriber (Stage 1) + evaluator (Stage 2)
├── db/                 # SQLite repository + OCR cache
├── export/             # PDF + Markdown report generation
├── api/                # FastAPI routes + Pydantic schemas
└── ui/                 # Streamlit thin client (pt-BR)
tests/
.specs/                 # spec-driven development artifacts (see below)
```

## Testing

`pytest` (unit + integration), `mypy` (typecheck), `ruff` (lint/format).

```bash
pytest -q                          # run tests
python -m compileall -q src tests  # syntax check
mypy src tests                     # typecheck
ruff check . && ruff format .      # lint + format
```

## Privacy (LGPD)

Handwritten exams are sensitive personal data under the Brazilian LGPD. All processing is local-first; image/transcription data is only transmitted to the configured AI gateway during grading. See the data-retention/anonymization note in `README` headers of generated reports.

## Spec-driven development

Requirements, design, and tasks live under `.specs/features/` in numbered folders (`NN-name` = implementation order). See `AGENTS.md` for the machine-readable conventions.
