# Configuration & Secrets Manager Tasks

## Execution Protocol (MANDATORY -- do not skip)

Implement these tasks with the `tlc-spec-driven` skill: **activate it by name and follow its Execute flow and Critical Rules.** Do not search for skill files by filesystem path. The skill is the source of truth for the full flow (per-task cycle, sub-agent delegation, adequacy review, Verifier, discrimination sensor).

**If the skill cannot be activated, STOP and tell the user - do not proceed without it.**

---

**Design**: none — 02-core is a Medium feature; no separate `design.md` is warranted. Design decisions are recorded inline below and in each task.

**Status**: Draft

---

## Inline design decisions

- **Settings model** (`src/core/config.py`): `Settings(BaseSettings)` with `model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")`. All fields default to empty strings (config-driven, never hardcoded), including `ocr_model_fallbacks` (comma-separated fallback chain, empty by default, overridable via env/`.env`).
- **Secrets mapping** (`src/core/secrets.py`): the secret name is the Settings field name (MVP resolves `gateway_api_key` only). `CF_ACCOUNT_ID` / `CF_GATEWAY_ID` are identifiers, not credentials, so they remain `.env`-only config (still gitignored, still never committed) and are not keyring-resolved.
- **Keyring contract**: service name `"unesp-grader"`, username = secret field name. `resolve_secret` catches only `keyring.errors.NoKeyringError` (per CORE-04); an empty/`None` keyring entry is treated as "missing" and falls back to `.env` (per the spec edge case). `keyring_backend_status()` (consumed by `09-api` health) catches `keyring.errors.KeyringError` so a health probe never crashes.
- **Permission guard** (`src/core/config.py`): emits a **warning** (never hard-fails) via the `logging` module when the `.env` file's group/other bits are set on POSIX. Wired into `get_settings()` so the warning fires on config load.
- **Language**: docstrings/comments/log statements in English; the `SecretNotFoundError` message and the permission warning are user-facing, so their text is pt-BR.

---

## Test Coverage Matrix

> Generated from `AGENTS.md` (project guidelines) and the spec. Stack: pytest + mypy + ruff. Config and secrets are pure logic; `keyring` is mocked in tests.

| Code Layer | Required Test Type | Coverage Expectation | Location Pattern | Run Command (used only in the Test Execution phase) |
| --- | --- | --- | --- | --- |
| Config (pydantic-settings `Settings`) | unit | CORE-01: eight fields exposed; defaults populate; no secret seeded; `.env` loads | `tests/test_config.py` | `pytest -q -m "not integration"` |
| Secrets manager (`resolve_secret`) | unit | CORE-03, CORE-04 + both listed edge cases (missing everywhere → named error; keyring lacks entry → `.env`) | `tests/test_secrets.py` | `pytest -q -m "not integration"` |
| POSIX `.env` permission guard | unit | CORE-05 + loose / ok / missing-file / non-POSIX branches | `tests/test_config.py` | `pytest -q -m "not integration"` |

> **CORE-02 note**: shipping `.env.example` is already satisfied by `01-platform` (T2). 02-core does **not** re-create that file; T1 below only aligns the `Settings` field names/defaults with the placeholders 01-platform wrote.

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

### Phase 1: Core config & secrets

**Worker profile**: judgement

Create the `src/core` package, the pydantic-settings `Settings` model, the cascading secrets resolver, and the POSIX permission guard. All three are new pure-logic behaviour.

```
T1 -> T2
T1 -> T3
```

### Phase 2: Test Execution

**Worker profile**: test-execution

Reserved final phase. The only place tests are executed.

```
T4 -> T5
```

---

## Task Breakdown

### T1: Create `src/core/config.py` (`Settings` + `get_settings`)

**What**: Create the `src/core` package (`__init__.py`) and the pydantic-settings `Settings` model exposing the eight config fields, plus a cached `get_settings()` factory.
**Where**: `src/core/config.py`
**Depends on**: None
**Reuses**: 01-platform scaffolding (`pyproject.toml` with `pydantic-settings` dependency, `src/__init__.py`)

> **CORE-02 note**: `.env.example` (preset non-secret defaults + empty secrets for the same eight fields) is already shipped by `01-platform` T2. Do **not** re-create that file here; this task only keeps the `Settings` field names/defaults aligned with it.

**Requirement**: CORE-01, CORE-02

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `src/core/__init__.py` package marker exists
- [x] `Settings(BaseSettings)` declares the eight CORE-01 fields: `gateway_provider`, `gateway_base_url`, `gateway_api_key`, `cf_account_id`, `cf_gateway_id`, `ocr_model`, `essay_grader_model`, `stem_grader_model`
- [x] `Settings` also declares the config-driven `ocr_model_fallbacks: str` field, defaulting to `""` (empty — comma-separated; overridable via env/`.env`)
- [x] Every CORE-01 field defaults to `""` (config-driven, never hardcoded); no non-empty default is seeded in code
- [x] `ocr_model_fallback_list` (property/helper) parses `ocr_model_fallbacks` into a `list[str]`, trimming whitespace and dropping empty entries
- [x] `model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")`
- [x] `get_settings()` returns a cached singleton (module-level `_settings`)
- [x] Unit tests written (in `tests/test_config.py`): 6 test cases — fields exposed; defaults populate when only `GATEWAY_PROVIDER` is set; `gateway_api_key` defaults empty (no secret seeded); loads from a temp `.env`; `get_settings()` returns a cached instance; `ocr_model_fallbacks` parses into a list — compile, not executed
- [x] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [x] Test count: 6 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

---

### T2: Create `src/core/secrets.py` (`resolve_secret` + `SecretNotFoundError` + `keyring_backend_status`)

**What**: The cascading secrets resolver: OS keyring first, `.env`/Settings fallback, a clear named error when a secret is absent from both, and a `keyring_backend_status()` helper for the health endpoint.

> **Cross-feature**: `keyring_backend_status()` is consumed by `09-api` (`GET /api/v1/health`, API-03) to report the active secret backend — it returns `"keyring"` or `"env"` and never exposes a secret value.
**Where**: `src/core/secrets.py`
**Depends on**: T1
**Reuses**: `src/core/config.py` (`get_settings`)

**Requirement**: CORE-03, CORE-04

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `SECRET_SERVICE = "unesp-grader"` and `resolve_secret(name: str) -> str` implemented
- [x] Resolution order: `keyring.get_password(SECRET_SERVICE, name)` first; on `keyring.errors.NoKeyringError` or an empty/missing entry, fall back to `getattr(get_settings(), name)`
- [x] `SecretNotFoundError` raised (pt-BR message naming the missing variable) when both keyring and `.env` are empty
- [x] The secret value is never logged; it is returned only to the caller
- [x] `keyring_backend_status() -> str` implemented: returns `"keyring"` when an OS keyring backend is available (`keyring.get_keyring()` succeeds) and `"env"` otherwise (on `keyring.errors.KeyringError`); never reads or returns a secret value
- [x] Unit tests written (in `tests/test_secrets.py`, mocking `keyring.get_password`/`keyring.get_keyring` via `monkeypatch`): 7 test cases — keyring wins over `.env`; `NoKeyringError` → `.env`; keyring entry missing → `.env`; empty everywhere → named error; empty keyring value treated as missing; `keyring_backend_status()` returns `"keyring"`/`"env"`; an unrelated `KeyringError` propagates (not caught) — compile, not executed
- [x] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [x] Test count: 7 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

---

### T3: Add `check_env_permissions()` to `config.py` (POSIX permission guard)

**What**: The POSIX `.env` permission guard: inspect via `os.stat` and warn (never hard-fail) when permissions are looser than `0600`, wired into config load.
**Where**: `src/core/config.py` (modify)
**Depends on**: T1
**Reuses**: `src/core/config.py` (`get_settings`)

**Requirement**: CORE-05

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `check_env_permissions(env_path: Path = Path(".env")) -> None` implemented: returns immediately on non-POSIX; otherwise `os.stat` inspects the file and emits a pt-BR warning via `logging` when `stat.S_IMODE(...) & 0o077` is non-zero — never hard-fails
- [x] `get_settings()` calls `check_env_permissions()` after loading
- [x] Unit tests written (in `tests/test_config.py`): 6 test cases — looser-than-0600 warns; 0600 does not warn; missing file does not warn; non-POSIX is a no-op; group-only (`0o640`) and other-only (`0o604`) each warn — compile, not executed
- [x] Build gate passes: `python -m compileall -q src tests && mypy src tests && pytest --collect-only -q`
- [x] Test count: 6 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: build

---

### T4: Run unit tests and fix failures

**What**: Execute the unit suite; triage and fix every failure.
**Where**: project test suite (fixes touch only files implicated by a failure)
**Depends on**: T3
**Reuses**: Gate Check Commands (`test-unit`)

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `pytest -q -m "not integration"` exits 0
- [x] Executed count matches the 19 unit tests authored (6 + 7 + 6), no deletions or skips
- [x] Each fix is its own atomic commit; no test weakened, skipped, or deleted

**Tests**: run-only
**Gate**: test-unit

---

### T5: Full-suite run and count reconciliation

**What**: Run the full suite plus lint once; reconcile executed vs authored counts.
**Where**: project test suite
**Depends on**: T4
**Reuses**: Gate Check Commands (`test-all`)

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `pytest -q && ruff check . && ruff format --check .` exits 0
- [x] Executed count = 19 (total authored across dev tasks); every skip justified

**Tests**: run-only
**Gate**: test-all

---

## Phase Execution Map

Visual representation of task ordering. Phases run in sequence, and tasks within a phase run in order:

```
Phase 1 → Phase 2 (Test Execution)

Phase 1:  T1 -> T2
          T1 -> T3
Phase 2:  T4 -> T5
```

Execution is strictly sequential - there is no intra-phase parallelism. A single agent works one task at a time, in order.

---

## Diagram-Definition Cross-Check

| Task | Depends On (task body) | Diagram Shows | Status |
| --- | --- | --- | --- |
| T1 | None | (start) | ✅ Match |
| T2 | T1 | T1 → T2 | ✅ Match |
| T3 | T1 | T1 → T3 | ✅ Match |
| T4 | T3 | (cross-phase, not drawn) | ✅ Match |
| T5 | T4 | T4 → T5 | ✅ Match |

---

## Test Co-location Validation

| Task | Code Layer Created/Modified | Matrix Requires | Task Says | Status |
| --- | --- | --- | --- | --- |
| T1: `Settings` | config (pydantic-settings) | unit | unit | ✅ OK |
| T2: `resolve_secret` | secrets manager | unit | unit | ✅ OK |
| T3: `check_env_permissions` | config (permission guard) | unit | unit | ✅ OK |
| T4 | (no code layer) | run-only | run-only | ✅ OK |
| T5 | (no code layer) | run-only | run-only | ✅ OK |
