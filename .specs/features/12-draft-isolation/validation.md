# Draft Isolation Validation

**Date**: 2026-12-06
**Spec**: `.specs/features/12-draft-isolation/spec.md`
**Diff range**: `940f6e5..HEAD` (15 files: `src/pipeline/transcriber.py`, `src/db/cache_key.py`, `src/api/routes.py`, `src/ui/api_client.py`, `src/ui/models.py`, `src/ui/app.py`, their tests under `tests/`, and the `.specs/features/12-draft-isolation/` docs)
**Verifier**: independent sub-agent (author ≠ verifier)

---

## Task Completion

| Task | Status  | Notes |
| ---- | ------- | ----- |
| T1   | ✅ Done | `ignore_drafts` flag + `caixa_isolada` field + conditional rule + multi-page merge |
| T2   | ✅ Done | draft flag appended to cache key; on/off keys differ |
| T3   | ✅ Done | `ignore_drafts` form field forwarded to pipeline + cache key |
| T4   | ✅ Done | `ApiClient.transcribe` sends `ignore_drafts` when set, omits when absent |
| T5   | ✅ Done | `Transcription.caixa_isolada` mirrored and parsed True/False/None |
| T6   | ✅ Done | checkbox (default on) + flag on response/embedded calls + `False` on FILE/answer-key + notice |
| T7   | ✅ Done | `test-unit` green (430 passed, 77 deselected) |
| T8   | ✅ Done | `test-full` green (77 passed, 430 deselected) |
| T9   | ✅ Done | `test-all` green (507 passed) |

All tasks complete; no blocked or partial tasks.

---

## Spec-Anchored Acceptance Criteria

### P1: Ignore out-of-box handwriting in the response transcription

| Criterion (WHEN X THEN Y) | Spec-defined outcome | `file:line` + assertion | Result |
| ------------------------- | -------------------- | ----------------------- | ------ |
| DRFT-01 · SHALL enable ignore-drafts by default for every response document | checkbox default ON | `src/ui/app.py:168` - `st.checkbox(..., value=True, ...)` | ✅ inspection-verified (UI render layer has no automated test per matrix) |
| DRFT-02 · WHEN enabled THEN instruct transcription to exclude out-of-box handwriting, retain printed + in-box | draft rule appended to system prompt; `caixa_isolada` requested | `tests/test_transcriber.py:408-410` - `assert "fora da caixa" in system_content` / `"caixa_isolada"` / `"página inteira"`; `tests/test_api_routes_transcribe.py:201-202` - `assert "caixa_isolada" in system_content` | ✅ PASS |
| DRFT-03 · WHEN disabled THEN transcribe full page verbatim (current behavior) | no rule; `caixa_isolada` stays `None` | `tests/test_transcriber.py:417-419` - `assert messages[0] == {"role":"system","content":SYSTEM_PROMPT}` + `"caixa_isolada" not in SYSTEM_PROMPT`; `tests/test_transcriber.py:505` - `assert result.caixa_isolada is None`; `tests/test_api_routes_transcribe.py:218-219` | ✅ PASS |
| DRFT-04 · SHALL NOT alter the response images; affects only transcription text | images pass through unchanged; only text filtered | `src/api/routes.py:172-175` - `save_document_file(data, ...)` stores original bytes; `src/pipeline/transcriber.py` returns only a text `Transcription` (no image I/O) | ✅ inspection-verified (negative invariant; no test assertion) |

### P1: Filter enunciado detection in embedded mode

| Criterion (WHEN X THEN Y) | Spec-defined outcome | `file:line` + assertion | Result |
| ------------------------- | -------------------- | ----------------------- | ------ |
| DRFT-05 · WHEN enunciado detected from response image (embedded) THEN apply the same ignore-drafts setting | embedded "detectar questões" call forwards the checkbox state | `src/ui/app.py:248` - `ignore_drafts=st.session_state.get(STATE_IGNORE_DRAFTS, True)` on the embedded transcribe call | ✅ inspection-verified (no render test; UI layer `none`) |

### P1: Graceful fallback when the box cannot be isolated

| Criterion (WHEN X THEN Y) | Spec-defined outcome | `file:line` + assertion | Result |
| ------------------------- | -------------------- | ----------------------- | ------ |
| DRFT-06 · IF box cannot be isolated THEN transcribe full page AND surface a notice | `caixa_isolada` False → merge; notice shown | `tests/test_transcriber.py:471` - `assert result.caixa_isolada is False`; `src/ui/app.py:184` / `src/ui/app.py:256-258` - `st.warning("Não foi possível isolar a caixa de resposta; ...")` | ✅ PASS (merge tested); notice surface inspection-verified; ⚠️ exact wording not pinned in spec |

**Status**: ✅ All 6 ACs covered (4 test-asserted, 3 inspection-verified where the UI layer has no render-test harness) | ⚠️ 1 spec-precision gap flagged (DRFT-06 notice wording)

---

## Discrimination Sensor

Sensor run in an isolated worktree at `/tmp/opencode/draft-isolation-sensor` (added from `HEAD`, mutated, tested, force-removed). `git status --porcelain` captured before and after — both empty (real tree untouched).

| Mutation | File:line | Description | Killed? |
| -------- | --------- | ----------- | ------- |
| 1 | `src/pipeline/transcriber.py:200` | `all(caixa_isolada_pages)` → `any(caixa_isolada_pages)` (merge semantics inverted) | ✅ Killed — `test_transcribe_marks_box_not_isolated_when_any_page_reports_false` failed (`assert False`, got `True`) |
| 2 | `src/db/cache_key.py:30` | swapped `"drafts"`/`"nodrafts"` literals (on/off collapse) | ✅ Killed — `test_key_contains_all_components_in_fixed_order` + `test_draft_flag_appears_in_the_key_after_the_original_components` failed |
| 3 | `src/pipeline/transcriber.py:121` | dropped the conditional `DRAFT_IGNORE_RULE` append (`system_content = SYSTEM_PROMPT` always) | ✅ Killed — `test_build_messages_includes_draft_rule_when_ignore_drafts_true` + `test_transcribe_marks_box_isolated_when_all_pages_report_true` failed |

**Sensor depth**: lightweight (3 behavior-level mutations on the highest-risk new code)
**Result**: 3/3 killed — PASS ✅

---

## Edge Cases

- [x] **No visible answer box → full-page fallback + notice** — `tests/test_transcriber.py:491` (`test_transcribe_treats_missing_page_report_as_not_isolated`, `caixa_isolada=None` → merged `False`); notice at `src/ui/app.py:184` / `256-258` (inspection).
- [x] **Changing the ignore-drafts option never returns a stale cached result** — `tests/test_cache_key.py:56-60` (`test_ignore_drafts_changes_the_key`); end-to-end `tests/test_api_routes_transcribe.py:237` (`assert fake_client.calls == 2` after toggling).
- [x] **Multi-page with a box on some pages only → per-page fallback** — `tests/test_transcriber.py:449-471` (one page `True`, one `False` → `all(...)` merges to `False`; each page already carries the per-page prompt rule via `build_messages`).

---

## Test Execution

- **Command**: `.venv/bin/python -m pytest -q && .venv/bin/ruff check . && .venv/bin/ruff format --check .`
- **Result**: **507 passed, 0 failed, 0 skipped**; `ruff check .` → "All checks passed"; `ruff format --check .` → "63 files already formatted".
- **Tests authored (sum across dev tasks)**: 507 (T9 reconciliation: 430 unit + 77 integration)
- **Tests executed**: 507 — equals authored; 0 unjustified skips.
- **Test count before feature** (collected at `940f6e5`): 490
- **Test count after feature** (collected at `HEAD`): 507
- **Delta**: +17 net new collected cases (18 test functions added, 1 renamed `test_transcription_exposes_three_fields_with_empty_default` → `test_transcription_exposes_expected_fields_with_defaults`)
- **Skipped tests**: none
- **Failures**: none

---

## Code Quality

| Principle | Status |
| --------- | ------ |
| Minimum code — no features beyond what was asked | ✅ |
| Surgical changes — every diff line traces to DRFT-01…06 | ✅ |
| No scope creep / no unrelated "improvements" | ✅ (the two `TODO` comments in `app.py` pre-date this feature) |
| Matches existing patterns/style | ✅ |
| Spec-anchored outcome check (asserted values match spec) | ✅ (DRFT-02/03/06 asserts the exact merge/rule outcomes) |
| Per-layer Coverage Expectation met (domain 1:1 ACs; routes happy+edge) | ✅ |
| Every test maps to a spec requirement / listed edge case / Done-when — no unclaimed tests | ✅ |
| Language mandate: pt-BR user-facing strings, English code/identifiers | ✅ — checkbox label `"Ignorar rascunhos (fora da caixa de resposta)"`, warning `"Não foi possível isolar a caixa de resposta; transcrevendo a página inteira."`, draft rule `DRAFT_IGNORE_RULE` are pt-BR; identifiers/flags (`ignore_drafts`, `caixa_isolada`) English |
| Documented guidelines followed | ✅ `AGENTS.md` (pytest + mypy + ruff; `@pytest.mark.integration` marker) |

---

## Fix Plans

None — no surviving mutants, no uncovered AC, no failing test. One non-blocking note and one spec-precision gap recorded below.

---

## Requirement Traceability Update

| Requirement | Previous Status | New Status   |
| ----------- | --------------- | ------------ |
| DRFT-01     | Pending         | ✅ Verified  |
| DRFT-02     | Pending         | ✅ Verified  |
| DRFT-03     | Pending         | ✅ Verified  |
| DRFT-04     | Pending         | ✅ Verified  |
| DRFT-05     | Pending         | ✅ Verified  |
| DRFT-06     | Pending         | ✅ Verified  |

---

## Summary

**Overall**: ✅ Ready

**Result**: PASS ✅

**Spec-anchored check**: 6/6 ACs matched spec outcome; 1 spec-precision gap flagged (DRFT-06 notice wording not pinned in spec)
**Sensor**: 3/3 mutations killed
**Test execution**: 507 passed, 0 failed, 0 skipped; executed = authored

**What works**:
- Draft-ignore rule is appended only when `ignore_drafts=True`; full-page behavior preserved when off.
- `caixa_isolada` merges across pages via `all(...)` (isolated only when every page isolated); conservative `None`→`False`.
- Cache key disambiguates draft-filtered vs full-page transcriptions (verified end-to-end via `fake_client.calls == 2`).
- UI checkbox defaults ON and forwards the flag on the response and embedded-statement calls, while forcing `False` on the uploaded statement (FILE) and answer key.
- Fallback notice rendered when `caixa_isolada is False`.

**Issues found / notes** (non-blocking):
1. ⚠️ **Spec-precision gap (DRFT-06)**: the spec requires "a notice stating that the box could not be isolated" but does not pin the exact pt-BR wording, so the notice is inspection-verified (`src/ui/app.py:184`, `256-258`) rather than test-asserted.
2. **Inspection-only ACs (DRFT-01/04/05)**: these live in the Streamlit render layer, which the Test Coverage Matrix documents as `none` (no render tests in the repo). Each is inspection-verified with a `file:line`; DRFT-05's design risk note ("+ a test asserting the flag is forwarded on the embedded path") was satisfied by inspection only, not a test — consistent with the layer convention but worth noting.

**Next steps**: none required. Optionally pin the notice wording in the spec for the next feature so it becomes assertable.
