# Platform Tasks

## Execution Protocol (MANDATORY -- do not skip)

Implement these tasks with the `tlc-spec-driven` skill: **activate it by name and follow its Execute flow and Critical Rules.** Do not search for skill files by filesystem path. The skill is the source of truth for the full flow (per-task cycle, sub-agent delegation, adequacy review, Verifier, discrimination sensor).

**If the skill cannot be activated, STOP and tell the user - do not proceed without it.**

---

**Design**: `.specs/features/01-platform/design.md`
**Status**: Draft

---

## Test Coverage Matrix

> Generated from `AGENTS.md` (project guidelines) and spec. Stack: pytest + mypy + ruff.

| Code Layer | Required Test Type | Coverage Expectation | Location Pattern | Run Command (used only in the Test Execution phase) |
| --- | --- | --- | --- | --- |
| Domain (CLI orchestration) | unit | All branches; 1:1 to spec ACs (PLAT-01..06); every listed edge case | `tests/test_cli.py` | `pytest -q -m "not integration"` |
| Config / scaffolding | none | compile/build gate only | - | compile gate only |

## Gate Check Commands

> From `AGENTS.md`. Tests are written in every phase but executed only in the final Test Execution phase.

| Gate Level | Where it applies | What it proves | Command |
| --- | --- | --- | --- |
| `compile` | Every dev task (default) | src + test sources build; no test is executed | `python -m compileall -q src tests && mypy src tests` |
| `build` | Last task of each dev phase | Whole project builds, tests collect, plus typecheck; no test is executed | `python -m compileall -q src tests && mypy src tests && pytest --collect-only -q` |
| `test-unit` | Test Execution phase only | Unit tests pass | `pytest -q -m "not integration"` |
| `test-all` | Test Execution phase only (final task) | Full suite + lint pass; executed count reconciles with authored count | `pytest -q && ruff check . && ruff format --check .` |

**Count command:** `pytest --collect-only -q`
**Compile command covers test sources:** yes - both `compileall` and `mypy` include `tests/`.

---

## Execution Plan

Phases are ordered and run sequentially - each phase completes before the next begins, and tasks within a phase execute in order.

### Phase 1: Project scaffolding

**Worker profile**: mechanical

Create the project skeleton and tooling so every later feature has a home and the gate commands work. (The project `README.md` and `AGENTS.md` already exist at the repo root.)

```
T1 -> T2 -> T3 -> T4
```

### Phase 2: CLI orchestrator

**Worker profile**: judgement

The cross-platform process orchestrator (launch, health gate, browser, shutdown, subcommands).

```
T5 -> T6 -> T7
```

### Phase 3: Test Execution

**Worker profile**: test-execution

Reserved final phase. The only place tests are executed.

```
T8 -> T9
```

---

## Task Breakdown

### T1: Create `pyproject.toml` and package skeleton

**What**: Project metadata, `[project.scripts]`, full dependency list, and pytest/mypy/ruff config, plus the empty `src/` and `tests/` packages.
**Where**: `pyproject.toml`
**Depends on**: None
**Reuses**: N/A (greenfield)
**Requirement**: PLAT-01 (scripts entry), PLAT-07 (tooling)

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `pyproject.toml` declares Python 3.12+ and `[project.scripts] unesp-grader = "src.cli:main"`
- [x] Dependencies list: fastapi, uvicorn, pydantic, pydantic-settings, openai, httpx, streamlit, pillow, opencv-python-headless, fpdf2, aiosqlite, keyring, tenacity, platformdirs, pymupdf, python-multipart
- [x] Dev dependencies in a `[dependency-groups]` dev group: pytest, pytest-asyncio, mypy, ruff
- [x] `[tool.pytest.ini_options]` registers `markers = ["integration"]` and `asyncio_mode = "auto"`
- [x] `[tool.mypy]` and `[tool.ruff]` sections present
- [x] `src/__init__.py` and `tests/__init__.py` exist
- [x] Compile gate passes: `python -m compileall -q src tests && mypy src tests`

**Tests**: none
**Gate**: compile

---

### T2: Align `.gitignore` and `.env.example`

**What**: The zero-credential ignore rules and the env template (preset non-secrets, empty secrets). Both files already exist at the repo root — extend, don't clobber.
**Where**: `.gitignore`
**Depends on**: T1
**Reuses**: N/A
**Requirement**: PLAT-07

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `.gitignore` ignores `.env`, `.env.*` (except `.env.example`), `*.db`, `*.sqlite*`, `data/`, `uploads/`, `.venv/`, `__pycache__/`
- [x] `.env.example` lists `GATEWAY_PROVIDER`, `GATEWAY_BASE_URL`, `GATEWAY_API_KEY`, `CF_ACCOUNT_ID`, `CF_GATEWAY_ID`, `OCR_MODEL`, `ESSAY_GRADER_MODEL`, `STEM_GRADER_MODEL` — non-secret fields preset (`GATEWAY_PROVIDER=deepseek`, model slugs `deepseek-flash`), every secret field empty
- [x] Compile gate passes: `python -m compileall -q src tests && mypy src tests`

**Tests**: none
**Gate**: compile

---

### T3: Create `.gitattributes` and `.pre-commit-config.yaml`

**What**: LF line-ending enforcement and the gitleaks pre-commit guard.
**Where**: `.gitattributes`
**Depends on**: T2
**Reuses**: N/A
**Requirement**: PLAT-07, PLAT-08

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `.gitattributes` enforces `* text=auto eol=lf`
- [x] `.pre-commit-config.yaml` configures gitleaks to block commits containing secret patterns
- [x] Compile gate passes: `python -m compileall -q src tests && mypy src tests`

**Tests**: none
**Gate**: compile

---

### T4: Create `.streamlit/config.toml`

**What**: Streamlit loopback/headless/telemetry-off configuration.
**Where**: `.streamlit/config.toml`
**Depends on**: T3
**Reuses**: N/A
**Requirement**: PLAT-02 (loopback UI)

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] Config sets `server.address = "127.0.0.1"` and `server.headless = true`
- [x] Config sets `browser.gatherUsageStats = false`
- [x] Build gate passes: `python -m compileall -q src tests && mypy src tests && pytest --collect-only -q`

**Tests**: none
**Gate**: build

---

### T5: Implement the CLI orchestrator `main()`

**What**: The launch entrypoint: start API, poll health, start UI, open browser, block until signal, shutdown.
**Where**: `src/cli.py`
**Depends on**: T1
**Reuses**: `src/core/secrets` (deferred; only `set-secrets` needs it)
**Requirement**: PLAT-01, PLAT-02, PLAT-03, PLAT-04

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `main()` starts the FastAPI server on `127.0.0.1:8000` via `uvicorn` subprocess and polls `GET /api/v1/health` until HTTP 200
- [x] After healthy, `main()` starts Streamlit on `127.0.0.1:8501` and opens `http://127.0.0.1:8501` via `webbrowser`
- [x] On SIGINT/SIGTERM, `main()` terminates both child processes and exits cleanly
- [x] Unit tests written covering each Done-when criterion plus edge cases (health timeout, browser failure, UI port already in use) - compile, not executed
- [x] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [x] Test count: 7 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

---

### T6: Add `api-only` and `set-secrets` subcommands

**What**: The two standalone subcommands exposed by the same entrypoint.
**Where**: `src/cli.py`
**Depends on**: T5
**Reuses**: `src/core/secrets` (for `set-secrets`)
**Requirement**: PLAT-05, PLAT-06

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `api-only` starts only the FastAPI server on `127.0.0.1:8000` and does not launch Streamlit
- [x] `set-secrets` invokes the interactive secrets manager and never prints credential values
- [x] Unit tests written covering each Done-when criterion - compile, not executed
- [x] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [x] Test count: 4 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

---

### T7: Harden cross-platform lifecycle

**What**: Windows-safe child termination and the `atexit` backstop.
**Where**: `src/cli.py`
**Depends on**: T6
**Reuses**: T5/T6 subprocess patterns
**Requirement**: PLAT-04

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] Child processes on Windows are spawned with `CREATE_NEW_PROCESS_GROUP` and terminated via `terminate()`/`kill()`
- [x] An `atexit` handler terminates children as a backstop on abnormal exit
- [x] Unit tests written covering the lifecycle criteria - compile, not executed
- [x] Build gate passes: `python -m compileall -q src tests && mypy src tests && pytest --collect-only -q`
- [x] Test count: 4 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: build

---

### T8: Run unit tests and fix failures

**What**: Execute the unit suite; triage and fix every failure.
**Where**: project test suite (fixes touch only files implicated by a failure)
**Depends on**: T7
**Reuses**: Gate Check Commands (`test-unit`)

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `pytest -q -m "not integration"` exits 0
- [x] Executed count matches the sum of unit tests authored in dev phases (15 declared, no deletions or skips)
- [x] Each fix is its own atomic commit; no test weakened, skipped, or deleted

**Tests**: run-only
**Gate**: test-unit

---

### T9: Full-suite run and count reconciliation

**What**: Run the full suite plus lint once; reconcile executed vs authored counts.
**Where**: project test suite
**Depends on**: T8
**Reuses**: Gate Check Commands (`test-all`)

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `pytest -q && ruff check . && ruff format --check .` exits 0
- [x] Executed count = 15 (total authored across dev tasks); every skip justified

**Tests**: run-only
**Gate**: test-all

---

## Phase Execution Map

```
Phase 1 → Phase 2 → Phase 3 (Test Execution)

Phase 1:  T1 -> T2 -> T3 -> T4
Phase 2:  T5 -> T6 -> T7
Phase 3:  T8 -> T9
```

Execution is strictly sequential - there is no intra-phase parallelism.

---

## Diagram-Definition Cross-Check

| Task | Depends On (task body) | Diagram Shows | Status |
| --- | --- | --- | --- |
| T1 | None | (start) | ✅ Match |
| T2 | T1 | T1 → T2 | ✅ Match |
| T3 | T2 | T2 → T3 | ✅ Match |
| T4 | T3 | T3 → T4 | ✅ Match |
| T5 | T1 | (cross-phase, not drawn) | ✅ Match |
| T6 | T5 | T5 → T6 | ✅ Match |
| T7 | T6 | T6 → T7 | ✅ Match |
| T8 | T7 | (cross-phase) | ✅ Match |
| T9 | T8 | T8 → T9 | ✅ Match |

---

## Test Co-location Validation

| Task | Code Layer Created/Modified | Matrix Requires | Task Says | Status |
| --- | --- | --- | --- | --- |
| T1 | config | none | none | ✅ OK |
| T2 | config | none | none | ✅ OK |
| T3 | config | none | none | ✅ OK |
| T4 | config | none | none | ✅ OK |
| T5 | domain (CLI) | unit | unit | ✅ OK |
| T6 | domain (CLI) | unit | unit | ✅ OK |
| T7 | domain (CLI) | unit | unit | ✅ OK |
| T8 | (no code layer) | run-only | run-only | ✅ OK |
| T9 | (no code layer) | run-only | run-only | ✅ OK |
