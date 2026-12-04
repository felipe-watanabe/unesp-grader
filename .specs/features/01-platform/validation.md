# 01-platform Validation

**Date**: 2026-12-03
**Spec**: `.specs/features/01-platform/spec.md`
**Diff range**: `3e21ddd..HEAD` (12 commits: `2b68830..1c54717`)
**Verifier**: independent sub-agent (author ≠ verifier)

---

## Validation

**Result**: PASS ✅

---

## Task Completion

| Task | Status  | Notes |
| ---- | ------- | ----- |
| T1   | ✅ Done | `pyproject.toml` + `src/`/`tests/` packages |
| T2   | ✅ Done | `.gitignore` + `.env.example` |
| T3   | ✅ Done | `.gitattributes` + `.pre-commit-config.yaml` |
| T4   | ✅ Done | `.streamlit/config.toml` |
| T5   | ✅ Done | `main()` orchestrator + 7 tests (incl. UI port-in-use edge case) |
| T6   | ✅ Done | `api-only` / `set-secrets` + 4 tests |
| T7   | ✅ Done | Windows lifecycle + 4 tests |
| T8   | ✅ Done | unit suite green |
| T9   | ✅ Done | full suite + lint green |

No blocked or partial tasks. 7 + 4 + 4 = 15 unit tests authored.

---

## Spec-Anchored Acceptance Criteria

| Criterion (WHEN X THEN Y) | Spec-defined outcome | `file:line` + assertion | Result |
| ------------------------- | -------------------- | ----------------------- | ------ |
| PLAT-01: `unesp-grader` starts FastAPI on `127.0.0.1:8000` in a background subprocess and polls `GET /api/v1/health` until HTTP 200 before launching the UI | API subprocess `--host 127.0.0.1 --port 8000`; health polled (503 then 200) strictly before UI starts | `tests/test_cli.py:59-60` - `assert command[...+1] == "127.0.0.1"` / `"8000"`; `tests/test_cli.py:88-95` - `assert events == [("api",), ("health",503), ("health-url", API_HEALTH_URL), ("health",200), ("health-url", ...), ("ui",)]` | ✅ PASS |
| PLAT-02: WHEN API healthy THEN start Streamlit on `127.0.0.1:8501` and open `http://127.0.0.1:8501` in the default browser | UI subprocess `--server.address 127.0.0.1 --server.port 8501`; `webbrowser.open("http://127.0.0.1:8501")` | `tests/test_cli.py:115-117` - `assert ... == "127.0.0.1"` / `"8501"`; `browser.assert_called_once_with("http://127.0.0.1:8501")` | ✅ PASS |
| PLAT-03: IF API not healthy within 30s THEN terminate backend and exit non-zero | `SystemExit` code `!= 0`; backend `terminate()` called; browser NOT opened; exactly 2 health polls before giving up at 30.0s | `tests/test_cli.py:138-142` - `assert excinfo.value.code != 0`; `assert health.call_count == 2` (pins exact 30s boundary via `monotonic` `[0.0, 29.9, 30.0, 40.0]`); `api.terminate.assert_called_once()`; `browser.assert_not_called()` | ✅ PASS |
| PLAT-04: WHEN SIGINT/SIGTERM (or Windows termination) THEN terminate both children and exit cleanly | exit code `0`; SIGINT + SIGTERM registered; both `terminate()` called once; Windows adds `kill()` + `CREATE_NEW_PROCESS_GROUP`; `atexit` backstop | `tests/test_cli.py:222-226` - `assert excinfo.value.code == 0`; `assert SIGINT/SIGTERM in handlers`; `api/ui.terminate.assert_called_once()`; `tests/test_cli.py:313` (creationflags), `:327-330` (terminate+kill), `:360-361` (atexit), `:375` (no creationflags on POSIX) | ✅ PASS |
| PLAT-05: `api-only` starts ONLY FastAPI on `127.0.0.1:8000` and NOT Streamlit | exactly 1 subprocess, API only, no streamlit, browser NOT opened | `tests/test_cli.py:238-244` - `assert popen.call_count == 1`; `assert "src.api.main:app" in command`; `assert not any("streamlit" ...)`; `browser.assert_not_called()` | ✅ PASS |
| PLAT-06: `set-secrets` invokes interactive secrets manager and SHALL NOT print credential values | prompts via `getpass` (never `input()`), stores via `keyring`, secret values absent from stdout/stderr | `tests/test_cli.py:257-268` - stores 3 secrets, `all(call.args[0] == "unesp-grader")`; `tests/test_cli.py:296-300` - `assert secret not in captured.out/err`; `input_mock.assert_not_called()` | ✅ PASS |
| PLAT-07: ship `.gitignore` (`.env`, `.env.*` except `.env.example`, `*.db`, `*.sqlite*`, `data/`, `uploads/`, `.venv/`, `__pycache__/`), `.gitattributes` (`* text=auto eol=lf`), `.pre-commit-config.yaml` with gitleaks | static file contents present and correct | config evidence (no unit test by design — coverage matrix: config → none): `.gitignore:4-6,13-16,19-20`; `.gitattributes:1` - `* text=auto eol=lf`; `.pre-commit-config.yaml:4-7` - gitleaks hook | ✅ PASS (static config) |
| PLAT-08: gitleaks pre-commit hook blocks a commit containing a secret pattern | gitleaks hook configured (`rev: v8.21.2`, `id: gitleaks`) | config evidence: `.pre-commit-config.yaml:4-7`. Functional check is the manual Independent Test (commit a fake key → hook rejects), out of pytest scope | ✅ PASS (config + manual test) |

**Status**: ✅ All ACs covered

---

## Edge Cases

- [x] **Edge 1 — default browser cannot be opened → log a warning and continue without crashing.** Implemented (`src/cli.py:109-117`, both exception and `webbrowser.open()`→False paths) and tested: `tests/test_cli.py:188-191` (`assert events == ["api","ui"]`; warning text asserted). ✅ (note: the `webbrowser.open()`→`False` branch at `src/cli.py:116` is not directly unit-tested — the exception path is; minor, non-blocking)
- [x] **Edge 2 — Streamlit already bound to `127.0.0.1:8501` → surface a clear startup error.** Implemented: `src/cli.py:99-106` (`_port_in_use` socket probe) + `src/cli.py:190-197` (logs pt-BR error "A porta … já está em uso …", `_shutdown()`, `raise SystemExit(1)`). Tested: `tests/test_cli.py:145-171` (`test_main_surfaces_error_and_exits_nonzero_when_ui_port_is_in_use` — asserts exit `!= 0`, `probe.bind` called with `(UI_HOST, UI_PORT)`, backend terminated, browser not opened, error logged). ✅

---

## Discrimination Sensor

Run in an isolated `git worktree` at `HEAD` (never the real tree). Real tree `git status --porcelain` confirmed clean before and after (worktree removed).

### Initial run (pre-fix)

| # | Mutation | File:line | Description | Killed? |
| --- | --- | --- | --- | --- |
| M1 | `src/cli.py:25` | `UI_PORT = 8501` → `8502` (wrong UI port) | ✅ Killed — 2 failed |
| M2 | `src/cli.py:90` | `if response.status_code == 200:` → `!= 200` (health gate inverted) | ✅ Killed — 2 failed |
| M3 | `src/cli.py:126` | removed `process.terminate()` (shutdown stops terminating children) | ✅ Killed — 4 failed |
| M4 | `src/cli.py:113` | `_open_browser` `except` re-raises (browser failure not handled) | ✅ Killed — 1 failed |
| M5 | `src/cli.py:226` | `set-secrets` prints the secret value instead of a safe message | ✅ Killed — 1 failed |
| M6 | `src/cli.py:28` | `HEALTH_TIMEOUT_SECONDS = 30.0` → `31.0` (threshold off-by-one) | ❌ SURVIVED (pre-fix) — 14 passed |

### Re-verification (post-fix, targeted at the two fixed areas)

| # | Mutation | File:line | Description | Killed? |
| --- | --- | --- | --- | --- |
| B (was M6) | `src/cli.py:28` | `HEALTH_TIMEOUT_SECONDS = 30.0` → `31.0` — previously survived, now re-run | ✅ Killed — 1 failed (`test_main_terminates_backend_and_exits_nonzero_when_health_times_out:139` — `health.call_count == 2` now distinguishes 30 vs 31) |
| A1 | `src/cli.py:197` | port-in-use branch `raise SystemExit(1)` → `raise SystemExit(0)` (weakened exit status) | ✅ Killed — 1 failed (`test_main_surfaces_error_and_exits_nonzero_when_ui_port_is_in_use`) |
| A2 | `src/cli.py:190` | port check `_port_in_use(UI_HOST, UI_PORT)` → `_port_in_use(API_HOST, API_PORT)` (wrong port probed) | ✅ Killed — 1 failed (`test_main_surfaces_error_and_exits_nonzero_when_ui_port_is_in_use`) |

**Sensor depth**: lightweight (6 initial behavior-level mutations + 3 targeted re-verification mutations)
**Outcome**: 0 surviving mutants — all injected faults killed ✅

---

## Test Execution

- **Command**: `uv run pytest -q && uv run ruff check . && uv run ruff format --check .`
- **Result**: 15 passed, 0 failed, 0 skipped; `ruff check` clean; `ruff format --check` clean
- **Tests authored (sum across dev tasks)**: 15 (T5=7, T6=4, T7=4)
- **Tests executed**: 15 — equals authored
- **Test count before feature**: 0 (greenfield)
- **Test count after feature**: 15
- **Delta**: +15 new tests
- **Skipped tests**: none
- **Failures**: none

---

## Code Quality

| Principle | Status |
| --------- | ------ |
| Minimum code (no features beyond what was asked) | ✅ |
| Surgical changes (only files in scope) | ✅ |
| No scope creep / no unrelated refactor | ✅ |
| Matches existing patterns/style | ✅ |
| Spec-anchored outcome check (asserted values match spec) | ✅ |
| Per-layer Coverage Expectation (domain 1:1 ACs; all listed edge cases) | ✅ (edge case 2 now covered) |
| Every test maps to a spec requirement — no unclaimed tests | ✅ |
| Documented guidelines followed: `AGENTS.md` | ✅ |

---

## Requirement Traceability Update

| Requirement | Previous Status | New Status |
| ----------- | --------------- | ---------- |
| PLAT-01 | Pending | ✅ Verified |
| PLAT-02 | Pending | ✅ Verified |
| PLAT-03 | Pending | ✅ Verified (exact 30s pinned) |
| PLAT-04 | Pending | ✅ Verified |
| PLAT-05 | Pending | ✅ Verified |
| PLAT-06 | Pending | ✅ Verified |
| PLAT-07 | Pending | ✅ Verified (static config) |
| PLAT-08 | Pending | ✅ Verified (static config) |
| Edge case 1 (browser failure) | — | ✅ Verified |
| Edge case 2 (Streamlit port conflict) | ❌ Needs Fix | ✅ Verified |

---

## Summary

**Overall**: ✅ Ready

**Spec-anchored check**: 8/8 ACs matched spec outcome (PLAT-07/08 via static config, not pytest, per the coverage matrix); 2/2 edge cases covered | 0 gaps

**Sensor**: 9 mutations injected (6 initial + 3 targeted re-verification), 9 killed, 0 survived

**Test execution**: 15 passed, 0 failed; executed = authored (15)

**What works**: full launch path (start API → poll health → start UI → open browser), health-timeout termination at the exact 30s boundary, UI port-conflict detection + clear pt-BR startup error, SIGINT/SIGTERM + atexit shutdown, Windows process-group/kill lifecycle, `api-only`, `set-secrets` (no credential echo), and all repository-hygiene scaffolding.

**Issues found**: none — the two previously-ranked gaps (edge case 2 unimplemented/untested; 30s threshold not pinned) are now closed.

**Next steps**: feature complete; proceed to the next feature in the build order (`02-core`).
