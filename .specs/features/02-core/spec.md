# Configuration & Secrets Manager Specification

## Problem Statement

The app calls paid AI gateways and touches sensitive student exam data, so credentials must never be committed or hardcoded. Components need a single, cross-platform way to load configuration and resolve secrets from the OS keyring, with a safe fallback for headless Linux.

## Goals

- [ ] Zero API keys, account IDs, or tokens are committed, hardcoded, or logged.
- [ ] Settings load uniformly via pydantic-settings; secrets resolve from keyring with a `.env` fallback.

## Out of Scope

| Feature | Reason |
| --- | --- |
| Cloud KMS / hardware enclaves | Local desktop app; OS keyring is the boundary |
| OAuth / user account flows | API keys only for the configured gateways |
| Multi-user secret scoping | Single local user per installation |

## Assumptions & Open Questions

| Assumption / decision | Chosen default | Rationale | Confirmed? |
| --- | --- | --- | --- |
| Keyring backend | OS-native: Windows Credential Manager, Ubuntu SecretService/GNOME Keyring, macOS Keychain | The initial spec names these exact backends | y |
| Headless fallback trigger | Catch `keyring.errors.NoKeyringError` and fall back to `.env` | Headless Linux/WSL has no keyring daemon | y |
| `.env` permission enforcement | Warn, do not hard-fail, when looser than `0600` | A hard failure blocks legitimate local use; a warning keeps the zero-credential policy visible | y |

**Open questions:** none - all resolved or logged above.

## User Stories

### P1: Uniform configuration ⭐ MVP

**User Story**: As a backend component, I want a single settings object so I read gateway, model, and API configuration the same way everywhere.

**Why P1**: Every downstream component (gateway, pipeline, API, UI) depends on it.

**Acceptance Criteria**:

1. The system SHALL load settings via pydantic-settings from environment variables and `.env`, exposing `GATEWAY_PROVIDER`, `GATEWAY_BASE_URL`, `GATEWAY_API_KEY`, `CF_ACCOUNT_ID`, `CF_GATEWAY_ID`, `OCR_MODEL`, `ESSAY_GRADER_MODEL`, and `STEM_GRADER_MODEL`.
2. The system SHALL ship a `.env.example` that presets safe non-secret defaults (`GATEWAY_PROVIDER` and the three model slugs) and keeps every secret field (`GATEWAY_API_KEY`, `CF_ACCOUNT_ID`, `CF_GATEWAY_ID`) empty so no credential is ever seeded.

**Independent Test**: Load settings with only `GATEWAY_PROVIDER` set and confirm defaults populate and no secret is present.

### P1: Cascading secret resolution ⭐ MVP

**User Story**: As a backend component, I want a secrets manager so I can read gateway credentials without hardcoding them.

**Why P1**: The gateway cannot authenticate without it.

**Acceptance Criteria**:

1. WHEN a secret is requested THEN the system SHALL resolve it from the OS keyring first and fall back to a `.env` file loaded via pydantic-settings.
2. IF the keyring raises `keyring.errors.NoKeyringError` THEN the system SHALL fall back to the `.env` file without crashing.

**Independent Test**: Store a value in keyring and confirm it wins over `.env`; simulate `NoKeyringError` and confirm `.env` is used.

### P2: POSIX permission guard

**User Story**: As the repository owner, I want the `.env` permissions checked so a loose file cannot silently expose credentials.

**Why P2**: Defense-in-depth for the zero-credential policy.

**Acceptance Criteria**:

1. IF on Linux or macOS the `.env` file permissions are looser than `0600` THEN the system SHALL inspect the permissions via `os.stat` and warn the user.

**Independent Test**: `chmod 0644 .env`, load config, and confirm a warning is emitted.

## Edge Cases

- IF a requested secret is absent from both keyring and `.env` THEN the system SHALL raise a clear configuration error naming the missing variable.
- IF keyring is present but lacks the specific entry THEN the system SHALL fall back to `.env` for that entry only.

## Requirement Traceability

| Requirement ID | Story | Phase | Status |
| --- | --- | --- | --- |
| CORE-01 | P1: Uniform configuration | - | Pending |
| CORE-02 | P1: Uniform configuration | - | Pending |
| CORE-03 | P1: Cascading secret resolution | - | Pending |
| CORE-04 | P1: Cascading secret resolution | - | Pending |
| CORE-05 | P2: POSIX permission guard | - | Pending |

**Coverage:** 5 total, 0 mapped to tasks, 5 unmapped ⚠️

## Success Criteria

- [ ] No secret value appears in the repository, in logs, or in `/api/v1/health` output.
- [ ] Configuration and secrets load identically on Windows, Ubuntu, and macOS.
