# Gateway Client Tasks

## Execution Protocol (MANDATORY -- do not skip)

Implement these tasks with the `tlc-spec-driven` skill: **activate it by name and follow its Execute flow and Critical Rules.** Do not search for skill files by filesystem path. The skill is the source of truth for the full flow (per-task cycle, sub-agent delegation, adequacy review, Verifier, discrimination sensor).

**If the skill cannot be activated, STOP and tell the user - do not proceed without it.**

---

**Design**: `.specs/features/03-gateway/design.md`
**Status**: Draft

---

## Test Coverage Matrix

> Generated from `AGENTS.md` (project guidelines: pytest + mypy + ruff; tests authored in every task, executed only in the final Test Execution phase) and the spec. The gateway is pure I/O-adjacent logic: `AsyncOpenAI`, `tenacity`, and `resolve_secret` are mocked; no live network calls.

| Code Layer | Required Test Type | Coverage Expectation | Location Pattern | Run Command (used only in the Test Execution phase) |
| --- | --- | --- | --- | --- |
| Exceptions (`errors.py`) | unit | Both edge cases: exhausted retries carry the last status; config fail-fast names the offending field | `tests/test_gateway_errors.py` | `pytest -q -m "not integration"` |
| Provider resolution (`providers.py`) | unit | GWAY-01..04: correct base URL + headers per provider (incl. DeepSeek); every listed edge case (empty/malformed base URL, missing CF IDs, unknown provider) | `tests/test_gateway_providers.py` | `pytest -q -m "not integration"` |
| Client (`client.py`: build_client, retry, structured, complete) | unit | GWAY-01..07: 1:1 to ACs; mock `AsyncOpenAI` + `tenacity` (tiny injected timings) | `tests/test_gateway_client.py` | `pytest -q -m "not integration"` |

---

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

### Phase 1: Provider resolution & client construction

**Worker profile**: judgement

Provider enum, base-URL and header resolution, exception types, and the `AsyncOpenAI` factory. This is GWAY-01..04 plus the two config edge cases.

```
T1 -> T2
T2 -> T3
T2 -> T4
T3 -> T4
```

### Phase 2: Retry, structured outputs & orchestration

**Worker profile**: judgement

Transient-error retry, capability-aware structured outputs, and the public `complete()` entry point that ties them together. This is GWAY-05..07.

```
T5 -> T7
T6 -> T7
```

### Phase 3: Test Execution

**Worker profile**: test-execution

Reserved final phase. The only place tests are executed.

```
T8 -> T9
```

---

## Task Breakdown

### T1: Create `src/gateway/errors.py` (exception types)

**What**: Create the `src/gateway` package marker and the three exception types: `GatewayError` (base), `GatewayConfigError` (config fail-fast), `GatewayTransientError` (carries the last HTTP status).
**Where**: `src/gateway/errors.py`
**Depends on**: None
**Reuses**: N/A (new package)

**Requirement**: GWAY-01 (config fail-fast), GWAY-05 (exhausted-retries error)

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `src/gateway/__init__.py` empty package marker exists
- [x] `GatewayError(Exception)` defined as the base class
- [x] `GatewayConfigError(GatewayError)` defined; its message names the offending config field
- [x] `GatewayTransientError(GatewayError)` defined with a `status_code: int` attribute
- [x] Unit tests written (in `tests/test_gateway_errors.py`): 3 test cases — `GatewayTransientError` stores/exposes the last `status_code`; `GatewayConfigError` message names the field; both subclass `GatewayError` — compile, not executed
- [x] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [x] Test count: 3 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

---

### T2: Create `src/gateway/providers.py` (`GatewayProvider` + `resolve_base_url`)

**What**: The provider enum with a strict parser, plus `resolve_base_url()` producing the correct base URL for each provider and failing fast on malformed config.
**Where**: `src/gateway/providers.py`
**Depends on**: T1
**Reuses**: `src/core/config.py` (`Settings`), `src/gateway/errors.py` (`GatewayConfigError`)

**Requirement**: GWAY-01, GWAY-03, GWAY-04

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `GatewayProvider(str, Enum)` with `OPENROUTER="openrouter"`, `CLOUDFLARE="cloudflare"`, `DEEPSEEK="deepseek"`, `GENERIC="generic"`
- [x] `GatewayProvider.parse(value: str)` maps the four values and raises `GatewayConfigError` on empty/unknown input
- [x] `resolve_base_url(provider, settings)` returns: OpenRouter default `https://openrouter.ai/api/v1` (or `gateway_base_url` override); Cloudflare `https://gateway.ai.cloudflare.com/v1/{cf_account_id}/{cf_gateway_id}/compat`; DeepSeek `https://api.deepseek.com`; generic `gateway_base_url`
- [x] Fails fast (`GatewayConfigError`) when generic `gateway_base_url` is empty/malformed, is not `https://` (plain `http://` allowed only for loopback `127.0.0.1`/`localhost`), or Cloudflare `cf_account_id`/`cf_gateway_id` is empty
- [x] Unit tests written (in `tests/test_gateway_providers.py`): 12 test cases — generic valid; generic empty → error; generic malformed → error; generic `http://` (non-loopback) → error; generic `http://` loopback → accepted; OpenRouter default; OpenRouter override; Cloudflare URL built from both IDs; Cloudflare missing account ID → error; Cloudflare missing gateway ID → error; DeepSeek URL — compile, not executed
- [x] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [x] Test count: 12 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

---

### T3: Add `resolve_default_headers()` to `providers.py`

**What**: Provider-specific default headers: OpenRouter `HTTP-Referer` + `X-Title`, Cloudflare optional `cf-aig-authorization`, generic none.
**Where**: `src/gateway/providers.py`
**Depends on**: T2
**Reuses**: `src/gateway/providers.py` (`GatewayProvider`)

**Requirement**: GWAY-02, GWAY-03, GWAY-04

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `resolve_default_headers(provider, *, cf_aig_token="")` returns `{"HTTP-Referer": ..., "X-Title": ...}` for OpenRouter (attribution constants)
- [x] Returns `{"cf-aig-authorization": "Bearer <token>"}` for Cloudflare when the token is non-empty, else `{}`
- [x] Returns `{}` for DeepSeek (no provider-specific headers) and for generic
- [x] Unit tests written (in `tests/test_gateway_providers.py`): 5 test cases — OpenRouter headers present with expected values; Cloudflare with token → header present; Cloudflare empty token → no header; DeepSeek → empty dict (no special headers); generic → empty dict — compile, not executed
- [x] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [x] Test count: 5 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

---

### T4: Create `src/gateway/client.py` (`build_client`)

**What**: The `AsyncOpenAI` factory: resolve provider, base URL, secret key, and default headers; disable SDK retries so tenacity owns them.
**Where**: `src/gateway/client.py`
**Depends on**: T2, T3
**Reuses**: `src/gateway/providers.py` (`resolve_base_url`, `resolve_default_headers`), `src/core/secrets.py` (`resolve_secret`)

**Requirement**: GWAY-01

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `build_client(settings=None)` constructs `AsyncOpenAI` with `base_url`, `api_key` (`resolve_secret("gateway_api_key")`), `default_headers`, and `max_retries=0`
- [x] Uses `get_settings()` when no `settings` is passed
- [x] Propagates `GatewayConfigError` (from `resolve_base_url`) and `SecretNotFoundError` (from `resolve_secret`) without swallowing
- [x] Unit tests written (in `tests/test_gateway_client.py`, mocking `AsyncOpenAI` and `resolve_secret`): 5 test cases — correct `base_url`/`api_key`/`default_headers`/`max_retries=0` passed; `resolve_secret` called for the key; empty generic base URL propagates `GatewayConfigError`; missing key propagates `SecretNotFoundError`; `provider=cloudflare` reuses `gateway_api_key` as the `cf-aig-authorization` token — compile, not executed
- [x] Build gate passes: `python -m compileall -q src tests && mypy src tests && pytest --collect-only -q`
- [x] Test count: 5 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: build

---

### T5: Add retry policy to `client.py` (`is_retryable` + `retry_async`)

**What**: Transient-error retry: the retryable-status predicate and the `tenacity.AsyncRetrying` wrapper with injectable exponential-backoff params.
**Where**: `src/gateway/client.py`
**Depends on**: T4
**Reuses**: `tenacity`, `openai.APIStatusError`

**Requirement**: GWAY-05

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `TRANSIENT_STATUS_CODES = frozenset({429, 502, 503, 504})`
- [x] `is_retryable(exc)` returns `True` for `APIStatusError` with a status in the set, else `False`
- [x] `retry_async(call, *, max_retries, retry_min_wait, retry_max_wait)` applies `AsyncRetrying(wait=wait_exponential(...), stop=stop_after_attempt(max_retries + 1), retry=retry_if_exception(is_retryable))`
- [x] Unit tests written (in `tests/test_gateway_client.py`): 5 test cases — `is_retryable` true for each transient status; false for 400/500; `retry_async` retries then returns success (call count asserted); `retry_async` exhausts and surfaces the last error; non-retryable error raises immediately (one call) — compile, not executed
- [x] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [x] Test count: 5 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

---

### T6: Add structured-output helpers to `client.py` (`build_response_format` + `parse_structured`)

**What**: Capability-aware response-format selection (`json_schema` vs `json_object`) and strict local Pydantic v2 validation.
**Where**: `src/gateway/client.py`
**Depends on**: T4
**Reuses**: `pydantic.BaseModel`

**Requirement**: GWAY-06, GWAY-07

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `build_response_format(supports_structured_outputs, response_model)` returns `{"type": "json_schema", "json_schema": {"name": <__name__>, "schema": <model_json_schema()>, "strict": True}}` when the flag is `True`
- [x] Returns `{"type": "json_object"}` when the flag is `False`
- [x] `parse_structured(content, response_model)` validates via `model_validate_json` and returns the model instance; raises Pydantic `ValidationError` on mismatch
- [x] Unit tests written (in `tests/test_gateway_client.py`): 6 test cases — json_schema shape correct (name/schema/strict); json_object shape correct; `parse_structured` valid JSON → model; invalid JSON → `ValidationError`; missing field → `ValidationError`; schema name equals the model class name — compile, not executed
- [x] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [x] Test count: 6 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

---

### T7: Add `GatewayClient.complete()` and re-export public API

**What**: The public `GatewayClient` class and `complete()` entry point (typed with `@overload`), plus `src/gateway/__init__.py` re-exports.
**Where**: `src/gateway/client.py`
**Depends on**: T5, T6, T1
**Reuses**: `build_client` (T4), `retry_async` (T5), `build_response_format`/`parse_structured` (T6), `GatewayTransientError` (T1)

**Requirement**: GWAY-01, GWAY-02, GWAY-03, GWAY-04, GWAY-05, GWAY-06, GWAY-07

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `GatewayClient(settings=None, *, max_retries=3, retry_min_wait=1.0, retry_max_wait=30.0)` builds the inner client via `build_client`
- [x] `complete(messages, *, model, response_model=None, supports_structured_outputs=False)` returns the raw `choices[0].message.content` string when `response_model is None`
- [x] With `response_model` set, sends the capability-aware `response_format` and returns a validated model (both paths validate locally)
- [x] Wraps the call in `retry_async`; on `tenacity.RetryError` raises `GatewayTransientError` with the last `status_code`
- [x] `src/gateway/__init__.py` re-exports `GatewayClient`, `build_client`, `GatewayProvider`, `GatewayError`, `GatewayConfigError`, `GatewayTransientError`
- [x] Unit tests written (in `tests/test_gateway_client.py`, mocking `AsyncOpenAI` with `AsyncMock`): 5 test cases — text path returns content; json_schema path passes `response_format` and returns a model; json_object path passes `{"type":"json_object"}` and returns a model; exhaustion raises `GatewayTransientError` with `503`; `model` and `messages` are forwarded to the call — compile, not executed
- [x] Build gate passes: `python -m compileall -q src tests && mypy src tests && pytest --collect-only -q`
- [x] Test count: 5 test cases declared (no silent deletions)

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
- [x] Executed count matches the 41 unit tests authored (3 + 12 + 5 + 5 + 5 + 6 + 5), no deletions or skips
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
- [x] Executed count = 41 (total authored across dev tasks); every skip justified

**Tests**: run-only
**Gate**: test-all

---

## Phase Execution Map

```
Phase 1 → Phase 2 → Phase 3 (Test Execution)

Phase 1:  T1, T2, T3, T4
Phase 2:  T5, T6, T7
Phase 3:  T8, T9
```

Execution is strictly sequential - there is no intra-phase parallelism. A single agent works one task at a time, in order.

---

## Diagram-Definition Cross-Check

| Task | Depends On (task body) | Diagram Shows | Status |
| --- | --- | --- | --- |
| T1 | None | (start) | ✅ Match |
| T2 | T1 | T1 → T2 | ✅ Match |
| T3 | T2 | T2 → T3 | ✅ Match |
| T4 | T2, T3 | T2 → T4, T3 → T4 | ✅ Match |
| T5 | T4 | (cross-phase, not drawn) | ✅ Match |
| T6 | T4 | (cross-phase, not drawn) | ✅ Match |
| T7 | T5, T6, T1 | T5 → T7, T6 → T7 (T1 cross-phase) | ✅ Match |
| T8 | T7 | (cross-phase, not drawn) | ✅ Match |
| T9 | T8 | T8 → T9 | ✅ Match |

---

## Test Co-location Validation

| Task | Code Layer Created/Modified | Matrix Requires | Task Says | Status |
| --- | --- | --- | --- | --- |
| T1: exceptions | errors (exceptions) | unit | unit | ✅ OK |
| T2: `GatewayProvider` + `resolve_base_url` | provider resolution | unit | unit | ✅ OK |
| T3: `resolve_default_headers` | provider resolution | unit | unit | ✅ OK |
| T4: `build_client` | client (construction) | unit | unit | ✅ OK |
| T5: retry | client (retry) | unit | unit | ✅ OK |
| T6: structured outputs | client (structured) | unit | unit | ✅ OK |
| T7: `GatewayClient.complete` | client (orchestration) | unit | unit | ✅ OK |
| T8 | (no code layer) | run-only | run-only | ✅ OK |
| T9 | (no code layer) | run-only | run-only | ✅ OK |
