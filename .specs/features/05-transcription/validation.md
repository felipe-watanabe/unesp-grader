# 05-transcription Validation

**Date**: 2026-12-03
**Spec**: `.specs/features/05-transcription/spec.md`
**Diff range**: `080e714..HEAD`
**Verifier**: independent sub-agent (author ≠ verifier)

---

## Task Completion

| Task | Status | Notes |
| ---- | ------ | ----- |
| T1  | ✅ Done | `TranscriptionLine` / `Transcription` models + 4 tests |
| T2  | ✅ Done | pt-BR `SYSTEM_PROMPT` + 3 markers + 6 tests |
| T3  | ✅ Done | `resolve_ocr_model` + `TranscriptionConfigError` + 4 tests |
| T4  | ✅ Done | `Question` + `parse_enumeration` + 10 tests |
| T5  | ✅ Done | `detect_questions` + 6 tests |
| T6  | ✅ Done | `match_sections` + 5 tests |
| T7  | ✅ Done | `build_messages` + 4 tests |
| T8  | ✅ Done | `compute_total_linhas_validas` + helpers + 8 tests |
| T9  | ✅ Done | `transcribe` orchestration + 5 tests |
| T10 | ✅ Done | unit suite green, 52 authored collected |
| T11 | ✅ Done | full suite + lint green, counts reconciled |

All 11 tasks show `- [x]` in `tasks.md`; no blocked/partial tasks.

---

## Spec-Anchored Acceptance Criteria

**Status**: ✅ All 10 ACs have evidence; 9 match the spec-defined outcome exactly; 1 spec-precision gap flagged (TRSC-01 label format).

| Criterion (WHEN X THEN Y) | Spec-defined outcome | `file:line` + assertion | Result |
| --- | --- | --- | --- |
| TRSC-01 — one or more page images → line-by-line, physical lines, line index label | each line labeled with its index (`[L01]`, `[L02]`, …) | `src/pipeline/transcriber.py:141-174` (`transcribe`); `tests/test_transcriber.py:298` - `assert [line.numero for line in result.linhas] == [1, 2, 3]` (continuous 1-based index); `tests/test_transcriber.py:98-102` - `assert "[L01]" in SYSTEM_PROMPT` | ⚠️ Spec-precision gap (see below) |
| TRSC-02 — preserve spelling/accentuation/punctuation/capitalization/hyphenation verbatim | no auto-correction; passthrough | `tests/test_transcriber.py:338-357` - `assert [line.texto ...] == ["resposta erada com errro", ...]` (verbatim); `tests/test_transcriber.py:105-111` - prompt mandates the 5 aspects; `tests/test_questions.py:145-155` - detection preserves verbatim | ✅ PASS |
| TRSC-03 — crossed-out word → `[RASURA]` | `[RASURA]` marker | `tests/test_transcriber.py:134-141` - `assert RASURA_MARKER == "[RASURA]"` and in prompt; `src/pipeline/transcriber.py:14` | ✅ PASS |
| TRSC-04 — illegible word → `[ILEGÍVEL]` | `[ILEGÍVEL]` marker | `tests/test_transcriber.py:134-141` - `assert ILEGIVEL_MARKER == "[ILEGÍVEL]"` and in prompt; `src/pipeline/transcriber.py:15` | ✅ PASS |
| TRSC-05 — structured JSON `linhas` / `total_linhas_validas` / `observacoes_visuais` | `linhas: [{numero:int, texto:str}]`, total excluding blank/fully-crossed/fully-illegible | `tests/test_transcriber.py:39-49` (3 fields + default); `:52-66` (`model_validate_json` round-trip); `:324-335` - model total 99 overridden → `assert result.total_linhas_validas == 1`; `src/pipeline/transcriber.py:130-138` | ✅ PASS |
| TRSC-06 — OCR model from `OCR_MODEL`, fallback chain | `OCR_MODEL` wins, else first fallback, else raise | `tests/test_transcriber.py:144-170` (return / fallback / skip-blank / raise); `src/pipeline/transcriber.py:75-94` | ✅ PASS |
| TRSC-07 — detect question boundaries → list of `{label, texto}` | labeled questions with verbatim text | `tests/test_questions.py:77-92` (`["1","2","3"]`); `:95-108` (multi-line body); `:131-142` (single unlabeled); `src/pipeline/questions.py:50-82` | ✅ PASS |
| TRSC-08 — recognize numeric/alphanumeric/alphabetic/roman | `1.`→`1`, `1a`→`1a`, `a)`/`a.`→`a`, `I.`→`I`; AD-006 adds `1)`→`1` | `tests/test_questions.py:31-74` (`1.`, `1a`, `1b`, `a)`, `b)`, `I.`, `II.`, `1)`, `a.`, non-enum→`None`); `src/pipeline/questions.py:19-47` | ✅ PASS |
| TRSC-09 — match response/answer-key sections to questions by label | dict `label → section text` incl. label line + body, order-independent | `tests/test_questions.py:165-250` (`1)`/`2)` mapping, multi-line, out-of-order, absent section, `1a`/`1b`); `src/pipeline/questions.py:85-114` | ✅ PASS |
| TRSC-10 — embedded figure/drawing → `[FIGURA]` marker | `[FIGURA]` at drawing location | `tests/test_transcriber.py:124-131` (prompt); `:134-141` - `assert FIGURA_MARKER == "[FIGURA]"`; `:338-357` - `"[FIGURA] gráfico da função"` passthrough; `src/pipeline/transcriber.py:16` | ✅ PASS |

### Spec-precision gap — TRSC-01 `[L01]` label format

The spec AC-1 literally specifies the line-index label format as `[L01]`, `[L02]`, …. The implementation instead makes `numero: int` (1-based) the authoritative index and uses `[L01]` only as a prompt-level enumeration mechanism; `texto` explicitly strips the label (`src/pipeline/transcriber.py:48-49`). Tests assert `numero` (int) in the output (`tests/test_transcriber.py:293,320`) and `[L01]`/`[L02]` only *inside* the prompt (`tests/test_transcriber.py:98-102`) — no test asserts the `[L01]` label appears in the transcription output.

This is a deliberate design choice logged as open decision #9 in `tasks.md` ("`[L01]` label vs `numero`") but left as `Confirm` — i.e. **surfaced, not resolved** (unlike #3/#4 which got AD-006). Functionally `numero: int` satisfies "line index" and is the more robust schema; the gap is that the spec's *literal label format* was neither confirmed nor reconciled with an AD.

**Recommendation**: confirm open decision #9 with the user — either (a) accept `numero: int` as the label and update `spec.md` AC-1 wording (record as an AD), or (b) require the `[L01]` string in `texto` and change the schema/normalization. Not a code defect; a spec-schema reconciliation item.

---

## Discrimination Sensor

Method: isolated git worktree at `/tmp/opencode/scratch-05` (`git worktree add ... HEAD`); each fault injected into the scratch copy of `src/pipeline/*.py`, targeted tests run, then the scratch restored and diffed against the real tree. `git status --porcelain` on the real tree was clean before and after (empty both times).

| Mutation | File:line | Description | Killed? |
| --- | --- | --- | --- |
| M1 | `src/pipeline/questions.py:21` | `parse_enumeration` misses `1)` (numeric pattern `^\d+[.)]` → `^\d+[.]`) | ✅ Killed (5 failed) |
| M2 | `src/pipeline/questions.py:19-24` | alphanumeric matched after numeric → `1a`→`1` (broad `^\d+` first) | ✅ Killed (4 failed) |
| M3 | `src/pipeline/questions.py:67-70` | `detect_questions` fails to reset line buffer between questions (the just-fixed bug) | ✅ Killed (4 failed) |
| M4 | `src/pipeline/questions.py:105-107` | `match_sections` drops the label line (`current_lines = []`) | ✅ Killed (5 failed) |
| M5 | `src/pipeline/questions.py:85-114` | `match_sections` becomes order-sensitive (keyed by position) | ✅ Killed (1 failed) |
| M6 | `src/pipeline/transcriber.py:130-138` | `compute_total_linhas_validas` counts fully-rasurada lines as valid | ✅ Killed (3 failed) |
| M7 | `src/pipeline/transcriber.py:166` | `transcribe` renumbers page 2 from 1 (`numero=line.numero`) | ✅ Killed (1 failed) |
| M8 | `src/pipeline/transcriber.py:172` | `transcribe` trusts the model's `total_linhas_validas` | ✅ Killed (1 failed) |
| M9 | `src/pipeline/transcriber.py:104-109` | `build_messages` drops the image part (`content: []`) | ✅ Killed (3 failed) |

**Sensor depth**: lightweight (9 behavior-level faults across both modules, including the recently-fixed buffer-reset bug and both orchestration risks).
**Result**: 9/9 killed — PASS ✅

Isolation verified: after the run, `src/pipeline/questions.py` and `src/pipeline/transcriber.py` in the scratch were byte-identical to the real tree, the worktree was removed, and `git status --porcelain` returned empty.

---

## Edge Cases

- [x] Blank line excluded from `total_linhas_validas` — `tests/test_transcriber.py:219-221` (`""`, whitespace → 0).
- [x] No legible text → empty `linhas` + `total_linhas_validas == 0` — `tests/test_transcriber.py:249-251` (`compute_total([]) == 0`) and `tests/test_questions.py:158-162` (empty transcription → `[]`).
- [x] Multi-page → transcribe in order, continuous numbering across pages — `tests/test_transcriber.py:298-321` (`[1,2,3]`, page order preserved).
- [x] No recognizable enumeration → single unlabeled question — `tests/test_questions.py:131-142` (`label == ""`, whole joined text).

---

## Test Execution

- **Command**: `uv run pytest -q && uv run ruff check . && uv run ruff format --check .`
- **Result**: 161 passed, 0 failed, 0 skipped (`161 passed in 3.14s`); `ruff check` → "All checks passed!"; `ruff format --check` → "27 files already formatted".
- **Tests authored (sum across dev tasks)**: 52 (T1 4 + T2 6 + T3 4 + T4 10 + T5 6 + T6 5 + T7 4 + T8 8 + T9 5).
- **Transcription tests**: `tests/test_transcriber.py` = 31, `tests/test_questions.py` = 21 → 52, matching authored.
- **Repo total**: 161 (109 pre-feature + 52 new; `pytest --collect-only -q` → "161 tests collected").
- **Delta**: +52 new tests.
- **Skipped tests**: none.
- **Failures**: none.

---

## Code Quality

| Principle | Status |
| --- | --- |
| Minimum code | ✅ (two modules, no speculative abstraction) |
| Surgical changes | ✅ (diff surface = `src/pipeline/*` + tests + spec docs only) |
| No scope creep | ✅ (document-type-agnostic `transcribe` per AD-004; no essay grading) |
| Matches patterns | ✅ (Pydantic v2 models, gateway `response_model` pattern) |
| Spec-anchored outcome check | ⚠️ 1 flag (TRSC-01 `[L01]` format — see gap) |
| Per-layer Coverage Expectation met | ✅ (schema/prompt/resolver/enumeration/detection/matching/messages/total/orchestration each mapped) |
| Every test maps to a spec requirement | ✅ (no unclaimed tests; all 52 trace to ACs/edges/Done-when) |
| Documented guidelines followed | ✅ `AGENTS.md` (pt-BR prompt, English code/tests; loopback unaffected) |

---

## Requirement Traceability Update

| Requirement | Story | Status |
| --- | --- | --- |
| TRSC-01 | P1: Verbatim line-by-line | ⚠️ Verified (spec-precision gap: `[L01]` label format) |
| TRSC-02 | P1: Verbatim line-by-line | ✅ Verified |
| TRSC-03 | P1: Verbatim line-by-line | ✅ Verified |
| TRSC-04 | P1: Verbatim line-by-line | ✅ Verified |
| TRSC-05 | P1: Verbatim line-by-line | ✅ Verified |
| TRSC-06 | P2: Configurable model | ✅ Verified |
| TRSC-07 | P1: Question detection | ✅ Verified |
| TRSC-08 | P1: Question detection | ✅ Verified |
| TRSC-09 | P1: Question detection | ✅ Verified |
| TRSC-10 | P1: Figure marking | ✅ Verified |

---

## Summary

**Overall**: ✅ PASS (1 spec-precision gap flagged)

**Result**: PASS

**Spec-anchored check**: 9/10 ACs matched spec outcome exactly; 1 spec-precision gap flagged (TRSC-01 `[L01]` label format — open decision #9).
**Sensor**: 9/9 mutations killed.
**Test execution**: 161 passed, 0 failed, 0 skipped; executed = authored (52 transcription tests).

**What works**: verbatim passthrough; local `total_linhas_validas` overriding the model; continuous renumbering across pages; exact markers `[RASURA]`/`[ILEGÍVEL]`/`[FIGURA]`; AD-006 enumeration grammar (`1.`, `1)`, `1a`, `a)`, `a.`, `I.`, `II.`); deterministic question detection; order-independent section matching; config-driven model resolution.

**Issues found**: 1 — TRSC-01's spec-literal `[L01]`/`[L02]` label format is implemented as an integer `numero` field; the deviation is surfaced (open decision #9) but unresolved. Fix = confirm with user and reconcile spec wording or schema via an AD.

**Next steps**: confirm open decision #9 (label format); no code or test changes required otherwise.
