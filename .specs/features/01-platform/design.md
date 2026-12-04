# Platform Design

**Spec**: `.specs/features/01-platform/spec.md`
**Status**: Draft

---

## Architecture Overview

The app is a loopback client-server pair: FastAPI (`127.0.0.1:8000`) and Streamlit (`127.0.0.1:8501`). The CLI orchestrates both as **subprocesses** (never imports), waits for the API to be healthy, opens the browser, and tears everything down on shutdown.

```mermaid
graph TD
    CLI["src/cli.py orchestrator"] -->|"subprocess: uvicorn src.api.main:app"| API["FastAPI 127.0.0.1:8000"]
    CLI -->|"subprocess: streamlit run src/ui/app.py"| UI["Streamlit 127.0.0.1:8501"]
    CLI -->|"poll GET /api/v1/health"| API
    CLI -->|"webbrowser.open"| Browser["default browser"]
```

The CLI references `src.api.main:app` and `src/ui/app.py` as **command-line strings**, so it neither imports those packages nor blocks on them at import time. This keeps the import boundary intact and lets `platform` build before the backend packages exist.

---

## Components

### CLI orchestrator (`src/cli.py`)

- **Purpose**: Start the API, wait for health, start the UI, open the browser, and shut both down cleanly.
- **Location**: `src/cli.py`
- **Interfaces**:
  - `main() -> None` — `unesp-grader` entrypoint: start API → poll health → start UI → open browser → block until signal → shutdown.
  - `_start_api() -> subprocess.Popen` — spawn `uvicorn` bound to `127.0.0.1:8000`.
  - `_wait_healthy(url, timeout=30) -> None` — poll `GET /api/v1/health` until HTTP 200.
  - `_start_ui() -> subprocess.Popen` — spawn Streamlit bound to `127.0.0.1:8501`.
  - `_shutdown() -> None` — terminate both children (plus `atexit` backstop).
  - `run_api_only() -> None` — start only the API and block.
  - `run_set_secrets() -> None` — invoke the interactive secrets manager.
- **Dependencies**: `subprocess`, `httpx` (health poll), `webbrowser`, `signal`, `atexit`, `sys`.
- **Reuses**: `src/core/secrets` (for `set-secrets`, once core exists).

### Scaffolding files

`pyproject.toml`, `.gitignore`, `.env.example`, `.gitattributes`, `.pre-commit-config.yaml`, `.streamlit/config.toml`, `README.md`.

---

## Error Handling Strategy

| Error Scenario | Handling | User Impact |
| --- | --- | --- |
| API not healthy within 30s | Terminate backend, exit non-zero | Startup fails loudly |
| Default browser fails to open | Log a warning, continue | App still runs; user opens manually |
| SIGINT/SIGTERM (or Windows termination) | Terminate both children; `atexit` backstop | Clean shutdown, no orphaned servers |

---

## Tech Decisions (only non-obvious ones)

| Decision | Choice | Rationale |
| --- | --- | --- |
| Process lifecycle on Windows | `subprocess` with `CREATE_NEW_PROCESS_GROUP`, `terminate()`/`kill()`, plus `atexit` backstop | POSIX signals alone don't cleanly kill Windows process trees |
| Readiness signal | Poll `/api/v1/health` until 200, cap 30s | Deterministic cross-platform readiness check |
| Packaging | `uv` + `pyproject.toml` + `uv.lock` | Mandated by the initial spec |

---

## Risks & Concerns

> None found - greenfield project; no existing code to conflict with.
