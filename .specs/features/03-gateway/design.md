# Gateway Client Design

**Spec**: `.specs/features/03-gateway/spec.md`
**Status**: Draft

---

## Architecture Overview

`src/gateway/` wraps the OpenAI SDK's `AsyncOpenAI` behind a single config-driven async client. It resolves provider-specific base URLs and headers from the `Settings` model (`02-core`), retries transient HTTP statuses with exponential backoff via `tenacity`, and produces Pydantic-validated structured outputs using a capability-aware response-format strategy (never assuming universal `json_schema` support).

```mermaid
graph TD
    CALLER["Pipeline / API callers (05/06/09)"] --> C["GatewayClient.complete()"]
    C --> B["build_client(settings)"]
    B --> S["Settings + resolve_secret (02-core)"]
    B --> PR["providers.resolve_base_url / resolve_default_headers"]
    B --> A["AsyncOpenAI (openai SDK)"]
    C --> R["tenacity AsyncRetrying (429/502/503/504)"]
    C --> SO["structured outputs: json_schema | json_object + Pydantic v2"]
    C --> E["errors: GatewayConfigError / GatewayTransientError"]
```

The client is provider-agnostic at call time: callers pass a model slug and messages; the provider difference is resolved once at construction into the `AsyncOpenAI` instance's `base_url`, `api_key`, and `default_headers`. Callers never write provider-specific HTTP code (P1 story).

---

## Approach Exploration

| Approach | Shape | Trade-off | Verdict |
| --- | --- | --- | --- |
| A — single file | All logic in `client.py` | Least code, but URL/header/retry/structured concerns are tangled and hard to unit-test in isolation | Rejected |
| B — modular package | `providers.py` (enum + URL + headers), `errors.py` (exceptions), `client.py` (client + retry + structured) | Each concern isolated and independently testable; matches the 01/02 file layout | **Chosen** |
| C — per-provider subclasses + factory | `OpenRouterClient` / `CloudflareClient` / `DeepSeekClient` / `GenericClient` | Providers differ only in base URL + headers, so subclasses add surface for zero benefit and leak provider types to callers | Rejected |

---

## Code Reuse Analysis

### Existing Components to Leverage

| Component | Location | How to Use |
| --- | --- | --- |
| `Settings` (pydantic-settings) | `src/core/config.py` | `get_settings()` supplies `gateway_provider`, `gateway_base_url`, `cf_account_id`, `cf_gateway_id`; model slugs (`ocr_model`, `essay_grader_model`, `stem_grader_model`) are read by callers, not the gateway |
| `resolve_secret` | `src/core/secrets.py` | Resolve `gateway_api_key` (keyring first, `.env` fallback) for the SDK `api_key` and Cloudflare `cf-aig-authorization` header |
| `SecretNotFoundError` | `src/core/secrets.py` | Already fails fast when the key is absent — propagated, not re-wrapped, by `build_client` |

### Integration Points

| System | Integration Method |
| --- | --- |
| `src/pipeline` (05/06) | Calls `GatewayClient.complete(model=..., messages=..., response_model=..., supports_structured_outputs=...)` |
| `src/api` (09) | Reaches models only through the pipeline; does not touch `src/gateway` directly |

---

## Components

### `GatewayProvider` (`src/gateway/providers.py`)

- **Purpose**: Closed set of the four provider kinds plus a strict string parser.
- **Interfaces**:
  - `GatewayProvider(str, Enum)` — members `OPENROUTER = "openrouter"`, `CLOUDFLARE = "cloudflare"`, `DEEPSEEK = "deepseek"`, `GENERIC = "generic"`.
  - `GatewayProvider.parse(value: str) -> GatewayProvider` — returns the member; raises `GatewayConfigError` on empty/unknown value.
- **Dependencies**: `enum`, `src/gateway/errors.py`.
- **Reuses**: nothing (new).

### `resolve_base_url` (`src/gateway/providers.py`)

- **Purpose**: Turn `Settings` into the correct `AsyncOpenAI` base URL, failing fast on malformed config.
- **Interfaces**:
  - `resolve_base_url(provider: GatewayProvider, settings: Settings) -> str`
    - `OPENROUTER` → `settings.gateway_base_url or OPENROUTER_DEFAULT_BASE_URL` (`https://openrouter.ai/api/v1`).
    - `CLOUDFLARE` → `https://gateway.ai.cloudflare.com/v1/{cf_account_id}/{cf_gateway_id}/compat`; raises `GatewayConfigError` if either ID is empty.
    - `DEEPSEEK` → `https://api.deepseek.com` (ignores `gateway_base_url`).
    - `GENERIC` → `settings.gateway_base_url` after validation; raises `GatewayConfigError` if empty, not a `https://` URL (plain `http://` is allowed only for loopback `127.0.0.1`/`localhost`), or malformed.
- **Dependencies**: `urllib.parse`, `src/gateway/errors.py`, `src/core/config.py`.
- **Reuses**: `Settings` fields.

### `resolve_default_headers` (`src/gateway/providers.py`)

- **Purpose**: Provider-specific default headers.
- **Interfaces**:
  - `resolve_default_headers(provider: GatewayProvider, *, cf_aig_token: str = "") -> dict[str, str]`
    - `OPENROUTER` → `{"HTTP-Referer": OPENROUTER_REFERER, "X-Title": OPENROUTER_TITLE}` (attribution-only constants).
    - `CLOUDFLARE` → `{"cf-aig-authorization": "Bearer " + cf_aig_token}` when the token is non-empty, else `{}`.
    - `DEEPSEEK` → `{}` (no provider-specific headers).
    - `GENERIC` → `{}`.
- **Dependencies**: `src/gateway/providers.py` (`GatewayProvider`), `src/core/config.py`.
- **Reuses**: none.

### `build_client` (`src/gateway/client.py`)

- **Purpose**: Construct the `AsyncOpenAI` instance from settings (GWAY-01).
- **Interfaces**:
  - `build_client(settings: Settings | None = None) -> AsyncOpenAI`
    - Resolves provider, `base_url`, `api_key` (`resolve_secret("gateway_api_key")`), and `default_headers`.
    - Passes `max_retries=0` so the SDK's built-in retry is disabled — `tenacity` owns retries deterministically.
- **Dependencies**: `openai.AsyncOpenAI`, `src/gateway/providers.py`, `src/core/secrets.py`.
- **Reuses**: `resolve_secret`, `Settings`.

### Retry policy (`src/gateway/client.py`)

- **Purpose**: Transient-error resilience (GWAY-04).
- **Interfaces**:
  - `TRANSIENT_STATUS_CODES = frozenset({429, 502, 503, 504})`.
  - `is_retryable(exc: BaseException) -> bool` — `isinstance(exc, openai.APIStatusError) and exc.status_code in TRANSIENT_STATUS_CODES`.
  - `retry_async(call, *, max_retries, retry_min_wait, retry_max_wait) -> Any` — wraps `call()` in `tenacity.AsyncRetrying` with `wait_exponential` + `stop_after_attempt(max_retries + 1)`.
- **Dependencies**: `tenacity`, `openai`.
- **Reuses**: none.

### Structured-output helpers (`src/gateway/client.py`)

- **Purpose**: Capability-aware response-format selection + local validation (GWAY-05, GWAY-06).
- **Interfaces**:
  - `build_response_format(supports_structured_outputs: bool, response_model: type[BaseModel]) -> dict`
    - `True` → `{"type": "json_schema", "json_schema": {"name": response_model.__name__, "schema": response_model.model_json_schema(), "strict": True}}`.
    - `False` → `{"type": "json_object"}`.
  - `parse_structured(content: str, response_model: type[TModel]) -> TModel` — `response_model.model_validate_json(content)`; raises Pydantic `ValidationError` on mismatch.
- **Dependencies**: `pydantic`.
- **Reuses**: none.

### `GatewayClient` + `complete` (`src/gateway/client.py`)

- **Purpose**: The single public entry point tying construction, retry, and structured outputs together.
- **Interfaces**:
  - `GatewayClient(settings=None, *, max_retries=3, retry_min_wait=1.0, retry_max_wait=30.0)` — builds the inner `AsyncOpenAI`; retry params are injectable for fast tests.
  - `async complete(messages, *, model: str, response_model: type[TModel] | None = None, supports_structured_outputs: bool = False) -> str | TModel` (typed with `@overload`):
    - `response_model is None` → returns the raw `choices[0].message.content` string.
    - `response_model` set → sends the capability-aware `response_format`, then `parse_structured(...)` and returns the validated model (both paths validate locally; only the wire `response_format` differs).
    - On `tenacity.RetryError` (exhausted) → raises `GatewayTransientError` carrying the last `status_code`.
- **Dependencies**: `src/gateway/client.py` (`build_client`, retry, structured), `src/gateway/errors.py`.
- **Reuses**: everything above.

### Exceptions (`src/gateway/errors.py`)

- **Purpose**: Surface config and retry-exhaustion failures.
- **Interfaces**:
  - `GatewayError(Exception)` — base.
  - `GatewayConfigError(GatewayError)` — malformed/empty config (message names the offending field; pt-BR if it ever surfaces to a human — this feature has no user-facing strings, so the message is internal/English).
  - `GatewayTransientError(GatewayError)` — `.status_code` carries the last HTTP status after retries are exhausted.
- **Dependencies**: none.

---

## Data Models

No persisted data. The feature reuses the `Settings` fields from `02-core` (`gateway_provider`, `gateway_base_url`, `cf_account_id`, `cf_gateway_id`) and the `gateway_api_key` secret. `response_model` is a caller-supplied Pydantic `BaseModel`; its JSON schema is derived at call time via `model_json_schema()`. The internal `ProviderSpec` is a plain `(base_url, headers)` result of the resolver functions, not a persisted model.

Model slugs are caller-supplied and provider-dependent — OpenRouter uses `provider/model` slugs, while DeepSeek and generic providers use bare names (e.g. `deepseek-flash`). The gateway forwards the slug verbatim and never interprets its format.

---

## Error Handling Strategy

| Error Scenario | Handling | Impact |
| --- | --- | --- |
| Empty/unknown `GATEWAY_PROVIDER` | `GatewayProvider.parse` raises `GatewayConfigError` | Fails fast at construction; no request is sent |
| Empty/malformed generic `GATEWAY_BASE_URL` | `resolve_base_url` raises `GatewayConfigError` | Fails fast at construction |
| Missing `CF_ACCOUNT_ID` / `CF_GATEWAY_ID` | `resolve_base_url` raises `GatewayConfigError` | Fails fast at construction |
| Missing `gateway_api_key` (keyring + `.env`) | `SecretNotFoundError` from `02-core` propagates | Fails fast at construction |
| Transient status `429/502/503/504` | `tenacity` retries with exponential backoff | Caller sees one success after transient failures |
| All retries exhausted | `GatewayTransientError` raised with last `status_code` | Caller sees a surfaced, status-carrying error |

---

## Risks & Concerns

| Concern | Location | Impact | Mitigation |
| --- | --- | --- | --- |
| No `cf_aig_authorization` field in `02-core` `Settings` | `src/core/config.py` | Cloudflare gateway token has no home | Reuse the single `gateway_api_key` secret slot as the CF token when `provider=cloudflare` (see Open Decisions) |
| `openai` SDK has its own `max_retries` (default 2) | SDK default | Double retry / non-deterministic backoff | `build_client` sets `max_retries=0`; `tenacity` owns retries |
| `json_schema` support is per-model at runtime (OpenRouter) | provider-dependent | Assuming universal support breaks parsing on non-conformant models | Capability flag is explicit (`supports_structured_outputs`); default is the `json_object` fallback |
| Structured-output schema name must be stable and ≤64 chars | schema construction | `json_schema.name` limits | Use `response_model.__name__`, which is short and stable |
| No explicit HTTP timeout on the SDK client | `build_client` | A hung gateway call blocks until `09-api`'s outer `wait_for` (300s) fires | Set an explicit `AsyncOpenAI(timeout=...)` matching `REQUEST_TIMEOUT_SECONDS` so the client never outlives the request |

---

## Tech Decisions (only non-obvious ones)

| Decision | Choice | Rationale |
| --- | --- | --- |
| Retry ownership | Disable SDK retries (`max_retries=0`); `tenacity.AsyncRetrying` inline (not a decorator) | Decorator params bind at import time; inline `AsyncRetrying` reads injectable per-instance params, keeping tests fast and deterministic |
| Structured output validation | Validate locally in **both** paths; only the wire `response_format` differs | Returns a typed Pydantic object uniformly; JSON mode gets strict validation, `json_schema` gets defense-in-depth |
| Retryable set | Exactly `{429, 502, 503, 504}` via `openai.APIStatusError.status_code` | Matches spec; connection/timeout errors are intentionally not retried (keep it simple) |
| Cloudflare endpoint | `/compat` unified endpoint, not the provider-native `/openai` endpoint | Spec mandates `/compat`; it routes multiple providers through one URL |

---

## Open Decisions (surface before Execute — do not silently resolve)

1. **Exact `GATEWAY_PROVIDER` values.** Proposed: `openrouter`, `cloudflare`, `deepseek`, `generic`. Confirm these strings (and whether `generic` should instead be `openai`/`custom`).
2. **Cloudflare `cf-aig-authorization` token source.** `02-core` has only `gateway_api_key`. Proposed: when `provider=cloudflare`, treat the resolved `gateway_api_key` as the Cloudflare API token and send it as `cf-aig-authorization: Bearer <token>` (and as the SDK `api_key`). If the CF token must be distinct from the provider key, `02-core` `Settings` needs a new `cf_aig_authorization` field — a cross-feature change.
3. **`HTTP-Referer` / `X-Title` values.** These are attribution-only. Proposed: constants `http://localhost:8501` and `unesp-grader`. Confirm, or make them config-driven.
4. **How `structured_outputs` is detected.** Proposed: the caller passes `supports_structured_outputs: bool` (derived from a config/registry re-verified at design time), NOT a live per-call `GET /models` lookup — keeps the client network-free in unit tests and avoids a second HTTP call per request. Confirm this matches the "detect at runtime" intent (runtime = at call time from capability info, not a live catalog fetch).
5. **Single `complete()` vs per-provider methods.** Proposed: one `complete()` with an optional `response_model`; providers differ only in construction, never in the call path.
