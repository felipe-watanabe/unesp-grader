# 04-vision Validation

**Date**: 2026-12-03
**Spec**: `.specs/features/04-vision/spec.md`
**Diff range**: `c361720..HEAD` (HEAD = `a75b82b`)
**Verifier**: independent sub-agent (author ≠ verifier)

---

## Validation: 04-vision — PASS ✅

**Verdict**: **PASS ✅**

All 8 acceptance criteria (VIS-01..08) and all 4 listed edge cases are covered by
tests whose assertions match the spec-defined outcome. The full suite is green
(109 passed, 0 skipped, 0 failed) with lint/format clean. The previously flagged
VIS-08 precision gap is now closed: the rasterization cap values are pinned in
the spec and the exact boundary is tested.

---

## Task Completion

| Task | Status  | Notes |
| ---- | ------- | ----- |
| T1   | ✅ Done | `src/vision/__init__.py` + `resize_longest_edge()` + `MAX_EDGE_DEFAULT` + `PREPROCESSOR_VERSION` |
| T2   | ✅ Done | `apply_clahe()` |
| T3   | ✅ Done | `normalize_image()` + `ProcessedImage` |
| T4   | ✅ Done | `image_to_data_url()` |
| T5   | ✅ Done | `rasterize_pdf()` + `PdfRasterizationError` |
| T6   | ✅ Done | `pdf_to_data_urls()` + `ProcessedImageDataUrls` |
| T7   | ✅ Done | unit suite green (`pytest -q -m "not integration"`) |
| T8   | ✅ Done | full suite + lint green (`pytest -q && ruff check . && ruff format --check .`) |
| —    | ✅ Done | follow-up `a75b82b`: pinned VIS-08 cap values + boundary tests (closes precision gap) |

---

## Spec-Anchored Acceptance Criteria

| Criterion (WHEN X THEN Y) | Spec-defined outcome | `file:line` + assertion | Result |
| ------------------------- | -------------------- | ----------------------- | ------ |
| VIS-01 WHEN EXIF orientation THEN apply `ImageOps.exif_transpose` | upright rotation (orientation 6 → landscape 100×60 becomes portrait 60×100) | `tests/test_preprocessor.py:130` — `assert result.original.size == (60, 100)` (impl `src/vision/preprocessor.py:68`) | ✅ PASS |
| VIS-02 WHEN longest edge > 2048 px THEN resize proportionally to 2048 | longest edge exactly 2048, aspect preserved | `tests/test_preprocessor.py:48` `assert result.size == (1536, 2048)`; `:55` `(2048, 1536)`; `:62` `(2048, 2048)` | ✅ PASS |
| VIS-03 The system SHALL produce a CLAHE contrast-enhanced derivative | grayscale `"L"`, same size, contrast widened | `tests/test_preprocessor.py:94` `histogram_spread(result) > histogram_spread(image)`; `:103` `result.mode == "L"`; `:120` RGB→`"L"` | ✅ PASS |
| VIS-04 The system SHALL return the image as a Base64 data URL | `data:image/<fmt>;base64,` payload that round-trips | `tests/test_preprocessor.py:179` `startswith("data:image/png;base64,")`; `:186` pixel-identical round-trip; `:197` grayscale round-trip; `:207` JPEG prefix | ✅ PASS |
| VIS-05 WHEN a PDF THEN rasterize each page into a separate image | one image per page, in order | `tests/test_preprocessor_pdf.py:51` `len(pages) == 1`; `:58` `len == 2` + distinct sizes | ✅ PASS |
| VIS-06 WHEN rasterized THEN apply same normalization to each page | longest edge ≤ 2048, colour preserved + grayscale derivative | `tests/test_preprocessor_pdf.py:158` `max(original.size) == 2048` + `mode == "RGB"`; `:167` `mode == "L"` + same size | ✅ PASS |
| VIS-07 SHALL return page images as Base64 data URLs in page order | ordered original+enhanced data URLs | `tests/test_preprocessor_pdf.py:119` red marker in element 0 / blue in 1; `:133` `:143` `data:image/` + `;base64,` prefix on both | ✅ PASS |
| VIS-08 WHEN a page exceeds the cap (8000 px / 40,000,000 px) THEN reject without rasterizing | `PdfRasterizationError` raised, `get_pixmap` never called; boundary page at exactly 8000 px accepted | `tests/test_preprocessor_pdf.py:86` monkeypatches `get_pixmap`, `assert rasterized == []`; `:104` at-cap page `max(size) == 8000`; `:113` one-point-over rejected | ✅ PASS |

**Status**: ✅ All 8 ACs covered; VIS-08 is spec-pinned (dimension `8000 px`, pixels `40,000,000 px`) and boundary-tested. **No spec-precision gaps remain.**

---

## Edge Cases

- [x] **No EXIF metadata → pass through without rotation**: `tests/test_preprocessor.py:139` `assert result.original.size == (100, 60)` (non-square, so any rotation would change dimensions).
- [x] **Longest edge ≤ 2048 → never upscale**: `tests/test_preprocessor.py:69` `assert result is image` (identity) + `assert result.size == (1200, 800)`; boundary `:79` asserts exactly-2048 is unchanged.
- [x] **Encrypted / unreadable PDF → clear error naming the document**: `tests/test_preprocessor_pdf.py:74` `pytest.raises(PdfRasterizationError, match=r"prova\.pdf")` (encrypted); `:80` corrupt bytes.
- [x] **Page exceeds cap → reject without rasterizing**: `tests/test_preprocessor_pdf.py:86` `assert rasterized == []`; boundary acceptance `:104` and one-over rejection `:113` pin the exact threshold.

---

## Discrimination Sensor

Run in an isolated `git worktree` at `/tmp/opencode/vision-sensor` (mutations
applied to the scratch copy, never the real tree). Each mutation restored the
file to HEAD before/after. Targeted test file(s) re-run per mutation.

| # | Mutation | File:line | Description | Killed? |
| --- | -------- | --------- | ----------- | ------- |
| M1 | `src/vision/preprocessor.py:28` | `if longest_edge <= max_edge` → `>=` (upscales small / skips oversized) | ✅ Killed (8 failed) |
| M2 | `src/vision/preprocessor.py:14` | `MAX_EDGE_DEFAULT = 2048` → `1024` | ✅ Killed (6 failed) |
| M3 | `src/vision/preprocessor.py:47` | `Image.fromarray(..., mode="L")` → `mode="RGB"` | ✅ Killed (9 failed) |
| M4 | `src/vision/preprocessor.py:68` | `ImageOps.exif_transpose(image)` → `image` | ✅ Killed (1 failed) |
| M5 | `src/vision/preprocessor.py:69` | `enhanced=apply_clahe(original)` → `enhanced=original` | ✅ Killed (2 failed) |
| M6 | `src/vision/preprocessor.py:77` | data URL mime `data:image/x/{format.lower()}` | ✅ Killed (2 failed) |
| M7 | `src/vision/preprocessor.py:105` | `if document.needs_pass:` → `if False and ...` (ignore encryption) | ⚠️ Survived (documented non-regression) |
| M8 | `src/vision/preprocessor.py:85` | cap check `>` → `>=` (off-by-one) | ✅ Killed (boundary test) |
| M9 | `src/vision/preprocessor.py:134` | `for page in pages` → `for page in reversed(pages)` | ✅ Killed (1 failed) |

**Sensor depth**: lightweight (9 behavior-level mutations — exceeds the default
1–3 for this non-P0 feature).
**Result**: 8/9 killed; 1 survivor (M7), a documented non-regression.

### Survivor analysis

- **M7 (ignore `needs_pass`)**: Removing the `needs_pass` check does not regress
  the spec outcome. The generic render path still raises `PdfRasterizationError`
  naming the document (the open-failure/render-failure messages also contain
  `«source»`), so `test_encrypted_pdf_raises_rasterization_error_naming_source`
  (`match=r"prova\.pdf"`) still passes. The test correctly pins the spec outcome
  ("clear error naming the document") — the *specific* pt-BR password message
  (`protegido por senha`) is a design detail, not a spec requirement, and is not
  asserted. Documented as a non-regression; worth a stronger assertion only if
  the specific message is a product requirement.
- **M8 (`>` → `>=` off-by-one) — previously survived, now killed**: after the
  cap values were pinned to the spec and the boundary tests were added,
  `test_page_at_dimension_cap_is_accepted` (`tests/test_preprocessor_pdf.py:104`)
  fails under the `>=` mutation (a page at exactly 8000 px is wrongly rejected),
  so the off-by-one is now discriminated.

Isolation verified: `git status --porcelain` on the real tree shows only the
untracked `validation.md` artifact before and after the sensor run; the scratch
worktree was removed.

---

## Code Quality

| Principle | Status |
| --------- | ------ |
| Minimum code (no speculative features) | ✅ |
| Surgical changes (diff limited to `src/vision/`, `tests/test_preprocessor*.py`, `spec.md`, `tasks.md`) | ✅ |
| No scope creep / no unrelated edits | ✅ |
| Matches existing patterns/style (dataclasses, `from __future__ import annotations`, pt-BR error strings) | ✅ |
| Spec-anchored outcome check (asserted values match spec outcomes) | ✅ |
| Per-layer Coverage Expectation met (unit 1:1 to ACs; no routes/e2e layer exists) | ✅ |
| Every test maps to a spec AC / edge case / done-when criterion | ✅ |
| Documented guidelines followed: `AGENTS.md` (pytest + mypy + ruff; pt-BR user-facing strings) | ✅ |

Language check: user-facing error messages (`PdfRasterizationError` texts) are
pt-BR; code/docstrings/comments/logs are English — consistent with `AGENTS.md`.

---

## Test Execution

- **Command**: `pytest -q && ruff check . && ruff format --check .` (full `test-all` gate from `tasks.md`)
- **Result**: **109 passed, 0 failed, 0 skipped** (3.05s)
- **Lint**: `ruff check .` → "All checks passed!"; `ruff format --check .` → "22 files already formatted"
- **Tests authored (vision)**: 34 — `tests/test_preprocessor.py` (20) + `tests/test_preprocessor_pdf.py` (14)
- **Tests executed**: 109 — equals 34 (vision) + 75 pre-existing
- **Skipped tests**: none
- **Failures**: none

---

## Requirement Traceability Update

| Requirement | Previous Status | New Status |
| ----------- | --------------- | ---------- |
| VIS-01 | Pending | ✅ Verified |
| VIS-02 | Pending | ✅ Verified |
| VIS-03 | Pending | ✅ Verified |
| VIS-04 | Pending | ✅ Verified |
| VIS-05 | Pending | ✅ Verified |
| VIS-06 | Pending | ✅ Verified |
| VIS-07 | Pending | ✅ Verified |
| VIS-08 | Pending | ✅ Verified |

---

## Summary

**Overall**: ✅ Ready

**Spec-anchored check**: 8/8 ACs matched spec outcome; 0 spec-precision gaps (the prior cap-value gap is now pinned + boundary-tested)
**Sensor**: 8/9 mutations killed (M7 is a documented non-regression, not a spec-behavior regression)
**Test execution**: 109 passed, 0 failed, 0 skipped

**What works**: EXIF orientation correction; proportional 2048-px resize (never
upscaling); grayscale CLAHE enhancement; deterministic PNG/JPEG Base64 data-URL
encoding; page-by-page PDF rasterization at a chosen DPI with encrypted/corrupt
rejection; per-page normalization; ordered original+enhanced data URLs; cap
rejection before rasterization with a spec-pinned boundary (exactly 8000 px
accepted, one point over rejected).

**Issues found**: none blocking. One optional test-strength note (M7: the
encrypted error is asserted by shared source name, not the specific password
message) — non-regression per the spec, which groups "encrypted or unreadable"
under "clear error naming the document".

**Next steps**: No action required.
