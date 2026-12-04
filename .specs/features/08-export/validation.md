# Validation: 08-export — PASS ✅

**Date**: 2026-12-04
**Spec**: `.specs/features/08-export/spec.md`
**Diff range**: `f4e582c..HEAD`
**Verifier**: independent sub-agent (author ≠ verifier)

---

## Task Completion

| Task | Status  | Notes |
| ---- | ------- | ----- |
| T1   | ✅ Done | `src/export/__init__.py` empty marker; pt-BR constants (`LGPD_NOTE`, `REPORT_TITLE`, section headings, `KEY_SOURCE_LABELS`, `SAFE_GLYPH`) |
| T2   | ✅ Done | `ReportContent` + `QuestionSection` frozen dataclasses; `build_report_content()`; `ReportExportError`; label-join |
| T3   | ✅ Done | `render_markdown()` — header + section-per-question + escaping |
| T4   | ✅ Done | `_safe_pdf_text()` glyph fallback |
| T5   | ✅ Done | `render_pdf()` via fpdf2, deterministic fixed creation date |
| T6   | ✅ Done | unit suite green (recorded in git log `e95acdb`) |
| T7   | ✅ Done | full suite + ruff green (recorded in git log `e95acdb`) |

---

## Spec-Anchored Acceptance Criteria

| Criterion (WHEN X THEN Y) | Spec-defined outcome | `file:line` + assertion | Result |
| ------------------------- | -------------------- | ----------------------- | ------ |
| EXPT-01: report requested → Markdown in pt-BR with a section per graded question, each containing statement, response, score, step-by-step rationale, partial credit, feedback | one section per `QuestionSection`, each rendering statement/response/score/steps/partial-credit/feedback | `tests/test_report.py:311` `assert markdown.count("## Questão ") == 2`; `:325` `assert "Qual é a área do triângulo?" in markdown`; `:326` `assert "A área é 12 cm²" in markdown`; `:335` `assert f"**{HEADING_SCORE}:** 6,0 / 10,0" in markdown`; `:350`/`:352` step title + rationale; `:351` `assert "2,0 / 5,0" in markdown`; `:361` feedback | ✅ PASS |
| EXPT-02: PDF requested → generated via fpdf2 with the same content as the Markdown report | fpdf2 output; same per-question fields as Markdown (shared `ReportContent` IR) | `src/export/report.py:12` `from fpdf import FPDF`; `:259` `pdf = FPDF()`; `:321` `bytes(pdf.output())`; `tests/test_report.py:496-498` extracted PDF text contains `"{HEADING_SCORE}: 6,0 / 10,0"` + `"Cálculo da área - 2,0 / 5,0"` + rationale; `:510-511` statement/response; `:450-456` `%PDF-`/`%%EOF` in-memory bytes | ✅ PASS |
| EXPT-03: LGPD note in report header | LGPD note rendered in header, before any question section, in both formats | `tests/test_report.py:301` `markdown.index(REPORT_TITLE) < markdown.index(LGPD_NOTE)`; `:302` `markdown.index(LGPD_NOTE) < markdown.index("## Questão 1")`; `:471` `assert _normalize_whitespace(LGPD_NOTE) in text` (PDF) | ✅ PASS |

**Status**: ✅ All ACs covered — asserted values match spec outcomes (no vague "assertion exists" only).

---

## Edge Cases

| Edge case | Spec-defined outcome | `file:line` + assertion | Result |
| --------- | -------------------- | ----------------------- | ------ |
| Report requested for a record with no completed evaluation | clear error | `src/export/report.py:102-103` `if result is None: raise ReportExportError()`; `tests/test_report.py:177-180` `pytest.raises(ReportExportError)` + `assert "avaliação concluída" in str(excinfo.value)` | ✅ PASS |
| Character not representable in the PDF font | fall back to a safe glyph rather than crash | `src/export/report.py:152-166` `_safe_pdf_text` → `SAFE_GLYPH`; `tests/test_report.py:422-426` `assert _safe_pdf_text("🫀") == SAFE_GLYPH`; `:514-526` PDF render with non-Latin-1 does not raise and shows `"?"` | ✅ PASS |

- [x] Edge case 1: handled correctly
- [x] Edge case 2: handled correctly

---

## Success Criteria

| Criterion | Mechanism / evidence | Result |
| --------- | -------------------- | ------ |
| PDF byte-identical across Windows/Ubuntu/macOS | `src/export/report.py:235` `_PDF_CREATION_DATE = datetime(2000, 1, 1, tzinfo=UTC)` + `:260` `pdf.set_creation_date(_PDF_CREATION_DATE)` — fixed-date mechanism present. The within-OS determinism test now pins the embedded date: `tests/test_report.py:467` `assert b"D:20000101000000Z" in first` (strengthened in `164798b`). Cross-OS byte-identity is acceptance-level (per `tasks.md` Open decision 6); the pinned-date assertion closes the unit-testable proxy. | ✅ PASS |
| Reports fully pt-BR and carry the LGPD note | pt-BR constants `src/export/report.py:22-53`; `tests/test_report.py:48-56` (LGPD retention/anonymization), `:64-71` (headings), `:78-85` (key-source labels), `:300-302` + `:471` (LGPD in header of both formats) | ✅ PASS |

---

## Discrimination Sensor

Injected 10 behavior-level faults (plus one extra variant) into an isolated `git worktree` (`/tmp/opencode/export-scratch`, detached `HEAD`), running the real `.venv` python against the scratch source. Real worktree `git status --porcelain` was empty before and after; scratch removed.

| Mutation | Target | Description | Killed? |
| -------- | ------ | ----------- | ------- |
| M1 | `src/export/report.py:102` | `result=None` returns `None` instead of raising `ReportExportError` | ✅ Killed |
| M2 | `src/export/report.py:110` | match by index (`result.questions[index]`) instead of `label` | ✅ Killed |
| M3 | `src/export/report.py:174` | `render_markdown` omits the LGPD note | ✅ Killed |
| M4 | `src/export/report.py:174` | `render_markdown` puts LGPD note after sections | ✅ Killed |
| M5 | `src/export/report.py:188`/`:192` | `render_markdown` fails to escape statement/response | ✅ Killed |
| M6 | `src/export/report.py:206` | `render_markdown` omits partial credit (awarded/maximum) | ✅ Killed |
| M7 | `src/export/report.py:214` | `render_markdown` omits derived-answer block for `AI_DERIVED` | ✅ Killed |
| M8 | `src/export/report.py:163` | `_safe_pdf_text` returns non-Latin-1 chars unchanged | ✅ Killed (PDF raises `FPDFUnicodeEncodingException`) |
| M9a | `src/export/report.py:260` | `render_pdf` uses a live `datetime.now(UTC)` creation date | ✅ Killed |
| M9b | `src/export/report.py:260` | `render_pdf` removes `set_creation_date` (fpdf2 default = live `now`) | ✅ Killed |
| M10 | `src/export/report.py:266` | `render_pdf` omits the LGPD note | ✅ Killed |

**Sensor depth**: lightweight (10 mutations + 1 variant, covering every AC + edge-case behavior plus determinism)
**Result**: 10/10 killed (both M9 variants killed by the pinned-date assertion `tests/test_report.py:467`).

The prior surviving mutant (M9, weak determinism proxy) is **resolved**: `test_render_pdf_is_deterministic` (`tests/test_report.py:459-467`) now asserts the embedded `/CreationDate` equals the pinned date (`b"D:20000101000000Z"`), so a live timestamp — via `datetime.now(UTC)` or by removing `set_creation_date` (fpdf2 defaults to `datetime.now(timezone.utc)`) — changes the bytes and fails the test.

---

## Code Quality

| Principle        | Status |
| ---------------- | ------ |
| Minimum code     | ✅ `report.py` has no speculative features; one module, two renderers, one builder, one helper |
| Surgical changes | ✅ diff limited to `src/export/*`, `tests/test_report.py`, and spec artifacts |
| No scope creep   | ✅ no essay grading, no image embedding, no templating |
| Matches patterns | ✅ frozen dataclasses + reused `06-evaluation` models; consistent with existing codebase |
| Spec-anchored outcome check (asserted values match spec) | ✅ (3/3 ACs + 2 edge cases value/state asserted) |
| Per-layer Coverage Expectation met (domain 1:1 ACs; no routes in scope) | ✅ |
| Every test maps to a spec requirement - no unclaimed tests | ✅ (33 tests ↔ EXPT-01/02/03 + 2 edge cases + success criteria) |
| Documented guidelines followed: `AGENTS.md` (pytest + mypy + ruff; pt-BR user-facing strings; English code) | ✅ |

---

## Test Execution

- **Command**: `uv run pytest -q && uv run ruff check . && uv run ruff format --check .`
- **Result**: 293 passed, 0 failed, 0 skipped (254 unit + 39 integration)
- **08-export authored**: 33 unit tests (T1=6 + T2=6 + T3=10 + T4=5 + T5=6), all present in `tests/test_report.py` (collection: `33 tests collected`)
- **Repo total**: 293 = 254 unit + 39 integration (confirmed via `-m "not integration"` → 254 passed; `-m integration` → 39 passed)
- **Skipped tests**: none
- **Failures**: none

---

## Requirement Traceability Update

| Requirement | Previous Status | New Status |
| ----------- | --------------- | ---------- |
| EXPT-01     | Pending         | ✅ Verified |
| EXPT-02     | Pending         | ✅ Verified |
| EXPT-03     | Pending         | ✅ Verified |

---

## Summary

**Overall**: ✅ Ready

**Spec-anchored check**: 3/3 ACs matched spec outcome + 2/2 edge cases, 0 spec-precision gaps
**Sensor**: 10 mutations injected, 10 killed, 0 survived (M9 weak-determinism proxy resolved by `164798b`)
**Test execution**: 293 passed (254 unit + 39 integration); 08-export authored 33 present, executed = authored

**What works**:
- Markdown and PDF reports share one `ReportContent` IR, so EXPT-02 "same content" holds by construction (no Markdown→PDF parsing).
- Per-question section with statement/response/score/step-by-step rationale/partial-credit/feedback, plus AI-derived answer block + pt-BR key-source flag.
- LGPD note in the header of both formats, before any question section.
- `result=None` → `ReportExportError` (pt-BR); non-Latin-1 transcription → `"?"` without crash.
- Deterministic PDF via pinned `_PDF_CREATION_DATE`, now guarded by a pinned `/CreationDate` assertion; no filesystem/network I/O (in-memory strings/bytes).

**Issues found**: none.

**Next steps**: none.
