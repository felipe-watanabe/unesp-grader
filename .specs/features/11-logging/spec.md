# Local Logging & Error Notification Specification

## Problem Statement

When the app fails, there is no on-disk log to send back for debugging: only `src/cli.py` and `src/core/config.py` emit log records, nothing configures a file handler, and the FastAPI (`uvicorn`) and Streamlit subprocesses write only to the terminal. Users have no way to attach useful diagnostics to a bug report, and unexpected errors give them no pointer to where diagnostics live.

## Goals

- [ ] Persist application logs to a rotating local file under the app data directory, capturing the CLI orchestrator, the FastAPI backend, and the Streamlit UI.
- [ ] On error, notify the user with a user-friendly pt-BR message that points at the log file, never a traceback.

## Out of Scope

| Feature | Reason |
| --- | --- |
| Remote upload / sending of logs | User asked for local-only storage for now |
| "Open logs folder" button in the UI | Deferred — the chosen UX is a message with the path, not a folder action |
| Log shipping / aggregation / structured metrics | Not needed for the MVP debug flow |
| Redaction of non-secret PII from log text | Only secrets (credentials) are in scope |

---

## Assumptions & Open Questions

| Assumption / decision | Chosen default | Rationale | Confirmed? |
| --------------------- | -------------- | --------- | ---------- |
| Which processes are captured | CLI orchestrator + FastAPI backend + Streamlit UI | A failure anywhere in the stack needs its logs to debug | y |
| Error notification content | Friendly pt-BR message that includes the log file path | The user needs to know what to send | y |
| Log retention | Rotating file: roll at 5 MB, keep 5 backups | Bounded disk use with enough history for a report | y |
| Log file location | `platformdirs.user_data_dir("unesp-grader")/logs/unesp-grader.log` | Cohesion with 07-persistence, which already stores DB + uploads under the same app data dir | n |
| Default log level | `INFO` for the file, tunable via the `LOG_LEVEL` env var (`DEBUG`/`INFO`/`WARNING`/`ERROR`); invalid values fall back to `INFO` | Enough context by default, with an escape hatch for deeper debugging | n |
| Capture mechanism | CLI redirects subprocess stdout/stderr into the log file | Single writer avoids concurrent-file corruption; processes already write to stdout/stderr | n |
| UI path resolution | UI resolves the log path locally (not via the API) | The API may be the thing that is down when the UI must show the path | n |

**Open questions:** none — all resolved or logged above.

---

## User Stories

### P1: Local Rotating Log File ⭐ MVP

**User Story**: As a user, I want the application to keep its logs in a local file so that I can send them when something goes wrong.

**Why P1**: Without a persisted log there is nothing to attach to a bug report; this is the core of the feature.

**Acceptance Criteria**:

1. The system SHALL write application log records to a rotating file at `<user_data_dir("unesp-grader")>/logs/unesp-grader.log`, rotating at 5 MB and retaining 5 backup files. <!-- ubiquitous -->
2. WHEN the application is launched via the CLI, THEN the system SHALL capture log output from the CLI orchestrator, the FastAPI backend, and the Streamlit UI into the same log file. <!-- event-driven -->
3. The system SHALL never write a raw credential value (gateway API key or Cloudflare authorization token) to the log file. <!-- ubiquitous -->
4. The system SHALL set the log file level from the `LOG_LEVEL` environment variable, defaulting to `INFO` when it is unset or invalid. <!-- ubiquitous -->

**Independent Test**: Launch via the CLI, exercise a grading flow and a forced error, then open the log file and observe interleaved CLI/API/UI lines; verify the file stays within 5 MB and no more than 5 backups exist, and that no credential value appears.

---

### P1: Error Notification with Log Path ⭐ MVP

**User Story**: As a user, I want a friendly message when something fails so that I understand what happened and where to find the diagnostics.

**Why P1**: A raw traceback or a silent failure leaves the user unable to report the problem; the notification is the user-facing half of the feature.

**Acceptance Criteria**:

1. WHEN an unexpected error occurs in the UI, THEN the system SHALL display a user-friendly pt-BR message that includes the log file path, and SHALL NOT display a traceback. <!-- event-driven -->
2. WHEN the backend fails to become healthy or the UI port is already in use, THEN the CLI SHALL print a user-friendly pt-BR message that includes the log file path and exit with a non-zero status. <!-- event-driven -->

**Independent Test**: Induce an unexpected UI error (e.g. API unreachable) and a backend-startup failure, and confirm each surfaces a pt-BR message naming the log path with no traceback, and that the CLI exits non-zero on startup failure.

---

## Edge Cases

- IF the log directory is not writable, THEN the system SHALL fall back to console output and continue running without crashing. <!-- unwanted-behavior -->
- WHEN the log file does not yet exist, THEN the system SHALL create it on first write. <!-- event-driven -->
- WHEN the log file exceeds 5 MB and 5 backups already exist, THEN the system SHALL delete the oldest backup. <!-- event-driven -->

---

## Requirement Traceability

| Requirement ID | Story | Phase | Status |
| -------------- | ----- | ----- | ------ |
| LOG-01 | P1: Local Rotating Log File | Execute | Verified |
| LOG-02 | P1: Local Rotating Log File | Execute | Verified |
| LOG-03 | P1: Local Rotating Log File | Execute | Verified |
| LOG-04 | P1: Error Notification with Log Path | Execute | Verified |
| LOG-05 | P1: Error Notification with Log Path | Execute | Verified |
| LOG-06 | Edge case: unwritable log dir | Execute | Verified |
| LOG-07 | Edge case: missing log file | Execute | Verified |
| LOG-08 | Edge case: rotation overflow | Execute | Verified |
| LOG-09 | P1: Local Rotating Log File | Execute | Verified |

**Coverage:** 9 total, 9 mapped to tasks, 0 unmapped

---

## Success Criteria

- [ ] After a grading session, the log file under the app data directory contains interleaved CLI, API, and UI output and respects the 5 MB / 5-backup rotation bounds.
- [ ] An induced UI error and an induced startup failure each produce a pt-BR message naming the log path, with no traceback surfaced.
- [ ] No raw API key or Cloudflare authorization token appears in the log after a full session.
- [ ] Setting `LOG_LEVEL=DEBUG` in `.env` produces `DEBUG` records in the log file, and leaving it unset produces `INFO`.
