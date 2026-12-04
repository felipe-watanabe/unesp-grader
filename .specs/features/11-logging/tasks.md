# Local Logging & Error Notification Tasks

## Execution Protocol (MANDATORY -- do not skip)

Implement these tasks with the `tlc-spec-driven` skill: **activate it by name and follow its Execute flow and Critical Rules.** Do not search for skill files by filesystem path. The skill is the source of truth for the full flow (per-task cycle, sub-agent delegation, adequacy review, Verifier, discrimination sensor).

**If the skill cannot be activated, STOP and tell the user - do not proceed without it.**

---

**Design**: `.specs/features/11-logging/design.md`
**Status**: Draft

---

## Test Coverage Matrix

> Generated from codebase (`AGENTS.md`, `pyproject.toml` pytest config, existing `tests/test_cli.py`, `tests/test_config.py`, `tests/test_ui_api_client.py`, `tests/test_ui_import_boundary.py`) and the spec — confirm before Execute.

| Code Layer | Required Test Type | Coverage Expectation | Location Pattern | Run Command (used only in the Test Execution phase) |
| --- | --- | --- | --- | --- |
| `src/core/config.py` (`log_level` field) | unit | Default + env override | `tests/test_config.py` | `uv run pytest -q -m "not integration"` |
| `src/core/logging.py` (path, level, redaction, rotation, fallback) | unit | All branches; 1:1 to LOG-01/03/06/07/08/09; every listed edge case | `tests/test_logging.py` | `uv run pytest -q -m "not integration"` |
| `src/cli.py` (capture + startup notification) | unit | Capture forwards each line at INFO; startup failures name the log path; non-zero exit | `tests/test_cli.py` | `uv run pytest -q -m "not integration"` |
| `src/ui/api_client.py` (log path + generic message) | unit | Path cross-checks equal to backend; message is pt-BR and includes path when supplied | `tests/test_ui_api_client.py` | `uv run pytest -q -m "not integration"` |
| `src/ui/app.py` (declarative Streamlit script) | none | Verified by static read (pt-BR, no `unsafe_allow_html`, no traceback) | — | compile/build gate only |

No integration layer: subprocess capture is unit-tested via mocks (a process-spawning integration test would be flaky and is not required by the spec).

## Gate Check Commands

> Generated from `AGENTS.md` — confirm before Execute.

> **Tests are written in every phase but executed only in the final Test Execution phase.** Gates between phases validate build/compile of src and test sources — they never run a test.

| Gate Level | Where it applies | What it proves | Command |
| --- | --- | --- | --- |
| `compile` | Every dev task (default) | src + test sources build; no test is executed | `uv run python -m compileall -q src tests && uv run mypy src tests` |
| `build` | Last task of each dev phase | Whole project builds, tests included, plus typecheck; no test is executed | `uv run python -m compileall -q src tests && uv run mypy src tests && uv run pytest --collect-only -q` |
| `test-unit` | Test Execution phase only | Unit tests pass | `uv run pytest -q -m "not integration"` |
| `test-all` | Test Execution phase only (final task) | Full suite + lint pass; executed count reconciles with authored count | `uv run pytest -q && uv run ruff check . && uv run ruff format --check .` |

**Count command:** `uv run pytest --collect-only -q`
**Compile command covers test sources:** yes — `compileall` globs `tests/` and `mypy src tests` typechecks them.

---

## Execution Plan

Phases are ordered and run sequentially — each phase completes before the next begins, and tasks within a phase execute in order.

### Phase 1: Logging Foundation

**Worker profile**: judgement

Config field, then the logging module: path + level, redaction, rotating handler with fallback.

```
T1 → T4
T2 → T3 → T4
```

### Phase 2: CLI Capture & Notification

**Worker profile**: judgement

The CLI becomes the single writer and names the log path on startup failures.

```
T5 → T6
```

### Phase 3: UI Error Message with Path

**Worker profile**: judgement

The UI resolves the path locally and appends it to unexpected-error messages.

```
T7 → T8
```

### Phase 4: Test Execution

**Worker profile**: test-execution

Reserved final phase. The only place tests are executed.

```
T9 → T10
```

---

## Task Breakdown

### T1: Configurable log level setting

**What**: Add `log_level: str = "INFO"` to `Settings`, update the class docstring, and add a `LOG_LEVEL` entry to `.env.example`.
**Where**: `src/core/config.py` (modify), `.env.example` (modify)
**Depends on**: None
**Reuses**: existing `Settings` pydantic-settings pattern (`env_file=".env"`, case-insensitive env mapping)
**Requirement**: LOG-09

**Tools**:

- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `Settings.log_level` defaults to `"INFO"`
- [x] `LOG_LEVEL=DEBUG` in the environment overrides it (case-insensitive)
- [x] `.env.example` documents `LOG_LEVEL` with the valid values `DEBUG|INFO|WARNING|ERROR`
- [x] `Settings` docstring no longer claims every field defaults to empty
- [x] Unit tests written for every Done-when criterion
- [x] Compile gate passes: `uv run python -m compileall -q src tests && uv run mypy src tests`
- [x] Test count: 3 test cases declared

**Tests**: unit
**Gate**: compile

---

### T2: Log path helpers, constants, and level resolution

**What**: Add `LOG_DIR_NAME`, `LOG_FILE_NAME`, `MAX_LOG_BYTES`, `BACKUP_COUNT`, `get_log_dir()`, `get_log_path()`, `resolve_log_level()`.
**Where**: `src/core/logging.py` (new)
**Depends on**: None
**Reuses**: `src/db/repository.py:123` `get_data_dir()` convention (`platformdirs.user_data_dir("unesp-grader")`)
**Requirement**: LOG-01, LOG-09

**Tools**:

- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `get_log_dir()` returns `Path(platformdirs.user_data_dir("unesp-grader")) / "logs"`
- [x] `get_log_path()` returns `get_log_dir() / "unesp-grader.log"`
- [x] `MAX_LOG_BYTES == 5 * 1024 * 1024` and `BACKUP_COUNT == 5`
- [x] `resolve_log_level("debug") == logging.DEBUG`, `"INFO" → INFO`, and invalid input → `INFO`
- [x] Unit tests written for every Done-when criterion
- [x] Compile gate passes: `uv run python -m compileall -q src tests && uv run mypy src tests`
- [x] Test count: 5 test cases declared

**Tests**: unit
**Gate**: compile

---

### T3: Secret redaction filter

**What**: Add `SecretRedactionFilter(logging.Filter)` that masks configured secret values and credential headers.
**Where**: `src/core/logging.py` (modify)
**Depends on**: T2
**Reuses**: stdlib `logging.Filter`
**Requirement**: LOG-03

**Tools**:

- MCP: NONE
- Skill: NONE

**Done when**:

- [x] Filter masks a configured secret value (e.g. `sk-...`) in the rendered record as `<redacted>`
- [x] Filter masks `authorization`, `api-key`, `x-api-key`, `cf-aig-authorization` header values and `Bearer <token>`
- [x] Filter leaves non-secret text unchanged
- [x] Unit tests written for every Done-when criterion
- [x] Compile gate passes: `uv run python -m compileall -q src tests && uv run mypy src tests`
- [x] Test count: 5 test cases declared

**Tests**: unit
**Gate**: compile

---

### T4: Rotating file handler with fallback

**What**: Add `configure_logging()` — marker handler, rotation, redaction, pt-BR fallback on unwritable dir.
**Where**: `src/core/logging.py` (modify)
**Depends on**: T1, T3
**Reuses**: `logging.handlers.RotatingFileHandler`, `SecretRedactionFilter` (T3), `resolve_log_level` (T2)
**Requirement**: LOG-01, LOG-06, LOG-07, LOG-08

**Tools**:

- MCP: NONE
- Skill: NONE

**Done when**:

- [x] Creates the parent dir and the log file on first write (missing-file edge case)
- [x] Returns the resolved `Path` and writes records to it at the given `level`
- [x] Re-configuration removes any prior marker handler (idempotent — no duplicate lines)
- [x] Rotation: after exceeding `MAX_LOG_BYTES` (monkeypatched small in tests), backups appear and the oldest is pruned beyond `BACKUP_COUNT`
- [x] A secret passed via `secrets=` is masked in the emitted record
- [x] Unwritable dir returns `None` and does not crash (logs a pt-BR warning)
- [x] Unit tests written for every Done-when criterion and listed edge case
- [x] Build gate passes: `uv run python -m compileall -q src tests && uv run mypy src tests && uv run pytest --collect-only -q`
- [x] Test count: 8 test cases declared

**Tests**: unit
**Gate**: build

---

### T5: Subprocess output capture

**What**: Add `_forward_output()`, `_spawn_reader()`, and pipe subprocess stdout/stderr in `_start_api()`/`_start_ui()`; update the `Popen[bytes]` annotations to `Popen[str]`.
**Where**: `src/cli.py` (modify)
**Depends on**: T4
**Reuses**: existing `_startup_kwargs()`, `threading`
**Requirement**: LOG-02

**Tools**:

- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `_start_api()` and `_start_ui()` pass `stdout=PIPE, stderr=STDOUT, text=True, encoding="utf-8", errors="replace"`
- [x] `_spawn_reader()` starts a daemon thread reading `process.stdout`
- [x] `_forward_output()` forwards each rstrip'd line to the logger at `INFO`
- [x] `_api_process`/`_ui_process`/`_start_*` annotations updated to `Popen[str]` (mypy clean)
- [x] Unit tests written for every Done-when criterion
- [x] Compile gate passes: `uv run python -m compileall -q src tests && uv run mypy src tests`
- [x] Test count: 5 test cases declared

**Tests**: unit
**Gate**: compile

---

### T6: Startup notification names the log path

**What**: Resolve level + secrets from settings, call `configure_logging()` in `_launch_app()`/`run_api_only()`, and include the resolved path in timeout/port messages.
**Where**: `src/cli.py` (modify)
**Depends on**: T1, T5
**Reuses**: `src.core.logging.configure_logging`/`resolve_log_level`; `src.core.config.get_settings`; existing `logger.error` + `SystemExit(1)` flow
**Requirement**: LOG-05, LOG-09

**Tools**:

- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `_launch_app()` and `run_api_only()` call `configure_logging(level=resolve_log_level(settings.log_level), secrets=[gateway_api_key if set])` once before spawning
- [x] Backend-timeout message includes the log path (still pt-BR, still `SystemExit(1)`)
- [x] Port-in-use message includes the log path (still pt-BR, still `SystemExit(1)`)
- [x] Path is omitted when `configure_logging()` returns `None` (no misleading path)
- [x] Existing CLI tests updated: autouse fixture monkeypatches `configure_logging`; `make_process_mock` exposes an iterable `stdout`
- [x] Unit tests written for every Done-when criterion
- [x] Build gate passes: `uv run python -m compileall -q src tests && uv run mypy src tests && uv run pytest --collect-only -q`
- [x] Test count: 7 test cases declared

**Tests**: unit
**Gate**: build

---

### T7: UI log path and generic message

**What**: Add `get_log_path()` and `generic_error_message()` to the UI client; cross-check against the backend path.
**Where**: `src/ui/api_client.py` (modify)
**Depends on**: T2
**Reuses**: `GENERIC_ERROR_MESSAGE`, `platformdirs`
**Requirement**: LOG-04

**Tools**:

- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `get_log_path()` resolves the same path as `src.core.logging.get_log_path()` (cross-check test)
- [x] `generic_error_message(log_path)` is pt-BR and includes the path when supplied
- [x] `generic_error_message()` with no path equals `GENERIC_ERROR_MESSAGE`
- [x] Unit tests written for every Done-when criterion, including the backend cross-check
- [x] Compile gate passes: `uv run python -m compileall -q src tests && uv run mypy src tests`
- [x] Test count: 5 test cases declared

**Tests**: unit
**Gate**: compile

---

### T8: App error handler shows path and logs traceback

**What**: Switch the unexpected-error branches in `app.py` to log the traceback and show the path-bearing message.
**Where**: `src/ui/app.py` (modify)
**Depends on**: T7
**Reuses**: `_call()` wrapper, `_render_health_badge()`, existing `st.error`
**Requirement**: LOG-04

**Tools**:

- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `_call()` generic `except Exception` logs via `logging.exception` and shows `generic_error_message(get_log_path())`
- [x] `_render_health_badge()` generic `except Exception` does the same
- [x] The `st.error(GENERIC_ERROR_MESSAGE)` at the evaluate step uses `generic_error_message(get_log_path())`
- [x] Expected `ApiError` branches are unchanged (no path on validation/backend messages)
- [x] Build gate passes: `uv run python -m compileall -q src tests && uv run mypy src tests && uv run pytest --collect-only -q`

**Tests**: none (declarative script; verified by static read)
**Gate**: build

---

### T9: Run unit tests and fix failures

**What**: Execute the unit suite; triage and fix every failure.
**Where**: project test suite (fixes touch only files implicated by a failure)
**Depends on**: T8
**Reuses**: Gate Check Commands (`test-unit`)

**Tools**:

- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `uv run pytest -q -m "not integration"` exits 0
- [x] Executed count matches the sum of unit tests authored (38 new + 333 baseline), no deletions or skips
- [x] Each fix is its own atomic commit; no test weakened, skipped, or deleted

**Tests**: run-only
**Gate**: test-unit

---

### T10: Full-suite run and count reconciliation

**What**: Run the full suite plus lint once; reconcile executed vs authored counts.
**Where**: project test suite
**Depends on**: T9
**Reuses**: Gate Check Commands (`test-all`)

**Tools**:

- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `uv run pytest -q && uv run ruff check . && uv run ruff format --check .` exits 0
- [x] Executed count = 444 total (371 unit + 73 integration); every skip justified

**Tests**: run-only
**Gate**: test-all

---

## Phase Execution Map

```
Phase 1 → Phase 2 → Phase 3 → Phase 4 (Test Execution)

Phase 1:  T1 → T4
          T2 → T3 → T4
Phase 2:  T5 → T6
Phase 3:  T7 → T8
Phase 4:  T9 → T10
```

Execution is strictly sequential — no intra-phase parallelism. Cross-phase dependencies (T5←T4, T6←T1, T7←T2, T9←T8) point backward only and are recorded in each task's `Depends on`. Dev phases (T1–T8) total 8 tasks, which fits a single ~7-task batch; they execute inline (no sub-agents). The Test Execution phase (T9–T10) always runs last and is never packed into a dev batch.

---

## Task Granularity Check

| Task | Scope | Status |
| --- | --- | --- |
| T1: config field + .env.example | 1 field + 1 doc entry (cohesive) | ✅ Granular |
| T2: path + level helpers | 1 module, 1 concept | ✅ Granular |
| T3: redaction filter | 1 class | ✅ Granular |
| T4: configure_logging | 1 function + handler wiring | ✅ Granular |
| T5: subprocess capture | 2 small helpers + 2 spawn edits (one cohesive change) | ✅ Granular |
| T6: startup notification | 1 wiring change + message edits | ✅ Granular |
| T7: UI path + message | 2 small functions (one cohesive change) | ✅ Granular |
| T8: app error handler | 3 call-site edits in one file | ✅ Granular |

---

## Diagram-Definition Cross-Check

| Task | Depends On (task body) | Diagram Shows | Status |
| --- | --- | --- | --- |
| T1 | None | — | ✅ Match |
| T2 | None | — | ✅ Match |
| T3 | T2 | T2 → T3 | ✅ Match |
| T4 | T1, T3 | T1 → T4, T3 → T4 | ✅ Match |
| T5 | T4 | T4 → T5 | ✅ Match |
| T6 | T1, T5 | T5 → T6, (T1 cross-phase) | ✅ Match |
| T7 | T2 | (T2 cross-phase) | ✅ Match |
| T8 | T7 | T7 → T8 | ✅ Match |
| T9 | T8 | T8 → T9 | ✅ Match |
| T10 | T9 | T9 → T10 | ✅ Match |

---

## Test Co-location Validation

| Task | Code Layer Created/Modified | Matrix Requires | Task Says | Status |
| --- | --- | --- | --- | --- |
| T1: log_level setting | `src/core/config.py` | unit | unit | ✅ OK |
| T2: path/level helpers | `src/core/logging.py` | unit | unit | ✅ OK |
| T3: redaction filter | `src/core/logging.py` | unit | unit | ✅ OK |
| T4: configure_logging | `src/core/logging.py` | unit | unit | ✅ OK |
| T5: capture | `src/cli.py` | unit | unit | ✅ OK |
| T6: notification | `src/cli.py` | unit | unit | ✅ OK |
| T7: UI path + message | `src/ui/api_client.py` | unit | unit | ✅ OK |
| T8: app error handler | `src/ui/app.py` | none | none | ✅ OK |
