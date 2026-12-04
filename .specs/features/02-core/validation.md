# 02-core Validation

**Date**: 2026-12-03
**Spec**: `.specs/features/02-core/spec.md`
**Diff range**: `f7237b1..HEAD` (commits `8022773`, `a81550e`, `cdc2428`, `75ff01f`, `a09d7e7`, `5aa09cd`, `39baa46`)
**Verifier**: independent sub-agent (author ≠ verifier)

---

## Task Completion

| Task | Status  | Notes |
| ---- | ------- | ----- |
| T1   | ✅ Done | `src/core/config.py` + `src/core/__init__.py`; 8 fields + `ocr_model_fallbacks` |
| T2   | ✅ Done | `src/core/secrets.py`; `resolve_secret` + `SecretNotFoundError` + `keyring_backend_status` |
| T3   | ✅ Done | `check_env_permissions()` wired into `get_settings()` |
| T4   | ✅ Done | unit suite green |
| T5   | ✅ Done | full suite + lint green |
| Fix  | ✅ Done | `5aa09cd` strengthened the two weak tests (no code changes); `39baa46` formatting |

---

## Spec-Anchored Acceptance Criteria

| Criterion (WHEN X THEN Y) | Spec-defined outcome | `file:line` + assertion | Result |
| ------------------------- | -------------------- | ----------------------- | ------ |
| CORE-01 — settings load via pydantic-settings from env + `.env`, exposing 8 fields | 8 fields (`gateway_provider`, `gateway_base_url`, `gateway_api_key`, `cf_account_id`, `cf_gateway_id`, `ocr_model`, `essay_grader_model`, `stem_grader_model`) all `str`, defaults `""` | `tests/test_config.py:52` - `assert expected_fields <= set(Settings.model_fields)`; `src/core/config.py:28-35` declares the 8 fields; `src/core/config.py:22-26` `env_file=".env"` | ✅ PASS |
| CORE-01 — defaults populate when only `GATEWAY_PROVIDER` set | provider = set value; the other fields stay `""` | `tests/test_config.py:65` - `assert settings.gateway_provider == "deepseek"`; `tests/test_config.py:66-69` - other fields `== ""` | ✅ PASS |
| CORE-01 — values read from a `.env` file | `.env` values win over code defaults | `tests/test_config.py:92` - `assert settings.gateway_provider == "openrouter"` | ✅ PASS |
| CORE-02 — `.env.example` presets safe non-secret defaults + empty secrets | provider + 3 model slugs non-empty; `GATEWAY_API_KEY`/`CF_ACCOUNT_ID`/`CF_GATEWAY_ID` empty | static — `.env.example:13` `GATEWAY_PROVIDER=deepseek`, `.env.example:36-38` three model slugs `deepseek-flash`, `.env.example:23,26,27` secrets empty; code-side guard `tests/test_config.py:78` - `assert settings.gateway_api_key == ""` | ✅ PASS (static, from 01-platform) |
| CORE-03 — keyring first, `.env` fallback | keyring value returned when present | `tests/test_secrets.py:33` - `assert resolve_secret(SECRET_NAME) == "keyring-key"`; `src/core/secrets.py:18-23` keyring path first | ✅ PASS |
| CORE-04 — `NoKeyringError` → fall back to `.env`, no crash | returns `.env` value, no exception | `tests/test_secrets.py:47` - `assert resolve_secret(SECRET_NAME) == "env-key"`; `src/core/secrets.py:20-21` `except keyring.errors.NoKeyringError` | ✅ PASS |
| CORE-04 — only `NoKeyringError` is caught; other keyring errors propagate | a non-`NoKeyringError` `keyring.errors.KeyringError` escapes `resolve_secret` | `tests/test_secrets.py:59` - `with pytest.raises(keyring.errors.KeyringError)`; `tests/test_secrets.py:60` - `resolve_secret(SECRET_NAME)` | ✅ PASS |
| CORE-05 — POSIX `.env` looser than `0600` → inspect via `os.stat` and warn | emits a pt-BR warning, never hard-fails | `tests/test_config.py:129` - `assert len(warnings) == 1`; `tests/test_config.py:131` - message contains `"permissões mais abertas que 0600"`; `src/core/config.py:52-61` `os.stat` + `mode & 0o077` + `logger.warning` | ✅ PASS |
| CORE-05 — group-only (`0o640`) and other-only (`0o604`) bits each warn | both distinct loose-bit modes trigger a warning | `tests/test_config.py:135` - `@pytest.mark.parametrize("mode", [0o640, 0o604])`; `tests/test_config.py:150` - `assert len(warnings) == 1` | ✅ PASS |

**Status**: ✅ All ACs covered; every asserted value matches the spec outcome.

---

## Discrimination Sensor

Run in an isolated git worktree (`/tmp/opencode/scratch-02core`), mutated there only, then discarded. Baseline `git status --porcelain` was clean before and after (confirmed below).

Re-run of the two previously-surviving mutants (now with the strengthened tests):

| # | Mutation | File:line | Description | Killed? |
| --- | -------- | --------- | ----------- | ------- |
| M2 | `src/core/secrets.py:20` | `except keyring.errors.NoKeyringError` → `except Exception` | ✅ **Killed** (`test_unrelated_keyring_error_propagates` failed) |
| M4a | `src/core/config.py:55` | `mode & 0o077` → `mode & 0o007` (ignore group bits) | ✅ **Killed** (`test_check_env_permissions_warns_on_group_or_other_bits[0o640]` failed) |
| M4b | `src/core/config.py:55` | `mode & 0o077` → `mode & 0o070` (ignore other bits) | ✅ **Killed** (`test_check_env_permissions_warns_on_group_or_other_bits[0o604]` failed) |

Prior run (unchanged code, still discriminating): M1 reversed resolution order, M3 empty-keyring-treated-as-present, M5 `keyring_backend_status` reads a secret — all killed.

**Sensor depth**: lightweight (behavior-level mutations on the highest-risk new code)
**Result**: 5/5 killed — ✅ PASS (both previously-surviving mutants now killed)

---

## Edge Cases

- [x] Secret absent from both keyring and `.env` → clear named error — `tests/test_secrets.py:78` `pytest.raises(SecretNotFoundError)`; message asserts `tests/test_secrets.py:82-83` (`SECRET_NAME` in message, `"não encontrada"` in message).
- [x] Keyring present but lacks the entry → `.env` for that entry — `tests/test_secrets.py:68` `assert resolve_secret(SECRET_NAME) == "env-key"`.
- [x] Empty keyring value treated as missing → `.env` — `tests/test_secrets.py:93` `assert resolve_secret(SECRET_NAME) == "env-key"`.

---

## Code Quality

| Principle | Status |
| ---------------- | ------ |
| Minimum code | ✅ |
| Surgical changes | ✅ |
| No scope creep | ✅ |
| Matches patterns | ✅ |
| Spec-anchored outcome check (asserted values match spec) | ✅ |
| Per-layer Coverage Expectation met (domain 1:1 ACs; config/secrets are pure logic) | ✅ |
| Every test maps to a spec requirement — no unclaimed tests | ✅ |
| Documented guidelines followed: `AGENTS.md` (language mandate, loopback/import/security invariants) | ✅ |

---

## Test Execution

- **Command**: `uv run pytest -q && uv run ruff check . && uv run ruff format --check .`
- **Result**: 34 passed, 0 failed, 0 skipped (pytest); `ruff check` and `ruff format --check` both pass.
- **Tests authored (02-core)**: 19 (config 12 = 6 + 6 incl. 2-param permission test; secrets 7)
- **Tests executed**: 34 (15 from 01-platform `tests/test_cli.py` + 19 from 02-core)
- **Test count before feature**: 15
- **Test count after feature**: 34
- **Delta**: +19 new tests
- **Skipped tests**: none
- **Failures**: none

---

## Requirement Traceability Update

| Requirement | Previous Status | New Status |
| ----------- | --------------- | ------------ |
| CORE-01     | Pending         | ✅ Verified  |
| CORE-02     | Pending         | ✅ Verified (static, 01-platform) |
| CORE-03     | Pending         | ✅ Verified  |
| CORE-04     | Pending         | ✅ Verified  |
| CORE-05     | Pending         | ✅ Verified  |

---

## Summary

**Overall**: ✅ Ready

**Spec-anchored check**: 5/5 ACs matched spec outcome; 0 gaps.

**Sensor**: 5/5 mutations killed (the two previously-surviving mutants are now killed by the strengthened tests).

**Test execution**: 34 passed, 0 failed, 0 skipped.

**What works**: All five acceptance criteria and all three edge cases are implemented correctly and covered by discriminating tests. Config loads uniformly via pydantic-settings; secrets cascade keyring→`.env` with `NoKeyringError`-only catch; the POSIX permission guard warns on any group/other bit; `.env.example` ships with empty secrets.
