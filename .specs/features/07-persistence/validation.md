# 07-persistence Validation

**Date**: 2026-12-03
**Spec**: `.specs/features/07-persistence/spec.md`
**Diff range**: `666aecb..HEAD`
**Verifier**: independent sub-agent (author ≠ verifier)

---

## Task Completion

| Task | Status  | Notes |
| ---- | ------- | ----- |
| T1   | ✅ Done | Repository connection lifecycle + path helpers |
| T2   | ✅ Done | Six-table schema + `user_version` migration |
| T3   | ✅ Done | `cache_key_for` pure helper |
| T4   | ✅ Done | Cache get/put (`Transcription` round-trip) |
| T5   | ✅ Done | `save_document_file` + dimension cap + sanitized name |
| T6   | ✅ Done | `save_document`/`get_document` references |
| T7   | ✅ Done | `save_questions`/`save_question_results` |
| T8   | ✅ Done | `create_session` |
| T9   | ✅ Done | `list_sessions`/`get_session` |
| T10  | ✅ Done | unit suite green |
| T11  | ✅ Done | integration suite green |
| T12  | ✅ Done | full suite + lint green |
| Fix  | ✅ Done | `eb0e851` — reordered-results linkage assertion + `get_data_dir()` resolution assertion (test-only) |

---

## Spec-Anchored Acceptance Criteria

| Criterion (WHEN X THEN Y) | Spec-defined outcome | `file:line` + assertion | Result |
| ------------------------- | -------------------- | ----------------------- | ------ |
| PERS-01: DB at `user_data_dir("unesp-grader")/unesp_grader.db`, `journal_mode=WAL` | data dir resolves to `platformdirs.user_data_dir("unesp-grader")`; DB/upload paths composed under it; WAL pragma reports `wal` | `tests/test_repository.py:46` - `get_data_dir() == Path(platformdirs.user_data_dir("unesp-grader"))`; `tests/test_repository.py:47` - `get_db_path() == get_data_dir()/"unesp_grader.db"`; `tests/test_repository.py:71` - `str(row[0]).lower() == "wal"` | ✅ PASS |
| PERS-02: check cache keyed by SHA-256 + `OCR_MODEL` + preprocessor version before OCR | key joins all three components deterministically; miss returns `None` (no OCR) | `tests/test_cache_key.py:42` - `key == f"{sha}:{model}:{version}"`; `tests/test_repository.py:176` - `get_cached_transcription("missing") is None` | ✅ PASS |
| PERS-03: cached transcription returned without re-invoking OCR | `Transcription` round-trips all fields; overwrite returns latest | `tests/test_repository.py:165` - `cached == transcription`; `tests/test_repository.py:167-170` - field values; `tests/test_repository.py:192` - `cached == second` | ✅ PASS |
| PERS-04: persist docs under `uploads`, store only references/checksums | bytes on disk equal input; SHA-256 == `hashlib`; DB has no bytes column; files ordered by position | `tests/test_storage.py:47` - `sha256 == hashlib.sha256(data).hexdigest()`; `tests/test_storage.py:56` - round-trip; `tests/test_repository.py:301-313` - no `blob`/`bytes` column; `tests/test_repository.py:242` - `[0, 1]` | ✅ PASS |
| PERS-05: answer key persisted under uploads + reference recorded with evaluation | session row stores `answer_key_document_id`; `NULL` when absent | `tests/test_repository.py:660-662` - `int(row[2]) == answer_key_doc`; `tests/test_repository.py:694` - `row[0] is None` | ✅ PASS |
| PERS-06: store detected questions (labels, text, matched response/answer-key sections) | label/text/position persisted in order; missing answer-key section is `NULL` | `tests/test_repository.py:398-402` - `[0,1]`, `["1","2"]`, `["Questão um","Questão dois"]`; `tests/test_repository.py:435` - `("2","",None)` | ✅ PASS |
| PERS-07: store each result (score, partial credit, rationale, reference-answer flag) | result linked to question **by label** even when reordered; `steps_json` preserves partial credit + rationale; `key_source` is `uploaded`/`ai_derived` | `tests/test_repository.py:454` - results reordered `[_result("2", score=0.5), _result("1", score=1.5)]`; `tests/test_repository.py:472-481` - `question_id == question_ids["1"]` with `score == 1.5` and `question_id == question_ids["2"]` with `score == 0.5`; `tests/test_repository.py:507-510` - `maximum_points`/`awarded_points`/`rationale`; `tests/test_repository.py:536-537` - `ai_derived`/`NULL`; `tests/test_repository.py:563-564` - `uploaded`/`"42"` | ✅ PASS |
| PERS-08: record + check `schema_version`, migrate non-destructively | fresh DB sets `user_version == SCHEMA_VERSION`; six tables exist; reopen idempotent; newer version refused | `tests/test_repository.py:98` - `_read_user_version == SCHEMA_VERSION`; `tests/test_repository.py:120` - six table names; `tests/test_repository.py:132` - unchanged; `tests/test_repository.py:142-143` - `pytest.raises(SchemaVersionError)` | ✅ PASS |
| PERS-09: list + retrieve past sessions | newest-first with summed `total_score`; empty list; full record reconstructed; unknown id → `None` | `tests/test_repository.py:818` - `[second, first]`; `tests/test_repository.py:820-821` - `total_score == 3.0/2.0`; `tests/test_repository.py:827` - `== []`; `tests/test_repository.py:848-864` - deserialized `Transcription`/`steps`/`key_source`; `tests/test_repository.py:885` - `None` | ✅ PASS |

**Status**: ✅ All 9 ACs covered with value-level assertions that match the spec-defined outcome; no gaps.

---

## Discrimination Sensor

Sensor run in an isolated git worktree (`/tmp/opencode/scratch-07`), mutated there only, tests run with the real venv python against the mutated worktree (`PYTHONPATH` → worktree), reset by copying the pristine real-tree files after each mutation. Worktree removed; real tree `git status --porcelain` confirmed clean before and after (no `src/` or `tests/` file touched).

| Mutation | File:line | Description | Killed? |
| -------- | --------- | ----------- | ------- |
| 1 | `src/db/repository.py:118` | `_migrate` never writes `PRAGMA user_version` | ✅ Killed |
| 2 | `src/db/repository.py:108` | `_migrate` no longer refuses downgrade (`version > SCHEMA_VERSION`) | ✅ Killed |
| 3 | `src/db/cache_key.py:21` | `cache_key_for` reverses field order | ✅ Killed |
| 4 | `src/db/repository.py:254` | `get_cached_transcription` returns raw JSON string (wrong type) | ✅ Killed |
| 5 | `src/db/storage.py:67` | `save_document_file` writes under `original_filename` (path traversal) | ✅ Killed |
| 6 | `src/db/storage.py:59` | `save_document_file` skips the dimension cap | ✅ Killed |
| 7 | `src/db/repository.py:365` | `save_questions` maps sections via a fixed wrong label | ✅ Killed |
| 8 | `src/db/repository.py:392` | `save_question_results` links by list position instead of label | ✅ Killed (was ❌ prior to `eb0e851`) |
| 9 | `src/db/repository.py:474` | `create_session` drops the answer-key doc ref | ✅ Killed |
| 10 | `src/db/repository.py:513` | `list_sessions` orders oldest-first | ✅ Killed |
| 11 | `src/db/repository.py:596` | `get_session` fails to reconstruct `steps` (`steps=[]`) | ✅ Killed |

**Sensor depth**: P0-full (data-integrity persistence path, ≥5 mutations)
**Result**: 11/11 killed — ✅ PASS

Mutant 8 (position-based result→question linkage) is now killed by the reordered-results case added in `eb0e851`.

---

## Edge Cases

- [x] Uploads directory created on first use — `tests/test_storage.py:35` (`uploads_dir.is_dir()`).
- [x] Data dir `0700` / DB `0600` on POSIX — `tests/test_repository.py:87-88` (`S_IMODE(...) == 0o700` / `0o600`).
- [x] Hostile filename → server-generated digest name + sanitized display metadata — `tests/test_storage.py:87-89` (`stored_path.name == f"{sha256}.bin"`, `original_filename == "passwd"`).
- [x] Dimension cap rejected before any write — `tests/test_storage.py:63-67` (`pytest.raises(DocumentTooLargeError)`, `not uploads_dir.exists()`).
- [x] No confirmed questions → documents + transcription persist, zero result rows — `tests/test_repository.py:754-755` (`question_count == 0`, `result_count == 0`).

---

## Code Quality

| Principle | Status |
| --------- | ------ |
| Minimum code (no speculative features) | ✅ |
| Surgical changes (diff scoped to `src/db/*` + 3 test files) | ✅ |
| No scope creep | ✅ |
| Matches existing patterns/style | ✅ |
| Parameterized SQL only (no string-concatenated user text) | ✅ |
| Spec-anchored outcome check (asserted values match spec) | ✅ |
| Per-layer Coverage Expectation met (domain 1:1 ACs; happy+edge+error paths) | ✅ |
| Every test maps to a spec AC / edge case / done-when (no unclaimed tests) | ✅ |
| Documented guidelines followed: `AGENTS.md` (pytest+mypy+ruff, pt-BR user strings, loopback/import invariants) | ✅ |

---

## Test Execution

- **Command**: `uv run pytest -q && uv run ruff check . && uv run ruff format --check .`
- **Result**: 260 passed, 0 failed, 0 skipped (`ruff check` and `ruff format --check` clean)
- **Unit** (`-m "not integration"`): 221 passed, 39 deselected
- **Integration** (`-m integration`): 39 passed, 221 deselected
- **Tests authored for this feature (tasks.md)**: 44 (5 unit + 39 integration)
- **Tests present**: `test_cache_key.py` 5 + `test_repository.py` 33 + `test_storage.py` 6 = 44 ✅ (executed == authored)
- **Test count before feature**: 216
- **Test count after feature**: 260
- **Delta**: +44
- **Skipped tests**: 0 (POSIX permission test ran on Linux)
- **Failures**: 0

---

## Summary

**Overall**: ✅ Ready

**Spec-anchored check**: 9/9 ACs matched spec outcome (no spec-precision gaps)
**Sensor**: 11/11 mutations killed
**Test execution**: 260 passed (0 skipped); executed == authored (44)

**What works**: all nine acceptance criteria and all five edge cases are implemented and covered with value-level assertions; the repository, storage, and cache-key layers behave per spec. WAL set, `user_version` migration + downgrade refusal, checksum-only DB, server-generated storage names with path-traversal containment, dimension-cap rejection, parameterized-SQL verbatim round-trip, label-based result→question linkage (discriminated via reordered results), newest-first history with recomputed totals, `get_data_dir()` platformdirs resolution, and `check_database_ready` are all verified.

**Issues found**: none.

**Next steps**: none — feature is done.
