# Text-Statement Subitem Detection Validation

**Date**: 2026-12-06
**Spec**: `.specs/features/13-text-subitems/spec.md`
**Diff range**: `379dbd8..34c67b0` (`311ae90^..HEAD`; 8 files: `src/pipeline/questions.py`, `src/api/schemas.py`, `src/api/routes.py`, `src/ui/api_client.py`, `src/ui/app.py`, and 3 test files)
**Verifier**: independent sub-agent (author ≠ verifier)

**Result**: PASS ✅

---

## Task Completion

| Task | Status | Notes |
| ---- | ------ | ----- |
| T1 | ✅ Done | `311ae90` — `detect_questions_from_text` + 4 unit tests |
| T2 | ✅ Done | `bac612c` — `DetectQuestionsRequest` |
| T3 | ✅ Done | `e6b4404` — `POST /detect-questions` + 3 integration tests |
| T4 | ✅ Done | `e3be058` — `ApiClient.detect_questions` + 2 unit tests |
| T5 | ✅ Done | `273daa7` — checklist generalized to `(questions, key_prefix)` |
| T6 | ✅ Done | `22028a3` — typed-mode detection/wiring + `STATE_TEXT_QUESTIONS` |
| T7 | ✅ Done | unit suite green on independent re-run (part of the 518) |
| T8 | ✅ Done | integration suite green on independent re-run |
| T9 | ✅ Done | `test-all` green independently: 518 passed, ruff clean |

All functional work is committed. **Bookkeeping gap (non-blocking):** `.specs/features/13-text-subitems/` is untracked and every checkbox in `tasks.md` is still `- [ ]` (29 unchecked) — the implementers did not update task state. The Verifier is read-only over `src/`/`tests/` and may only write `validation.md` + the `spec.md` traceability rows, so this is reported rather than fixed. It does not affect the code or AC outcomes.

---

## Spec-Anchored Acceptance Criteria

### P1: Detect subitems in a typed statement

| Criterion (WHEN X THEN Y) | Spec-defined outcome | `file:line` + assertion | Result |
| ------------------------- | -------------------- | ----------------------- | ------ |
| TXT-01 · WHEN the typed statement contains enumerations THEN split it into one detected question per enumeration, using the same grammar | numeric `1.`/`1)`, alpha `a)`/`a.`, alphanum `1a`, roman `I.`, and `Questão N`/`Resolução N` headers, labels per grammar | `tests/test_questions.py:173` — `assert [question.label for question in questions] == ["1", "2"]`; `tests/test_questions.py:182` — `== ["1a", "1b"]`; `tests/test_api_routes_detect_questions.py:35` — `== ["1a", "1b"]`. Alpha/alphanum/roman grammar is inherited via the direct delegation and covered at `tests/test_questions.py:124` — `== ["1", "1a", "a", "I"]` (also re-confirmed through `detect_questions_from_text` at runtime: numeric `["1","2"]`, alpha `["a","b"]`, alphanum `["1a","1b"]`, roman `["I","II"]`, `Resolução 2` → `["2a"]`) | ✅ PASS |
| TXT-02 · WHEN the typed statement contains no enumeration THEN treat it as a single question labeled `1` | exactly one question with `label == "1"` | Backend half: `tests/test_questions.py:192` — `assert questions[0].label == ""` (one unlabeled question). UI relabel: `src/ui/app.py:306` — `if len(questions) == 1 and questions[0].label == "":` then `src/ui/app.py:309` — `DetectedQuestion(label="1", ...)` | ✅ PASS (UI relabel inspection-verified; no render-test harness per the Test Coverage Matrix) |
| TXT-03 · WHEN detection yields questions THEN render a checklist with one checkbox per question, all checked by default, selecting which to grade | one `st.checkbox(..., value=True)` per question with an index-safe key; selection drives the evaluation request | `src/ui/app.py:337` — `for index, question in enumerate(questions):`; `src/ui/app.py:341` — `value=True`; `src/ui/app.py:342` — `key=f"{key_prefix}_{index}"`; selection feeds `src/ui/app.py:404` — `confirmed = _confirmed_questions()` and `src/ui/app.py:476-484` — one `ConfirmedQuestion` per confirmed item | ✅ PASS (inspection-verified; UI layer has no render-test harness) |
| TXT-04 · WHEN the typed statement is empty or whitespace-only THEN confirm no questions and show the existing warning | `STATE_CONFIRMED == []` and the exact string `"Digite o enunciado para continuar."` | `src/ui/app.py:209-212` — `st.session_state[STATE_CONFIRMED] = []` + `st.warning("Digite o enunciado para continuar.")`; backend whitespace → no questions at `tests/test_questions.py:198-199` — `assert detect_questions_from_text("   \n\t\n  ") == []` | ✅ PASS (warning/clear inspection-verified; backend half asserted) |
| TXT-05 · typed detection SHALL reuse backend deterministic detection with no AI call and no OCR | route delegates to `detect_questions_from_text`, returns `list[Question]`, touches no gateway/OCR | `src/api/routes.py:192-195` — `@router.post("/detect-questions", response_model=list[Question])` → `return detect_questions_from_text(payload.text)`; `tests/test_api_routes_detect_questions.py:34-35` — `assert response.status_code == 200` + label list; `tests/test_ui_api_client.py:448-449` — `assert seen[0].url.path == "/api/v1/detect-questions"` + `json.loads(seen[0].read()) == {"text": ...}` | ✅ PASS (the "no AI/OCR" negative invariant is inspection-verified: the route body calls only the pipeline helper) |

**Status**: ✅ All 5 ACs covered (backend/client outcomes asserted in tests, UI outcomes inspection-verified per the matrix) | 0 spec-precision gaps

---

## Discrimination Sensor

Sensor run in an isolated git worktree at `/tmp/opencode/text-subitems-sensor` (added from `HEAD`, mutated, tested, force-removed). `git status --porcelain` was captured before and after: both `?? .specs/features/13-text-subitems/` — the real tree was untouched.

| Mutation | File:line | Description | Killed? |
| -------- | --------- | ----------- | ------- |
| 1 | `src/pipeline/questions.py:306` | Dropped the whitespace-only line filter (`if line.strip()` removed) so blank input yields a question | ✅ Killed — `tests/test_questions.py:196` `test_detect_questions_from_text_empty_and_whitespace_return_empty` failed: `Question(label='', texto='   \n\t\n  ') != []` |
| 2 | `src/api/routes.py:195` | Truncated the route result to the first question (`detect_questions_from_text(...)[:1]`) | ✅ Killed — `tests/test_api_routes_detect_questions.py:35` failed: `['1a'] == ['1a', '1b']` |
| 3 | `src/ui/api_client.py:144` | Sent the wrong JSON key (`{"content": text}` instead of `{"text": text}`) | ✅ Killed — `tests/test_ui_api_client.py:449` failed: `{'content': ...} == {'text': ...}` |

**Sensor depth**: lightweight (3 behavior-level mutations on the highest-risk new code: the helper's whitespace/delegation path, the route, and the client wire shape)
**Result**: 3/3 killed — PASS ✅

---

## Code Quality

| Principle | Status |
| --------- | ------ |
| Minimum code | ✅ — helper is 12 lines, schema one field, route 6 lines, client 3 lines |
| Surgical changes | ✅ — no unrelated edits; `_render_question_checklist` refactor is required by the feature |
| No scope creep | ✅ — no AI detection, no editable checklist, no file/embedded behavior change (matches Out of Scope) |
| Matches patterns | ✅ — index-based keys mirror the defensive `isinstance` session-state style; delegation mirrors file/embedded detection |
| Would a senior engineer approve? | ✅ — clear cache + `ApiError` fallback, labels/relabel split documented in the design |
| Tests map to acceptance criteria and are non-shallow | ✅ — exact label lists, exact request body, 200/400 status assertions |
| Spec-anchored outcome check (asserted values match spec) | ✅ — labels, wire body, and warning string target the spec-defined values |
| Per-layer Coverage Expectation met (domain 1:1 ACs; routes happy+edge+error) | ✅ — pipeline units cover split/fallback/empty; route covers happy (enumerated), edge (plain), error (missing body) |
| Every test in scope maps to a spec AC, listed edge case, or Done-when | ✅ — 9 new tests all map; minor note: three docstrings cite the wrong AC id (`tests/test_questions.py:186` says TXT-01 for a TXT-02 case; `tests/test_questions.py:197` says TXT-05 for a TXT-04 case; `tests/test_api_routes_detect_questions.py:39` says TXT-05 for a TXT-02 case) — the tests themselves are correct |
| Documented guidelines followed: `AGENTS.md` (explicit `unittest.mock`-free `httpx.MockTransport` style, pt-BR user strings, `@pytest.mark.integration`) | ✅ |

**Inspection-only notes (non-blocking, not spec-defined):**

1. `_detect_text_questions` caches `(text, questions)` and is not cleared by `_on_statement_mode_change` (`src/ui/app.py:274-281`). Harmless for identical text (deterministic), but an `ApiError` fallback would stay cached if the server later recovers while the text is unchanged.
2. Index-based checkbox keys (`src/ui/app.py:342`) mean an unchecked box can persist when the typed text changes and the index is reused. "All checked by default" holds on first render; the re-typed case is not specified.

No ❌ rows.

---

## Edge Cases

- [x] **No enumeration → one question labeled `1`**: backend returns a single unlabeled question (`tests/test_questions.py:192`), the typed UI relabels it to `"1"` (`src/ui/app.py:306-310`, inspection).
- [x] **Empty/whitespace-only → warning + no questions**: `tests/test_questions.py:198-199` asserts `== []`; `src/ui/app.py:209-212` clears `STATE_CONFIRMED` and shows `"Digite o enunciado para continuar."`.
- [x] **Shared source line between `Questão N` and sub-items → captured as shared `enunciado`**: existing grammar test `tests/test_questions.py:331-347` asserts both subitems share the source text; the new helper delegates directly, and a runtime check through `detect_questions_from_text` returned `1a`/`1b` each with `enunciado == "Analise a imagem e leia o excerto.\n(Mary Beard. ...)"`. Note: no `from_text`-specific automated enunciado test (coverage inherited via delegation).

---

## Test Execution

- **Command**: `.venv/bin/python -m pytest -q && .venv/bin/ruff check . && .venv/bin/ruff format --check .`
- **Result**: 518 passed, 0 failed, 0 skipped (pytest: `518 passed in 5.68s`); `ruff check .` → "All checks passed!"; `ruff format --check .` → "64 files already formatted"
- **Tests authored (sum across dev tasks)**: 9 — T1: 4 pipeline unit, T3: 3 integration, T4: 2 client unit
- **Tests executed**: 518 — equals authored (509 baseline + 9)
- **Test count before feature**: 509 (verified in a detached worktree at `379dbd8` via `pytest --collect-only -q`: `509 tests collected`)
- **Test count after feature**: 518
- **Delta**: +9 new tests
- **Skipped tests**: none
- **Failures**: none

Reconciliation: executed 518 == authored 509 + 9. No tests deleted or weakened.

---

## Fix Plans (if issues found)

None blocking. The two non-blocking bookkeeping items (untracked spec dir / unchecked `tasks.md` boxes; three off-by-one AC ids in test docstrings) can be cleaned up by an implementer but do not change behavior or coverage.

---

## Requirement Traceability Update

| Requirement | Previous Status | New Status |
| ----------- | --------------- | ---------- |
| TXT-01 | Pending | ✅ Verified |
| TXT-02 | Pending | ✅ Verified |
| TXT-03 | Pending | ✅ Verified |
| TXT-04 | Pending | ✅ Verified |
| TXT-05 | Pending | ✅ Verified |

---

## Summary

**Overall**: ✅ Ready (PASS)

**Spec-anchored check**: 5/5 ACs matched the spec-defined outcome | 0 spec-precision gaps
**Sensor**: 3/3 mutations killed
**Test execution**: 518 passed, 0 failed, 0 skipped; executed (518) == authored (509 + 9)

**What works**: typed text is split by the same deterministic enumeration grammar as OCR'd text (headers → `1a`/`1b`, numeric → `1`/`2`, alpha/alphanum/roman all verified); the loopback `/detect-questions` route is pure; the client posts `{"text": ...}` and parses the wire shape; the typed checklist is index-keyed, default-checked, and drives the evaluation request; empty input keeps the existing warning; a single unlabeled result is relabeled to `1`; `ApiError` falls back to the legacy single question.

**Issues found**: none functional. Non-blocking: (1) `tasks.md` boxes are unchecked and the feature dir is untracked — bookkeeping only; (2) three test docstrings cite the wrong AC id; (3) minor cache/checkbox-key behaviors outside the spec.

**Next steps**: commit the spec/validation docs and tick `tasks.md`; optionally correct the three docstring AC ids. No re-verification required.
