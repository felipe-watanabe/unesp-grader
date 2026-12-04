# 03-gateway Validation

**Date**: 2026-12-03
**Spec**: `.specs/features/03-gateway/spec.md`
**Diff range**: `8b1dae8..HEAD` (98cbbb2..a09bbaa)
**Verifier**: independent sub-agent (author ≠ verifier)

---

## Validation: 03-gateway — PASS ✅

---

## Task Completion

| Task | Status  | Notes |
| ---- | ------- | ----- |
| T1   | ✅ Done | `errors.py` + 3 tests |
| T2   | ✅ Done | `GatewayProvider` + `resolve_base_url` + 12 tests |
| T3   | ✅ Done | `resolve_default_headers` + 5 tests |
| T4   | ✅ Done | `build_client` + 5 tests |
| T5   | ✅ Done | `is_retryable` + `retry_async` + 5 tests |
| T6   | ✅ Done | structured-output helpers + 6 tests |
| T7   | ✅ Done | `GatewayClient.complete` + re-exports + 5 tests |
| T8   | ✅ Done | unit suite green |
| T9   | ✅ Done | full suite + lint green |

All 9 tasks done; no blocked or partial tasks. Two fix tasks from the first verification (Cloudflare token wiring, loopback http branch) are closed by test-strengthening commit `a09bbaa`.

---

## Spec-Anchored Acceptance Criteria

| Criterion (WHEN X THEN Y) | Spec-defined outcome | `file:line` + assertion | Result |
| ------------------------- | -------------------- | ----------------------- | ------ |
| GWAY-01: construct `AsyncOpenAI` from pydantic-settings for all 4 providers | `base_url` + `api_key` + `default_headers` + `max_retries=0` forwarded per provider | `tests/test_gateway_client.py:38` — `factory.assert_called_once_with(base_url=…, api_key="sk-test", default_headers=…, max_retries=0)`; `:95` `resolve.assert_called_once_with("gateway_api_key")`; `src/gateway/client.py:31-48` | ✅ PASS |
| GWAY-02: OpenRouter → `HTTP-Referer` + `X-Title` headers | `{"HTTP-Referer": "http://localhost:8501", "X-Title": "unesp-grader"}` | `tests/test_gateway_providers.py:153-162` — `assert headers == {"HTTP-Referer": …, "X-Title": …}` (exact values); `src/gateway/providers.py:77-78` | ✅ PASS |
| GWAY-03: Cloudflare → `/compat` URL + `cf-aig-authorization` when configured | URL `https://gateway.ai.cloudflare.com/v1/{acct}/{gw}/compat`; header `{"cf-aig-authorization": "Bearer <token>"}` | URL: `tests/test_gateway_providers.py:100` exact URL; header: `:165` `== {"cf-aig-authorization": "Bearer cf-token"}`, `:172` `== {}` w/o token; wiring: `tests/test_gateway_client.py:63-80` `api_key == "sk-cf"` + `default_headers == {"cf-aig-authorization": "Bearer sk-cf"}` | ✅ PASS |
| GWAY-04: DeepSeek → `https://api.deepseek.com`, no provider headers | base URL ignores `gateway_base_url`; `{}` headers | `tests/test_gateway_providers.py:139-149` — `== DEEPSEEK_BASE_URL`; `:175` `resolve_default_headers(DEEPSEEK) == {}`; `src/gateway/providers.py:66-67,81` | ✅ PASS |
| GWAY-05: transient `429/502/503/504` → retry w/ exponential backoff | `is_retryable` true only for the 4 statuses; `stop_after_attempt(max_retries + 1)` | `tests/test_gateway_client.py:124-133` true for 429/502/503/504; `:135-142` false for 400/500; `:145-157` retry→success (`await_count == 2`); `:160-176` exhaust (`await_count == 3`, `last.status_code == 503`); `src/gateway/client.py:28,51-53,74` | ✅ PASS |
| GWAY-06: `structured_outputs` → `response_format={"type":"json_schema", …}` | `{"type":"json_schema","json_schema":{name, schema, strict:True}}` | `tests/test_gateway_client.py:194-205` exact dict (`strict: True`); `:239-243` `name == "StructuredAnswer"`; `:281-305` complete sends json_schema; `src/gateway/client.py:81-95` | ✅ PASS |
| GWAY-07: no `structured_outputs` → `json_object` + local Pydantic v2 validation | `{"type":"json_object"}` then `model_validate_json` | `tests/test_gateway_client.py:208-213` `== {"type":"json_object"}`; `:215-236` valid/invalid/missing-field; `:307-325` complete fallback; `src/gateway/client.py:95,98-103` | ✅ PASS |

**Status**: ✅ All ACs covered (GWAY-01..07); both previously-flagged gaps (Cloudflare token wiring, loopback http branch) now asserted.

---

## Discrimination Sensor

Scratch: temporary git worktree at `/tmp/opencode/scratch-gateway` (HEAD `a09bbaa`), discarded after run. Real tree `git status --porcelain` shows only artifact changes before and after.

| # | Mutation | File:line | Description | Killed? |
| - | -------- | --------- | ----------- | ------- |
| M1 | `src/gateway/providers.py:67` | DeepSeek base URL returns `gateway_base_url` instead of constant | ✅ Killed (`test_deepseek_uses_official_base_url`) |
| M2 | `src/gateway/providers.py:97` | generic validation accepts any `http://` (loopback check removed) | ✅ Killed (`test_generic_plain_http_non_loopback_raises`) |
| M3 | `src/gateway/providers.py:13-15` | Cloudflare URL template drops `/compat` | ✅ Killed (`test_cloudflare_builds_compat_url`) |
| M4 | `src/gateway/client.py:28` | `TRANSIENT_STATUS_CODES` gains `500` | ✅ Killed (`test_is_retryable_rejects_non_transient_statuses`) |
| M5 | `src/gateway/client.py:74` | `stop_after_attempt(max_retries)` drops `+1` | ✅ Killed (2 tests: `test_retry_async_exhausts…`, `test_complete_raises_transient_error…`) |
| M6 | `src/gateway/client.py:92` | `"strict": True` → `"strict": False` | ✅ Killed (2 tests: `test_build_response_format_json_schema_shape`, `test_complete_uses_json_schema…`) |
| M7 | `src/gateway/client.py:180` | text path returns a non-content constant | ✅ Killed (`test_complete_returns_text_content`) |
| M8 | `src/gateway/errors.py:25` | `GatewayTransientError` stores `status_code = 0` | ✅ Killed (2 tests: `test_transient_error_exposes_last_status_code`, `test_complete_raises_transient_error…`) |
| M9 | `src/gateway/client.py:41` | `cf_aig_token = ""` (drop Cloudflare token reuse) | ✅ Killed (`test_build_client_cloudflare_reuses_key_as_cf_token`) — re-verified |
| M10 | `src/gateway/providers.py:97` | loopback `http://` accepted branch removed | ✅ Killed (`test_generic_plain_http_loopback_is_accepted[127.0.0.1|localhost]`) — re-verified |

**Sensor depth**: lightweight-plus (10 behavior-level faults)
**Result**: 10/10 killed — ✅ PASS

---

## Edge Cases

- [x] IF all retries are exhausted THEN raise a surfaced error carrying the last status code — `src/gateway/client.py:173-176`; `tests/test_gateway_client.py:327-341` (`GatewayTransientError` `.status_code == 503`), `tests/test_gateway_errors.py:8`.
- [x] IF the gateway base URL is empty or malformed THEN fail fast with a config error — `src/gateway/providers.py:84-102`; `tests/test_gateway_providers.py:32-42` (empty), `:44-53` (malformed + unknown provider), `:56-66` (http non-loopback), `:69-77` (loopback accepted); Cloudflare missing IDs `:113-138`; missing secret `tests/test_gateway_client.py:110-121`.

---

## Code Quality

| Principle | Status |
| ---------------- | ------ |
| Minimum code | ✅ |
| Surgical changes | ✅ |
| No scope creep | ✅ |
| Matches patterns | ✅ |
| Spec-anchored outcome check (asserted values match spec) | ✅ |
| Per-layer Coverage Expectation met (domain 1:1 ACs; routes happy+edge+error) | ✅ |
| Every test maps to a spec requirement - no unclaimed tests | ✅ (41/41 claimed) |
| Documented guidelines followed: `AGENTS.md` (pytest + mypy + ruff) | ✅ |

---

## Test Execution

- **Command**: `uv run pytest -q && uv run ruff check . && uv run ruff format --check .`
- **Result**: 75 passed, 0 failed, 0 skipped; ruff check + format clean
- **Tests authored (sum across dev tasks)**: 41 (3 errors + 12 providers-T2 + 5 providers-T3 + 5 client-T4 + 5 client-T5 + 6 client-T6 + 5 client-T7)
- **Tests executed**: 75 (41 gateway + 34 pre-existing)
- **Test count before feature**: 34
- **Test count after feature**: 75
- **Delta**: +41 new tests
- **Skipped tests**: none
- **Failures**: none

---

## Requirement Traceability Update

| Requirement | Previous Status | New Status |
| ----------- | --------------- | ---------- |
| GWAY-01 | Pending | ✅ Verified |
| GWAY-02 | Pending | ✅ Verified |
| GWAY-03 | Pending | ✅ Verified |
| GWAY-04 | Pending | ✅ Verified |
| GWAY-05 | Pending | ✅ Verified |
| GWAY-06 | Pending | ✅ Verified |
| GWAY-07 | Pending | ✅ Verified |

---

## Summary

**Overall**: ✅ Ready

**Spec-anchored check**: 7/7 ACs matched spec outcome | 0 gaps
**Sensor**: 10/10 mutations killed
**Test execution**: 75 passed, 0 failed; executed = authored (41 gateway)

**What works**: All four base URLs resolve correctly; OpenRouter/DeepSeek/Cloudflare headers correct including the Cloudflare `cf-aig-authorization: Bearer <key>` reuse wiring; transient retry set exact and backoff `+1` correct; `json_schema`/`json_object` strategy and strict local validation correct; both edge cases (exhausted retries carry last status; empty/malformed URL fail fast) asserted to spec values; loopback `http://` accepted branch and non-loopback rejection both asserted.

**Issues found**: none.

**Next steps**: none — feature is done.
