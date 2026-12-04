# Managed AI Gateway Client Specification

## Problem Statement

The pipeline must call vision and grading models through a managed gateway, but providers differ in base URLs, headers, and structured-output support. A single async wrapper needs to handle four gateway types (OpenRouter, Cloudflare AI Gateway, DeepSeek, and a generic OpenAI-compatible proxy) with retries and a capability-aware structured-output strategy so callers never assume universal `json_schema` support.

## Goals

- [ ] Call OpenRouter, Cloudflare AI Gateway, DeepSeek, or a generic OpenAI-compatible proxy from one config-driven client.
- [ ] Survive transient errors with exponential backoff and produce Pydantic-validated structured outputs.

## Out of Scope

| Feature | Reason |
| --- | --- |
| Streaming / SSE responses | Deferred to a later phase |
| Model catalog management or billing | The registry is re-verified at design time, not managed in-app |
| Caching of responses | Persistence owns the transcription cache, not the gateway |

## Assumptions & Open Questions

| Assumption / decision | Chosen default | Rationale | Confirmed? |
| --- | --- | --- | --- |
| Model slugs are config-driven, provider-dependent | `.env` via `OCR_MODEL`/`ESSAY_GRADER_MODEL`/`STEM_GRADER_MODEL`; OpenRouter uses `provider/model` slugs, DeepSeek and generic providers use bare names (e.g. `deepseek-flash`) | Slugs are non-static and the format varies by provider | y |
| Structured-output capability is per-endpoint | Detect at runtime; never assume universal `json_schema` support | OpenRouter requires a per-model `structured_outputs` check; Cloudflare `/compat` exposes JSON mode for a limited set | y |
| Retryable status set | `429`, `502`, `503`, `504` | Transient/backpressure errors only | y |

**Open questions:** none - all resolved or logged above.

## User Stories

### P1: Multi-provider client ⭐ MVP

**User Story**: As the pipeline, I want to call any configured gateway through one async client so I do not write provider-specific HTTP code in each caller.

**Why P1**: All grading depends on reaching a model provider.

**Acceptance Criteria**:

1. The system SHALL construct an `AsyncOpenAI` client from pydantic-settings for OpenRouter, Cloudflare AI Gateway, DeepSeek, or a generic OpenAI-compatible base URL.
2. WHEN a request targets OpenRouter THEN the system SHALL include `HTTP-Referer` and `X-Title` headers.
3. WHEN a request targets Cloudflare AI Gateway THEN the system SHALL build the `/compat` URL from `CF_ACCOUNT_ID` and `CF_GATEWAY_ID` and SHALL include the `cf-aig-authorization` header when it is configured.
4. WHEN a request targets DeepSeek THEN the system SHALL use base URL `https://api.deepseek.com` and SHALL NOT add provider-specific headers.

**Independent Test**: Point the client at each of the four gateway types and confirm the correct base URL and headers are produced.

### P1: Transient-error resilience ⭐ MVP

**User Story**: As the pipeline, I want automatic retries so a transient gateway error does not fail a grading run.

**Why P1**: Long multimodal calls hit backpressure regularly; a single failure would be unusable.

**Acceptance Criteria**:

1. IF a call returns a transient status (`429`, `502`, `503`, or `504`) THEN the system SHALL retry with exponential backoff via tenacity.

**Independent Test**: Mock a `503` then a `200`; confirm the client retries and returns the success.

### P2: Capability-aware structured outputs

**User Story**: As the pipeline, I want structured outputs that work across providers so parsing never breaks on a model that lacks `json_schema` support.

**Why P2**: Correctness and robustness; the `json_object` fallback is the safety net, not the MVP path.

**Acceptance Criteria**:

1. WHEN the selected model or endpoint advertises `structured_outputs` THEN the system SHALL request `response_format={"type": "json_schema", ...}`.
2. IF the model or endpoint does not advertise structured outputs THEN the system SHALL fall back to `response_format={"type": "json_object"}` and validate the result locally with Pydantic v2.

**Independent Test**: Mock a model with and without `structured_outputs` and confirm the correct `response_format` and validation path for each.

## Edge Cases

- IF all retries are exhausted THEN the system SHALL raise a surfaced error carrying the last status code.
- IF the gateway base URL is empty or malformed THEN the system SHALL fail fast with a configuration error.

## Requirement Traceability

| Requirement ID | Story | Phase | Status |
| --- | --- | --- | --- |
| GWAY-01 | P1: Multi-provider client | - | Pending |
| GWAY-02 | P1: Multi-provider client | - | Pending |
| GWAY-03 | P1: Multi-provider client | - | Pending |
| GWAY-04 | P1: Multi-provider client | - | Pending |
| GWAY-05 | P1: Transient-error resilience | - | Pending |
| GWAY-06 | P2: Capability-aware structured outputs | - | Pending |
| GWAY-07 | P2: Capability-aware structured outputs | - | Pending |

**Coverage:** 7 total, 0 mapped to tasks, 7 unmapped ⚠️

## Success Criteria

- [ ] The client reaches all four gateway types with correct URLs and headers.
- [ ] A mocked transient failure does not surface to the caller until retries are exhausted.
