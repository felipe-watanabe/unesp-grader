# LESSONS - auto-maintained by scripts/lessons.py

> Machine-owned. Do NOT hand-edit. Changes are overwritten on the next `lessons.py` write.
> Canonical state lives in `.specs/lessons.json`. Edit lessons only via the script.
> promote_threshold=2 distinct features · window_days=45 · quarantine_threshold=2

## Confirmed (load these at Specify/Design)

Corroborated across multiple features. Safe to apply as guidance.

_none_

## Candidates (under observation - do NOT load as guidance yet)

Seen once or not yet corroborated. Tracked, not trusted.

### L-001 - A test exercising a timeout threshold must encode the exact boundary in its clock fixture so an off-by-one in the configured value fails the test.
- signal: `surviving_mutant` · recurrence: 1 feature(s) · scope: `tests/test_cli.py` · harmful: 0
- features: 01-platform
- evidence: src/cli.py:27 (HEALTH_TIMEOUT_SECONDS 30 -> 31) (tests/test_cli.py)
- last seen: 2026-12-04T00:22:03Z

### L-002 - A process orchestrator that launches child servers must detect child startup or bind failure and surface a clear error instead of continuing.
- signal: `ac_gap` · recurrence: 1 feature(s) · scope: `src/cli.py` · harmful: 0
- features: 01-platform
- evidence: .specs/features/01-platform/spec.md:76 (src/cli.py)
- last seen: 2026-12-04T00:22:10Z

### L-003 - Cover permission checks with group-only and other-only modes, not a single mode that sets both bits.
- signal: `surviving_mutant` · recurrence: 1 feature(s) · scope: `src/core/config.py` · harmful: 0
- features: 02-core
- evidence: src/core/config.py:55 (src/core/config.py)
- last seen: 2026-12-04T00:33:26Z

### L-004 - Assert the exact exception type a fallback path catches and that unrelated errors still propagate instead of being silently swallowed.
- signal: `surviving_mutant` · recurrence: 1 feature(s) · scope: `src/core/secrets.py` · harmful: 0
- features: 02-core
- evidence: src/core/secrets.py:20 (src/core/secrets.py)
- last seen: 2026-12-04T00:33:36Z

### L-005 - Test every provider-specific branch of a client factory for its resolved base URL and headers, not only a representative happy path
- signal: `surviving_mutant` · recurrence: 1 feature(s) · scope: `gateway` · harmful: 0
- features: 03-gateway
- evidence: src/gateway/client.py:41 (gateway)
- last seen: 2026-12-04T00:53:51Z

### L-006 - Test the accepted branch of each URL validation rule in addition to the rejected branch
- signal: `surviving_mutant` · recurrence: 1 feature(s) · scope: `gateway` · harmful: 0
- features: 03-gateway
- evidence: src/gateway/providers.py:97 (gateway)
- last seen: 2026-12-04T00:53:51Z

### L-007 - When a spec names a literal output format, assert that exact format in the output and record any schema deviation as an AD rather than leaving it an open decision.
- signal: `spec_precision_gap` · recurrence: 1 feature(s) · scope: `pipeline` · harmful: 0
- features: 05-transcription
- evidence: TRSC-01 (pipeline)
- last seen: 2026-12-04T01:43:45Z

### L-008 - Persist a link-by-key association (label/position) with at least one out-of-order or subset case, so key-based linkage is discriminated from order-based linkage.
- signal: `surviving_mutant` · recurrence: 1 feature(s) · scope: `repo-layer` · harmful: 0
- features: 07-persistence
- evidence: tests/test_repository.py:438 (repo-layer)
- last seen: 2026-12-04T02:10:31Z

### L-009 - For deterministic-output tests, assert the pinned value (e.g. embedded creation date/metadata) rather than byte-equality of two same-process renders, since timestamps embed at coarse granularity and can coincide.
- signal: `surviving_mutant` · recurrence: 1 feature(s) · scope: `export` · harmful: 0
- features: 08-export
- evidence: tests/test_report.py:463 (export)
- last seen: 2026-12-04T13:36:03Z

### L-010 - A redaction filter with overlapping rules (header regex and Bearer regex) needs a test value that only the header rule matches, so removing that branch fails its own test.
- signal: `surviving_mutant` · recurrence: 1 feature(s) · scope: `src/core/logging.py` · harmful: 0
- features: 11-logging
- evidence: src/core/logging.py:44 (src/core/logging.py)
- last seen: 2026-12-04T15:42:07Z

### L-011 - Pin the exact pt-BR wording of user-facing notices in the spec so tests can assert it verbatim
- signal: `spec_precision_gap` · recurrence: 1 feature(s) · scope: `ui-notices` · harmful: 0
- features: 12-draft-isolation
- evidence: DRFT-06 (src/ui/app.py:184,256-258) (ui-notices)
- last seen: 2026-12-06T18:35:33Z

## Quarantined (failed when applied - ignore)

A confirmed lesson that recurred alongside failure. Kept for the maintainer to review.

_none_
