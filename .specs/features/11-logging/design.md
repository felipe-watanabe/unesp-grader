# Local Logging & Error Notification Design

**Spec**: `.specs/features/11-logging/spec.md`
**Status**: Draft

---

## Architecture Overview

A single process — the CLI orchestrator — owns the log file. It configures a rotating handler on the root logger for its own messages, and it captures the FastAPI (`uvicorn`) and Streamlit subprocess output by redirecting their stdout/stderr into a pipe and forwarding each line through the same logger. The UI stays a thin client: it never writes the file, it only resolves the path locally to display it in error messages (because the API may be the thing that is down when the error appears).

```mermaid
graph TD
    CLI["src/cli.py (single writer)"] --> CFG["src/core/logging.py configure_logging()"]
    CFG --> RFH["RotatingFileHandler (5 MB x 5, redaction filter)"]
    RFH --> LOG["<user_data_dir>/logs/unesp-grader.log"]
    API["uvicorn (FastAPI)"] -- "stdout+stderr pipe" --> FWD["reader thread"]
    UI["streamlit (UI)"] -- "stdout+stderr pipe" --> FWD
    FWD --> CLI
    CLI -- "logger.info(line)" --> RFH
    UI -- "get_log_path() (local, display only)" --> LOG
```

**Why a single writer:** `RotatingFileHandler` tracks its own byte count and rotates by renaming the file. If the subprocesses wrote to a second file descriptor on the same path, they would keep writing to the renamed inode after rotation. Piping everything through the CLI's handler keeps rotation correct and the file a single, coherent artifact.

---

## Code Reuse Analysis

### Existing Components to Leverage

| Component | Location | How to Use |
| --- | --- | --- |
| Data-dir convention | `src/db/repository.py:123` `get_data_dir()` | Same `platformdirs.user_data_dir("unesp-grader")` root for the `logs/` subfolder |
| pt-BR error wrapper | `src/ui/api_client.py:31` `GENERIC_ERROR_MESSAGE`, `_call()` in `app.py:90` | Extend the unexpected-error branch to append the log path |
| CLI launch/error flow | `src/cli.py:178` `_launch_app`, `:120` `_shutdown`, `:163` `_build_parser` | Add logging setup + output capture at the spawn points |
| Import-boundary convention | `tests/test_ui_import_boundary.py` | New UI code must keep importing only stdlib/third-party |

### Integration Points

| System | Integration Method |
| --- | --- |
| FastAPI (`uvicorn`) | Capture stdout/stderr via `subprocess.PIPE`; no code change to the API |
| Streamlit UI | Capture stdout/stderr via `subprocess.PIPE`; UI resolves the path locally for display |
| OS keyring / `.env` | `LOG_LEVEL` is read from `.env`/env via `Settings.log_level`; the redaction filter is fed the resolved `gateway_api_key` |

---

## Components

### `src/core/config.py` (modify)

- **Purpose**: Expose the tunable log level as a setting.
- **Interfaces**: `log_level: str = "INFO"` added to `Settings` (sourced from `LOG_LEVEL` in `.env`/env, case-insensitive). Docstring updated — the "every field defaults to empty" wording no longer holds for this one.

### `src/core/logging.py` (new)

- **Purpose**: Resolve the log path, resolve the log level, and install the rotating, redacting file handler.
- **Location**: `src/core/logging.py`
- **Interfaces**:
  - `LOG_DIR_NAME: str = "logs"`, `LOG_FILE_NAME: str = "unesp-grader.log"`, `MAX_LOG_BYTES: int = 5 * 1024 * 1024`, `BACKUP_COUNT: int = 5`
  - `get_log_dir() -> Path` — `<user_data_dir("unesp-grader")>/logs`
  - `get_log_path() -> Path` — `get_log_dir() / LOG_FILE_NAME`
  - `resolve_log_level(raw: str) -> int` — maps `DEBUG`/`INFO`/`WARNING`/`ERROR` (case-insensitive) to the `logging` constants via `logging.getLevelNamesMapping()`, returning `logging.INFO` for anything else.
  - `class SecretRedactionFilter(logging.Filter)` — `__init__(secrets: Iterable[str] = ())`; rewrites each record's rendered message so configured secret values and credential headers (`authorization`, `api-key`, `x-api-key`, `cf-aig-authorization`, `Bearer <token>`) are replaced with `<redacted>`.
  - `configure_logging(log_path: Path | None = None, *, level: int = logging.INFO, secrets: Iterable[str] = ()) -> Path | None` — creates the parent dir, removes any prior handler of its own marker type from the root logger, installs a `RotatingFileHandler` (given `level`, `SecretRedactionFilter(secrets)`, `%(asctime)s %(levelname)s %(name)s: %(message)s`), and returns the resolved path. On `OSError` it logs a pt-BR warning and returns `None` (fallback to console, no file).
- **Dependencies**: stdlib `logging`/`logging.handlers`, `platformdirs`, `pathlib`.
- **Reuses**: the `user_data_dir("unesp-grader")` convention from `src/db/repository.py`.

### `src/cli.py` (modify)

- **Purpose**: Become the single writer: configure logging, capture both subprocesses, and name the log path in startup-failure messages.
- **Location**: `src/cli.py`
- **Interfaces**:
  - `_forward_output(stream: Iterable[str], logger: logging.Logger) -> None` — forwards each line (rstripped) to `logger.info`, run in a daemon thread.
  - `_spawn_reader(process: subprocess.Popen[str]) -> None` — starts the daemon reader on `process.stdout`.
  - `_start_api()` / `_start_ui()` — now pass `stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace"` and call `_spawn_reader`; the `_api_process`/`_ui_process` globals and return types move from `Popen[bytes]` to `Popen[str]`.
  - `_launch_app()` / `run_api_only()` — resolve `level = resolve_log_level(get_settings().log_level)` and `secrets = [get_settings().gateway_api_key]` (when non-empty), call `configure_logging(level=level, secrets=secrets)`, store the resolved path in module state, and include it in the pt-BR timeout/port messages (still `logger.error`, still `SystemExit(1)`).
- **Dependencies**: `src.core.logging.configure_logging`, `threading`, `subprocess`.
- **Reuses**: existing `_startup_kwargs`, `_shutdown`, signal/atexit lifecycle.

### `src/ui/api_client.py` (modify)

- **Purpose**: Own the UI-side log-path resolution and the path-bearing generic error message.
- **Location**: `src/ui/api_client.py`
- **Interfaces**:
  - `get_log_path() -> Path` — same well-known path as the backend (local, so it works even when the API is down).
  - `generic_error_message(log_path: Path | None = None) -> str` — pt-BR unexpected-error text; when a path is supplied, appends where the details were saved.
- **Dependencies**: `platformdirs`, `pathlib`.
- **Reuses**: existing `GENERIC_ERROR_MESSAGE` remains for the no-path case.

### `src/ui/app.py` (modify)

- **Purpose**: Show the path on unexpected errors and record the traceback to stderr (captured by the CLI).
- **Location**: `src/ui/app.py`
- **Interfaces**: the generic `except Exception` branches in `_call()` (line 96) and `_render_health_badge()` (line 129), plus the `st.error(GENERIC_ERROR_MESSAGE)` at line 362, switch to `logging.exception(...)` + `st.error(generic_error_message(get_log_path()))`. Expected `ApiError` messages stay as-is (no path — they are validation/backend messages, not crashes).
- **Dependencies**: `src.ui.api_client.get_log_path`/`generic_error_message`, stdlib `logging`.
- **Reuses**: existing `_call` wrapper and pt-BR strings.

---

## Data Models

None — this feature adds no persisted schema. The log file format is line-oriented text; no structured model is introduced.

---

## Error Handling Strategy

| Error Scenario | Handling | User Impact |
| --- | --- | --- |
| Log dir unwritable / missing permission | `configure_logging` returns `None`, logs a pt-BR warning to stderr, no file handler | App keeps running; logs go to console only |
| Subprocess emits a line | Forwarded through the logger; decode failures use `errors="replace"` | No crash; text is best-effort |
| Unexpected UI exception | `logging.exception(...)` + `st.error(generic_error_message(get_log_path()))` | Friendly pt-BR message + log path, no traceback |
| Backend not healthy / port in use | `logger.error` pt-BR message including the log path, `SystemExit(1)` | Non-zero exit with actionable message |

---

## Risks & Concerns

| Concern | Location (file:line) | Impact | Mitigation |
| --- | --- | --- | --- |
| Subprocess output could be double-logged if uvicorn/streamlit loggers both propagate to root and write stderr | `src/cli.py:47` | Duplicate lines in the log | Verify in Test Execution with a sentinel-line test; if duplication appears, set `propagate = False` on the forwarded subprocess logger |
| `configure_logging` writes to the real user dir during tests | `src/cli.py` (new call sites) | Tests pollute `~/.local/share/unesp-grader/logs` | Autouse test fixture monkeypatches `cli.configure_logging`; logging unit tests use `tmp_path` |
| Path logic duplicated between backend and UI | `src/core/logging.py`, `src/ui/api_client.py` | Drift between displayed and actual path | Cross-check unit test asserts both functions resolve to the same path |
| Existing CLI tests assume `Popen` returns a bare `Mock` (no `.stdout`) | `tests/test_cli.py:26` | Reader thread iterating a non-iterable mock | Update `make_process_mock` to expose an empty iterable `stdout` |
| Rotation threshold (5 MB) makes a naive unit test slow | `src/core/logging.py` `MAX_LOG_BYTES` | A rotation test writing 5 MB per run | Keep `MAX_LOG_BYTES` a module constant the test monkeypatches to a tiny value |
| `text=True` changes the `Popen` stream type | `src/cli.py:35-36` | mypy errors on `Popen[bytes]` annotations | Update `_api_process`/`_ui_process`/`_start_*` annotations to `Popen[str]` |

---

## Tech Decisions (only non-obvious ones)

| Decision | Choice | Rationale |
| --- | --- | --- |
| Capture mechanism | Pipe subprocess stdout/stderr into the CLI logger | Single writer keeps rotation correct |
| Handler target | Root logger | Captures `src.cli`, `src.core.*`, and the forwarded subprocess lines uniformly |
| Redaction | `SecretRedactionFilter` on the file handler | Defense-in-depth for LOG-03 without resolving secrets at startup (the CLI feeds the `.env`-resolved key) |
| Log level source | `Settings.log_level` (`LOG_LEVEL` env), default `INFO` | Config-driven per AGENTS.md; `DEBUG` available without a code change |
| UI path source | Local `platformdirs` resolution (no API call) | The API may be down when the error must be shown |
| Re-configuration | Remove prior marker handler before installing | Keeps repeated calls (and the test suite) from accumulating handlers |
