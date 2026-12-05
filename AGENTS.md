# AGENTS.md

Machine-readable guidance for LLM coding agents working in this repository.

## Project

`unesp-grader` — local-first, cross-platform desktop app that grades UNESP 2nd-phase (Vunesp) open-ended questions: transcribe a handwritten answer, grade it step by step against an uploaded answer key (or an AI-derived answer), award partial credit, export a report.

## Language mandate (CRITICAL — never violate)

- **English**: all code, API schemas, variable names, docstrings, comments, logs, tests, `AGENTS.md`, commit messages, and the canonical `README.md`.
- **Brazilian Portuguese (pt-BR)**: every user-facing string — web UI, CLI interactive prompts, exported PDF/Markdown reports, LLM system prompts, JSON feedback fields, and error messages.
- **README is bilingual**: `README.md` (English, canonical) and `README.pt-BR.md` (pt-BR translation) are updated together in the same change; on divergence, the English version is authoritative.
- **User-facing warnings/errors** (`.env` permission warnings, missing-secret errors, CLI warnings) are user-facing → pt-BR, emitted via `logging`. Internal/debug log lines are English.

## Architecture invariants

- **Loopback only.** Bind FastAPI to `127.0.0.1:8000` and Streamlit to `127.0.0.1:8501`. Never bind `0.0.0.0`.
- **Import boundary.** `src/ui/` MUST NOT import from `src/core/`, `src/gateway/`, `src/vision/`, `src/pipeline/`, `src/db/`, or `src/export/`. The UI communicates only over HTTP (`httpx`) to `API_BASE_URL` (default `http://127.0.0.1:8000/api/v1`).
- **CLI launches servers as subprocesses** (`uvicorn src.api.main:app`, `streamlit run src/ui/app.py`), never by importing those modules.

## Security invariants

- **Zero credentials committed.** No API keys, account IDs, or tokens in code or history.
- Resolve secrets via `src/core/secrets.py`: OS keyring first, `.env` fallback (pydantic-settings). Catch `keyring.errors.NoKeyringError`.
- `.env` and `.env.*` are gitignored; `.env.example` presets safe non-secret defaults (provider, model slugs) and keeps every secret field empty.
- Never log or return raw keys (e.g. `/api/v1/health` masks the gateway provider).

## Tech stack

Python 3.12+ via `uv` · FastAPI + Pydantic v2 · Streamlit · `openai` (AsyncOpenAI) · `httpx` · Pillow + `opencv-python-headless` · `pymupdf` (PDF rasterization) · `fpdf2` (PDF export) · `aiosqlite` · `keyring` · `tenacity` · `platformdirs`.

**Model providers:** OpenRouter, Cloudflare AI Gateway, DeepSeek, or any OpenAI-compatible proxy (via `GATEWAY_PROVIDER`/`GATEWAY_BASE_URL`). DeepSeek uses bare model names — `deepseek-flash` is vision-capable (use for OCR and grading), `deepseek-v4-pro` is text-only.

## Testing & quality standards

Stack: `pytest` + `mypy` + `ruff` (user-confirmed). Tests are authored in every task but **executed only in the final Test Execution phase**; between phases the gate is compile/build only.

Canonical commands:

| Command                                 | What it does                          |
| --------------------------------------- | ------------------------------------- |
| `python -m compileall -q src tests`     | syntax-check src + tests              |
| `mypy src tests`                        | typecheck src + tests                 |
| `pytest --collect-only -q`              | collect tests without running (count) |
| `pytest -q -m "not integration"`        | run unit tests                        |
| `pytest -q -m integration`              | run integration tests                 |
| `pytest -q`                             | run the full suite                    |
| `ruff check . && ruff format --check .` | lint + format                         |

- **Gate levels:** `compile` = compileall + mypy; `build` = compile + `pytest --collect-only`. Dev tasks gate on `compile`/`build` only — never `test-*`.
- Integration tests are marked `@pytest.mark.integration` (marker registered in `pyproject.toml` under `[tool.pytest.ini_options]`).
- Tests are derived from spec acceptance criteria — never mirror the implementation. Never weaken, skip, or delete a test to make it pass.

## Spec-driven workflow

- Features live in `.specs/features/NN-name/` — the `NN` prefix is the **implementation order**.
- Each feature may contain `spec.md` (EARS acceptance criteria), `design.md`, `tasks.md` (atomic tasks + phases), and `validation.md`.
- Follow the `tlc-spec-driven` skill: Specify → Design → Tasks → Execute (atomic Conventional Commits per task), then a fresh Verifier. Project decisions live in `.specs/STATE.md`.

## Build order

```
01-platform → 02-core → 03-gateway → 04-vision → 05-transcription
→ 06-evaluation → 07-persistence → 08-export → 09-api → 10-ui
```

## Scope notes

- **Question grading is the MVP.** Essay grading (Vunesp rubric) is deferred — do not build it.
- Answer key is **optional**: when absent, the grader derives the correct answer with AI and the result flags that it did.
- The question statement (enunciado) has three sources: typed text, uploaded PDF/image, or embedded in the student's answer.
- Non-static values (OpenRouter model slugs, Vunesp line-penalty thresholds) are config-driven and re-verified at design time — never hardcoded.

### Working principles

Apply these on every change, including ones that don't go through the spec workflow:

- **Think first:** state assumptions; if something is unclear or has several readings, ask instead of picking silently.
- **Keep it simple:** the minimum code that solves the problem — no speculative features, abstractions or configurability.
- **Surgical changes:** every changed line traces to the request; don't refactor or reformat adjacent code, and clean up only what your change orphaned. Mention unrelated dead code, don't delete it.
- **Verify:** define the success check up front ("fix the bug" → a test that fails before the fix and passes after).
