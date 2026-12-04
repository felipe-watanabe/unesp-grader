# 11-logging Validation

**Date**: 2026-12-04
**Spec**: `.specs/features/11-logging/spec.md`
**Diff range**: `149f24b..f45cd1e` (16 commits: `6200b8c` → `f45cd1e`)
**Verifier**: independent sub-agent (author ≠ verifier)

---

## Validation: PASS ✅

Re-verified after the fix for the single sensor survivor. Commit `f45cd1e`
strengthened `test_filter_masks_authorization_header` to use a non-Bearer value
(`"Authorization: secret-abc"`), so the `authorization` branch of `_CREDENTIAL_RE` is
now independently asserted. The previously-surviving mutant is killed; no regression in
the other mutants.

---

## Task Completion

| Task | Status  | Notes |
| ---- | ------- | ----- |
| T1   | ✅ Done | `log_level` field + `.env.example` entry |
| T2   | ✅ Done | path helpers + level resolution |
| T3   | ✅ Done | redaction filter (test strengthened in `f45cd1e`) |
| T4   | ✅ Done | rotating handler + fallback |
| T5   | ✅ Done | subprocess capture |
| T6   | ✅ Done | startup notification |
| T7   | ✅ Done | UI path + generic message |
| T8   | ✅ Done | app error handler (declarative) |
| T9   | ✅ Done | unit suite green |
| T10  | ✅ Done | full suite + lint green |

---

## Spec-Anchored Acceptance Criteria

| Criterion (WHEN X THEN Y) | Spec-defined outcome | `file:line` + assertion | Result |
| ------------------------- | -------------------- | ----------------------- | ------ |
| LOG-01: write records to rotating file at `<user_data_dir>/logs/unesp-grader.log`, 5 MB / 5 backups | exact path + rotation constants | `tests/test_logging.py:38-40` `get_log_dir() == user_data_dir/"logs"`; `:45` `get_log_path() == dir/"unesp-grader.log"`; `:50-51` `MAX_LOG_BYTES == 5*1024*1024`, `BACKUP_COUNT == 5` | ✅ PASS |
| LOG-02: CLI + FastAPI + Streamlit output captured into one file | all three processes' lines land via one handler | `tests/test_cli.py:62-64` each line forwarded at INFO; `:75-78` daemon reader; `:92-98` API `stdout=PIPE/stderr=STDOUT/text/encoding/errors`; `:112-116` UI same | ✅ PASS |
| LOG-03: never write raw credential (API key / CF token) | secret + headers replaced with `<redacted>` | `tests/test_logging.py:73` configured secret→`<redacted>`; `:82-83` non-Bearer `authorization`; `:92-93` `x-api-key`/`cf-aig-authorization`; `:102` Bearer; `:179-180` file content has `<redacted>`, not secret | ✅ PASS |
| LOG-04: UI unexpected error → pt-BR message + path, no traceback | pt-BR message naming path, traceback only to log | `tests/test_ui_api_client.py:769` UI==backend path; `:784` path in message; `:797-799` pt-BR phrasing; static `src/ui/app.py:102-103,136-137` `logger.exception` + `st.error(generic_error_message(get_log_path()))` | ✅ PASS |
| LOG-05: backend unhealthy / port in use → pt-BR message + path + non-zero exit | pt-BR message with path, `SystemExit(1)` | `tests/test_cli.py:199` timeout msg has path; `:223` port msg has path; `:339` and `:366` exit code != 0 | ✅ PASS |
| LOG-06: unwritable dir → console fallback, no crash | `configure_logging` returns `None` | `tests/test_logging.py:189` `assert result is None` | ✅ PASS |
| LOG-07: missing log file → created on first write | file exists + records written | `tests/test_logging.py:118-119` path exists after configure; `:128-129` `"hello-log" in content` | ✅ PASS |
| LOG-08: exceed 5 MB with 5 backups → delete oldest | `.log.5` exists, `.log.6` absent | `tests/test_logging.py:168-169` | ✅ PASS |
| LOG-09: `LOG_LEVEL` → level; default INFO; invalid→INFO | `DEBUG`→DEBUG, unset→INFO, garbage→INFO | `tests/test_config.py:112` default `"INFO"`; `:121` env override; `tests/test_logging.py:56-59` valid names; `:64-65` invalid→INFO; `:137-143` level honored in file | ✅ PASS |

**Status**: ✅ All ACs covered — 9/9 matched spec outcome, 0 gaps.

---

## Edge Cases

- [x] LOG-06 — unwritable dir falls back to `None`, no crash (`tests/test_logging.py:183-189`).
- [x] LOG-07 — file created on first write (`tests/test_logging.py:114-119`).
- [x] LOG-08 — oldest backup pruned beyond 5 (`tests/test_logging.py:157-169`).

---

## Discrimination Sensor

Sensor run in an isolated scratch copy of `src/` + `tests/` + `pyproject.toml`
(`/tmp/opencode/`), tests executed against the mutated scratch via cwd isolation so
`import src` resolved to the scratch tree. Real worktree never mutated;
`git status --porcelain` confirmed clean before and after (only `validation.md` +
lessons artifacts differ).

| # | Mutation | File:line | First pass | After `f45cd1e` |
| --- | -------- | --------- | ---------- | --------------- |
| 1 | `get_log_dir()` returns wrong dir | `src/core/logging.py:25` | ✅ Killed | ✅ Killed (no change) |
| 2 | `resolve_log_level` invalid→`DEBUG` | `src/core/logging.py:40` | ✅ Killed | ✅ Killed |
| 3 | drop Bearer redaction (`_BEARER_RE.sub`) | `src/core/logging.py:55` | ✅ Killed | ✅ Killed (no change) |
| 4 | `configure_logging` never installs file handler | `src/core/logging.py:130` | ✅ Killed | ✅ Killed (no change) |
| 5 | `backupCount` off-by-one (+1) never prunes | `src/core/logging.py:113` | ✅ Killed | ✅ Killed |
| 6 | `configure_logging` returns path instead of `None` on unwritable dir | `src/core/logging.py:122` | ✅ Killed | ✅ Killed (no change) |
| 7 | `_forward_output` drops lines | `src/cli.py:72` | ✅ Killed | ✅ Killed (no change) |
| 8 | `_configure_logging` hardcodes `INFO`, ignores `LOG_LEVEL` | `src/cli.py:52` | ✅ Killed | ✅ Killed (no change) |
| 9 | `generic_error_message` omits the path | `src/ui/api_client.py:48` | ✅ Killed | ✅ Killed (no change) |
| 10 | drop `authorization\|` branch from `_CREDENTIAL_RE` | `src/core/logging.py:44` | ❌ Survived | ✅ Killed |

**Sensor depth**: default + (10 mutations).
**Result**: 10/10 killed on re-verification.

**Resolution of the survivor (M10)**: `test_filter_masks_authorization_header` previously
used `"Authorization: Bearer token-xyz"`, whose token is masked by `_BEARER_RE`
(`src/core/logging.py:46`) rather than the `authorization` branch of `_CREDENTIAL_RE`.
After `f45cd1e` the test uses `"Authorization: secret-abc"` and asserts `secret-abc` is
absent — removing the `authorization|` branch now fails the test (mutant killed). The
lesson `L-010` remains recorded in `.specs/lessons.json` (it was a real finding).

---

## Test Execution

- **Command**: `uv run pytest -q && uv run ruff check . && uv run ruff format --check .`
- **Result**: 444 passed, 0 failed, 0 skipped (371 unit + 73 integration).
  - `uv run pytest -q -m "not integration"` → 371 passed, 73 deselected.
  - `uv run pytest -q -m integration` → 73 passed, 371 deselected.
  - `uv run pytest -q tests/test_logging.py::test_filter_masks_authorization_header` → 1 passed.
  - `uv run ruff check .` → All checks passed.
  - `uv run ruff format --check .` → 60 files already formatted.
- **Tests authored (sum across dev tasks)**: 38 (T1:3 + T2:5 + T3:5 + T4:8 + T5:5 + T6:7 + T7:5).
- **Tests executed**: 444 total; the 38 authored are all present and green.
- **Test count before feature**: 406 (444 − 38).
- **Skipped**: none.
- **Failures**: none.

---

## Code Quality

| Principle | Status |
| --------- | ------ |
| Minimum code | ✅ |
| Surgical changes | ✅ |
| No scope creep | ✅ |
| Matches patterns | ✅ |
| Spec-anchored outcome check (asserted values match spec) | ✅ |
| Per-layer Coverage Expectation met | ✅ (domain 1:1 ACs; UI declarative layer verified by static read) |
| Every test maps to a spec requirement | ✅ |
| Documented guidelines followed | `AGENTS.md` (pt-BR user-facing, English code; loopback; no secrets logged) | ✅ |

---

## Resolution of Prior Gap

- **Prior gap**: `test_filter_masks_authorization_header` did not independently exercise
  the `authorization` branch of `_CREDENTIAL_RE`.
- **Fix**: `f45cd1e` — test now uses `"Authorization: secret-abc"` (non-Bearer) and
  asserts `secret-abc` is absent.
- **Verification**: mutant M10 (drop `authorization|`) now fails the test; full suite and
  lint stay green.

---

## Requirement Traceability Update

| Requirement | Previous Status | New Status  |
| ----------- | --------------- | ----------- |
| LOG-01      | In Tasks        | ✅ Verified |
| LOG-02      | In Tasks        | ✅ Verified |
| LOG-03      | In Tasks        | ✅ Verified |
| LOG-04      | In Tasks        | ✅ Verified |
| LOG-05      | In Tasks        | ✅ Verified |
| LOG-06      | In Tasks        | ✅ Verified |
| LOG-07      | In Tasks        | ✅ Verified |
| LOG-08      | In Tasks        | ✅ Verified |
| LOG-09      | In Tasks        | ✅ Verified |

---

## Summary

**Overall**: ✅ Ready

**Spec-anchored check**: 9/9 ACs matched spec outcome + 3/3 edge cases, 0 gaps.
**Sensor**: 10/10 mutations killed (1 fixed in `f45cd1e`).
**Test execution**: 444 passed, 0 failed, 0 skipped; 38 authored present.

**What works**: rotating file at the correct path with 5 MB / 5-backup rotation; single-writer
capture of CLI + uvicorn + streamlit; secret/header redaction (configured secrets,
`authorization` incl. non-Bearer, `x-api-key`, `cf-aig-authorization`, Bearer); pt-BR
path-bearing error messages in UI and CLI with non-zero exit; `None` fallback on unwritable
dir; `LOG_LEVEL` resolution with INFO default.

**Issues found**: none outstanding.
