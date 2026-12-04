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

## Quarantined (failed when applied - ignore)

A confirmed lesson that recurred alongside failure. Kept for the maintainer to review.

_none_
