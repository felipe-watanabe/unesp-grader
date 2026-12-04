# Platform Scaffolding & CLI Orchestrator Specification

## Problem Statement

The app is a local-first, cross-platform tool that pairs a FastAPI backend with a Streamlit UI. Without a single, Windows-safe orchestrator, a user must start two servers by hand and clean them up manually. The repository also needs packaging and git hygiene so no secret or generated artifact is ever committed to a public account.

## Goals

- [ ] `uv run unesp-grader` brings up the backend and UI on loopback and tears both down cleanly on Windows 10/11, Ubuntu, and macOS.
- [ ] The repository ships with a zero-credential policy enforced by `.gitignore`, `.env.example`, and gitleaks.

## Out of Scope

| Feature | Reason |
| --- | --- |
| Mobile clients (Flutter/Tauri) | Only the loopback boundary is prepared now; the clients come later |
| Installer / auto-update packaging | Local `uv`-managed runtime is sufficient for MVP |
| Docker / server deployment | The app is loopback-only by design |

## Assumptions & Open Questions

| Assumption / decision | Chosen default | Rationale | Confirmed? |
| --- | --- | --- | --- |
| Windows child-process lifecycle | stdlib `subprocess` with `CREATE_NEW_PROCESS_GROUP` plus an `atexit` backstop; add `psutil` only if `terminate()`/`kill()` proves insufficient | The initial spec names stdlib plus psutil; stdlib alone covers the MVP and avoids an extra dependency | y |
| API readiness signal | Poll `GET /api/v1/health` until HTTP 200, capped at 30 seconds | A bounded health poll is the reliable cross-platform readiness check | y |
| Runtime | Python 3.12+ managed by `uv` (`pyproject.toml` + `uv.lock`) | Mandated by the initial spec | y |

**Open questions:** none - all resolved or logged above.

## User Stories

### P1: Launch the app end-to-end ⭐ MVP

**User Story**: As a UNESP exam grader, I want one command that starts the whole app locally so I can begin grading without manual server setup.

**Why P1**: This is the entry point; nothing else is usable without it.

**Acceptance Criteria**:

1. WHEN a user runs `uv run unesp-grader` THEN the system SHALL start the FastAPI server bound to `127.0.0.1:8000` in a background subprocess and poll `GET /api/v1/health` until it returns HTTP 200 before launching the UI.
2. WHEN the API reports healthy THEN the system SHALL start Streamlit bound to `127.0.0.1:8501` and open `http://127.0.0.1:8501` in the default browser.
3. IF the API does not become healthy within 30 seconds THEN the system SHALL terminate the backend subprocess and exit with a non-zero status.
4. WHEN the user sends SIGINT or SIGTERM (or the process is terminated on Windows) THEN the system SHALL terminate both the API and UI child processes and exit cleanly.

**Independent Test**: Run `uv run unesp-grader`; observe the browser open and both servers respond; press Ctrl-C and confirm both ports stop listening.

### P2: Standalone subcommands

**User Story**: As a developer testing a future external client, I want `api-only` and `set-secrets` subcommands so I can run the backend without the UI and set credentials interactively.

**Why P2**: Enables external-client testing and credential setup, but is not required for the core grading flow.

**Acceptance Criteria**:

1. WHEN a user runs `uv run unesp-grader api-only` THEN the system SHALL start only the FastAPI server on `127.0.0.1:8000` and SHALL NOT launch Streamlit.
2. WHEN a user runs `uv run unesp-grader set-secrets` THEN the system SHALL invoke the interactive secrets manager and SHALL NOT print credential values to the console.

**Independent Test**: Run each subcommand and confirm only the expected process starts.

### P2: Repository hygiene

**User Story**: As the repository owner, I want git hygiene so no secret or generated artifact can ever be committed to a public repo.

**Why P2**: Safety net for the zero-credential policy; essential before the repo is shared.

**Acceptance Criteria**:

1. The system SHALL ship `.gitignore` (ignoring `.env`, `.env.*` except `.env.example`, `*.db`, `*.sqlite*`, `data/`, `uploads/`, `.venv/`, `__pycache__/`), `.gitattributes` (`* text=auto eol=lf`), and `.pre-commit-config.yaml` configured with gitleaks.
2. IF a commit contains a secret pattern THEN the gitleaks pre-commit hook SHALL block the commit.

**Independent Test**: Attempt to commit a file containing a fake API key; confirm gitleaks rejects it.

## Edge Cases

- IF the default browser cannot be opened THEN the system SHALL log a warning and continue without crashing.
- IF Streamlit is already bound to `127.0.0.1:8501` THEN the system SHALL surface a clear startup error.

## Requirement Traceability

| Requirement ID | Story | Phase | Status |
| --- | --- | --- | --- |
| PLAT-01 | P1: Launch the app end-to-end | - | Pending |
| PLAT-02 | P1: Launch the app end-to-end | - | Pending |
| PLAT-03 | P1: Launch the app end-to-end | - | Pending |
| PLAT-04 | P1: Launch the app end-to-end | - | Pending |
| PLAT-05 | P2: Standalone subcommands | - | Pending |
| PLAT-06 | P2: Standalone subcommands | - | Pending |
| PLAT-07 | P2: Repository hygiene | - | Pending |
| PLAT-08 | P2: Repository hygiene | - | Pending |

**Coverage:** 8 total, 0 mapped to tasks, 8 unmapped ⚠️

## Success Criteria

- [ ] `uv run unesp-grader` starts and stops cleanly on Windows 10/11, Ubuntu, and macOS.
- [ ] The repository passes a gitleaks scan with zero findings.
