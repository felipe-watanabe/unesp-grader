# Report Export Tasks

## Execution Protocol (MANDATORY -- do not skip)

Implement these tasks with the `tlc-spec-driven` skill: **activate it by name and follow its Execute flow and Critical Rules.** Do not search for skill files by filesystem path. The skill is the source of truth for the full flow (per-task cycle, sub-agent delegation, adequacy review, Verifier, discrimination sensor).

**If the skill cannot be activated, STOP and tell the user - do not proceed without it.**

---

**Design**: none — 08-export is a Medium feature; no separate `design.md` is warranted. Design decisions are recorded inline below and in each task.

**Status**: Draft

---

## Inline design decisions

- **Module & API**: one module `src/export/report.py` (plus an empty `src/export/__init__.py` package marker) with one internal IR type (`ReportContent`), a `ReportExportError`, one content builder (`build_report_content`), and two renderers (`render_markdown`, `render_pdf`). Downstream (`09-api`) calls `render_markdown(...) -> str` and `render_pdf(...) -> bytes`; both renderers consume the *same* `ReportContent`, which is what guarantees EXPT-02 ("same content as the Markdown report").
- **Shared intermediate representation (IR) — DECIDED**: `ReportContent` is a frozen dataclass assembled once by `build_report_content()` from a `Transcription` + `GradingResult`. It holds pre-formatted transcription lines (`"[L{numero:02d}] {texto}"`) plus the score/steps/feedback/key-source fields. Markdown and PDF each *format* that IR — they never re-derive it — so the two outputs cannot drift apart. (No Markdown→PDF conversion/parsing; the PDF is rendered directly from the IR.)
- **Input contract**: `build_report_content(*, transcription: Transcription, result: GradingResult | None)`. `result=None` maps the spec's "no completed evaluation" edge case → raises `ReportExportError` (pt-BR) before any rendering. `Transcription`/`GradingResult`/`StepFeedback`/`KeySource` are reused from `05-transcription`/`06-evaluation`; this module is I/O-free (no network, no filesystem) and renders to strings/bytes only.
- **LGPD note (EXPT-03)**: a short pt-BR `LGPD_NOTE` module constant (data-retention + anonymization wording) placed in the report *header* (after the title, before the transcription) by **both** renderers.
- **PDF engine**: `fpdf2`, core font `Helvetica` (WinAnsi/Latin-1 — covers every pt-BR accent: á é í ó ú â ê ô ã õ ç ü à). Content is rendered to an in-memory buffer (`output(dest="S")` / `BytesIO`), never a file. A glyph-fallback helper guards the transcription's arbitrary Unicode (math symbols, Greek, emoji) so an unrepresentable character degrades to a safe glyph instead of raising.
- **Safe glyph — DECIDED**: the fallback glyph must itself be encodable in the chosen font, so it is ASCII `"?"` (not `□`/`�`, which are outside Latin-1 and would cascade). `_safe_pdf_text(text) -> str` replaces each non-Latin-1 character with `"?"`.

## Open decisions (surface before Execute — do not silently resolve)

1. **Shared IR vs Markdown→PDF.** Chosen: both renderers consume one `ReportContent`. Alternative (render Markdown, then convert to PDF) was rejected — it needs a Markdown parser and gives weaker "identical content" guarantees. Confirm the IR approach.
2. **PDF font.** Chosen: fpdf2 core `Helvetica` (WinAnsi/Latin-1) + `_safe_pdf_text` fallback. It covers standard pt-BR, is dependency-free, and yields deterministic bytes on all OSes. **If** the transcription must render non-Latin-1 symbols (math `∫`, Greek, etc.) *in place* rather than as `"?"`, a bundled embedded TTF (e.g. DejaVu Sans) is the alternative. Confirm core-font + fallback for the MVP.
3. **Safe glyph value.** Chosen `"?"` (ASCII, always encodable). Confirm `"?"` over a Unicode replacement glyph.
4. **Cross-OS byte-identity (spec Success Criterion).** Core-font PDFs use built-in AFM metrics (no system-font reads) and the render path is deterministic, so bytes should be identical across Windows/Ubuntu/macOS. This is *not unit-testable on one OS* — it is verified by rendering the same session on each OS at acceptance time, not by a pytest. Confirm that acceptance approach.
5. **`ReportContent` shape.** Chosen a frozen dataclass (internal IR, not a wire schema, so Pydantic adds nothing). Confirm dataclass over a `BaseModel`.

## Test Coverage Matrix

> Generated from `AGENTS.md` (project guidelines: pytest + mypy + ruff; tests authored in every task, executed only in the final Test Execution phase) and the spec. No network, no filesystem: renders are to strings/bytes, and the PDF read-back uses `pymupdf` (`fitz.open(stream=..., filetype="pdf")`) on in-memory bytes. All tests co-located in `tests/test_report.py`.

| Code Layer | Required Test Type | Coverage Expectation | Location Pattern | Run Command (used only in the Test Execution phase) |
| --- | --- | --- | --- | --- |
| Module constants (`LGPD_NOTE`, section titles, safe glyph) | unit | EXPT-03 (LGPD note is pt-BR, mentions retention/anonymization, short) + section titles pt-BR | `tests/test_report.py` | `pytest -q -m "not integration"` |
| IR + builder (`ReportContent`, `build_report_content`) | unit | EXPT-01 content assembly + "no completed evaluation" edge case → `ReportExportError` (pt-BR) | `tests/test_report.py` | `pytest -q -m "not integration"` |
| Markdown renderer (`render_markdown`) | unit | EXPT-01 1:1 (transcription, score, step-by-step rationale, partial credit, feedback) + EXPT-03 header note + AI-derived answer flag | `tests/test_report.py` | `pytest -q -m "not integration"` |
| Glyph fallback (`_safe_pdf_text`) | unit | EXPT-02 edge case (unrepresentable char → safe glyph, no crash) | `tests/test_report.py` | `pytest -q -m "not integration"` |
| PDF renderer (`render_pdf`) | unit | EXPT-02 (fpdf2, same content as Markdown, deterministic bytes, in-memory) + EXPT-03 header note + non-Latin-1 char does not raise | `tests/test_report.py` | `pytest -q -m "not integration"` |

## Gate Check Commands

> From `AGENTS.md`. Tests are written in every phase but executed only in the final Test Execution phase.

| Gate Level | Where it applies | What it proves | Command |
| --- | --- | --- | --- |
| `compile` | Every dev task (default) | src + test sources build; no test is executed | `python -m compileall -q src tests && mypy src tests` |
| `build` | Last task of each dev phase | Whole project builds, tests collect, plus typecheck; no test is executed | `python -m compileall -q src tests && mypy src tests && pytest --collect-only -q` |
| `test-unit` | Test Execution phase only | Unit tests pass | `pytest -q -m "not integration"` |
| `test-all` | Test Execution phase only (final task) | Full suite + lint pass; executed count reconciles with authored count | `pytest -q && ruff check . && ruff format --check .` |

**Count command:** `pytest --collect-only -q`
**Compile command covers test sources:** yes - both `compileall` and `mypy` include `tests/`.

---

## Execution Plan

Phases are ordered and run sequentially - each phase completes before the next begins, and tasks within a phase execute in order.

### Phase 1: Report content & Markdown renderer

**Worker profile**: judgement

The pt-BR module constants (LGPD note, section titles), the shared `ReportContent` IR + `build_report_content()` (with the missing-evaluation error), and the Markdown renderer. This is EXPT-01 (transcription, score, steps, partial credit, feedback), EXPT-03 (LGPD note), and the "no completed evaluation" edge case.

```
T1 -> T2 -> T3
```

### Phase 2: PDF renderer

**Worker profile**: judgement

The glyph-fallback helper (EXPT-02 edge case) and the fpdf2 renderer that emits the same content as Markdown with the LGPD header note, deterministically and in-memory. This is EXPT-02 and EXPT-03.

```
T4 -> T5
```

### Phase 3: Test Execution

**Worker profile**: test-execution

Reserved final phase. The only place tests are executed.

```
T6 -> T7
```

---

## Task Breakdown

### T1: Create `src/export` package + pt-BR constants in `report.py`

**What**: Create the `src/export` package and the module-level pt-BR constants the report renders: the title, the section headings, and the LGPD data-retention/anonymization note.
**Where**: `src/export/report.py`
**Depends on**: None
**Reuses**: `fpdf2` already in the dependency list (declared by `01-platform` T1); `src/export/` is a new package under `src/`

**Requirement**: EXPT-03

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `src/export/__init__.py` empty package marker exists
- [ ] `LGPD_NOTE` module constant is a short pt-BR string (no English) covering data retention and anonymization (e.g. advising the grader to store the report securely and anonymize personal data before sharing)
- [ ] `REPORT_TITLE` (pt-BR) and section-title constants for the transcription, score, step-by-step correction, and feedback sections are defined as non-empty pt-BR strings
- [ ] `SAFE_GLYPH = "?"` module constant defined (ASCII, encodable in the core font)
- [ ] Unit tests written (in `tests/test_report.py`): 3 test cases — `src.export.report` imports cleanly; `LGPD_NOTE` is non-empty, pt-BR, and references retention/anonymization; the title and every section-title constant are non-empty and pt-BR — compile, not executed
- [ ] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [ ] Test count: 3 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

---

### T2: Add `ReportContent` IR + `build_report_content()` + `ReportExportError`

**What**: The shared intermediate representation (`ReportContent`, a frozen dataclass) and `build_report_content()` that assembles it from a `Transcription` and a `GradingResult`, raising a pt-BR error when the evaluation is missing.
**Where**: `src/export/report.py`
**Depends on**: T1
**Reuses**: `src/pipeline/transcriber.py` (`Transcription`, `TranscriptionLine`), `src/pipeline/evaluator.py` (`GradingResult`, `StepFeedback`, `KeySource`)

**Requirement**: EXPT-01, EXPT-03

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `ReportExportError(Exception)` defined with a clear pt-BR message (no completed evaluation available)
- [ ] `ReportContent` frozen dataclass defined with `title: str`, `lgpd_note: str`, `transcription_lines: list[str]`, `total_linhas_validas: int`, `total_score: float`, `maximum_score: float`, `key_source: KeySource`, `derived_answer: str | None`, `steps: list[StepFeedback]`, `feedback: str`
- [ ] `build_report_content(*, transcription: Transcription, result: GradingResult | None) -> ReportContent` is defined; raises `ReportExportError` when `result is None`
- [ ] `transcription_lines` is built as `f"[L{linha.numero:02d}] {linha.texto}"` per line, in order; `total_linhas_validas`, `total_score`, `maximum_score`, `key_source`, `derived_answer`, `steps`, and `feedback` are carried through verbatim from `transcription`/`result`
- [ ] `title`/`lgpd_note` come from the T1 constants
- [ ] Unit tests written (in `tests/test_report.py`, building `Transcription`/`GradingResult` fixtures in-test): 4 test cases — valid inputs yield a `ReportContent` with formatted `[L01]`-style lines and echoed score/steps/feedback/key_source; `result=None` raises `ReportExportError` with a pt-BR message; an `AI_DERIVED` result carries `derived_answer` through; an empty `linhas` yields empty `transcription_lines` and `total_linhas_validas == 0` without raising — compile, not executed
- [ ] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [ ] Test count: 4 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

---

### T3: Add `render_markdown()` to `report.py`

**What**: `render_markdown()` — render a `ReportContent` to a pt-BR Markdown string with the header (title + LGPD note), transcription, score, step-by-step rationale with partial credit, and feedback.
**Where**: `src/export/report.py`
**Depends on**: T2
**Reuses**: `src/export/report.py` (`ReportContent`, `StepFeedback`)

**Requirement**: EXPT-01, EXPT-03

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `render_markdown(content: ReportContent) -> str` is defined and returns a non-empty Markdown string
- [ ] Header renders the title followed by the `LGPD_NOTE` (EXPT-03), before any transcription content
- [ ] Transcription section lists each `transcription_lines` entry verbatim (with its `[Lnn]` label) and shows `total_linhas_validas`
- [ ] Score section renders `total_score` and `maximum_score` (e.g. `X,XX / Y,YY`), plus the key-source flag; when `key_source` is `AI_DERIVED`, a derived-answer section renders `derived_answer`
- [ ] Step-by-step section renders each step's `title`, `awarded_points` / `maximum_points` (partial credit), and `rationale`
- [ ] Feedback section renders `feedback` verbatim
- [ ] Unit tests written (in `tests/test_report.py`, using `ReportContent` fixtures in-test): 7 test cases — output is a non-empty `str`; header contains the title and `LGPD_NOTE` before the transcription; each transcription line appears verbatim with its `[L01]` label; score shows `total_score`/`maximum_score`; each step shows its title, awarded/maximum points, and rationale; `feedback` appears; an `AI_DERIVED` content includes the derived-answer section — compile, not executed
- [ ] Build gate passes: `python -m compileall -q src tests && mypy src tests && pytest --collect-only -q`
- [ ] Test count: 7 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: build

---

### T4: Add `_safe_pdf_text()` glyph-fallback helper

**What**: `_safe_pdf_text()` — replace any character not representable in the PDF core font (Latin-1) with the safe glyph so the PDF renderer never crashes on arbitrary transcription Unicode.
**Where**: `src/export/report.py`
**Depends on**: T1
**Reuses**: `src/export/report.py` (`SAFE_GLYPH`)

**Requirement**: EXPT-02

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `_safe_pdf_text(text: str) -> str` is defined and returns `text` unchanged when every character is Latin-1-encodable
- [ ] Each character not encodable in Latin-1 (e.g. emoji, CJK, math symbols outside Latin-1) is replaced by `SAFE_GLYPH`; all pt-BR accented letters (á é í ó ú â ê ô ã õ ç ü à) pass through unchanged
- [ ] Empty string returns empty string
- [ ] Unit tests written (in `tests/test_report.py`): 4 test cases — ASCII/plain text passes through unchanged; a pt-BR string with accents passes through unchanged; a string with a non-Latin-1 char (e.g. `"🫀"` or `"漢"`) is replaced by `"?"`; a mixed string replaces only the non-Latin-1 characters — compile, not executed
- [ ] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [ ] Test count: 4 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

---

### T5: Add `render_pdf()` via fpdf2

**What**: `render_pdf()` — render a `ReportContent` to a deterministic PDF (bytes, in-memory) via `fpdf2`, with the same sections as the Markdown report and the LGPD header note, applying the glyph fallback.
**Where**: `src/export/report.py`
**Depends on**: T2, T3, T4
**Reuses**: `src/export/report.py` (`ReportContent`, `_safe_pdf_text`), `fpdf2.FPDF`

**Requirement**: EXPT-02, EXPT-03

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `render_pdf(content: ReportContent) -> bytes` is defined using `fpdf2.FPDF` (core `Helvetica` font) and returns bytes, rendered to an in-memory buffer (`output(dest="S")`), never writing a file
- [ ] Header renders the title and `LGPD_NOTE`; the body renders the transcription lines, score, step-by-step rationale with partial credit, and feedback — the same fields as `render_markdown` (EXPT-02)
- [ ] Every user-visible string is passed through `_safe_pdf_text` before being written, so non-Latin-1 characters never raise
- [ ] Rendering is deterministic: two calls on the same `ReportContent` return byte-identical output (no timestamps/random content)
- [ ] Unit tests written (in `tests/test_report.py`, rendering in-memory and reading back via `fitz.open(stream=..., filetype="pdf")`): 5 test cases — output starts with `%PDF-` and ends with `%%EOF`; two renders of the same content are byte-identical; extracted text contains the title, `LGPD_NOTE`, and the section headings; extracted text contains the score and a step rationale (same content as the Markdown); a content with a non-Latin-1 character renders without raising (glyph replaced) — compile, not executed
- [ ] Build gate passes: `python -m compileall -q src tests && mypy src tests && pytest --collect-only -q`
- [ ] Test count: 5 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: build

---

### T6: Run unit tests and fix failures

**What**: Execute the unit suite; triage and fix every failure.
**Where**: project test suite (fixes touch only files implicated by a failure)
**Depends on**: T5
**Reuses**: Gate Check Commands (`test-unit`)

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `pytest -q -m "not integration"` exits 0
- [ ] Executed count matches the 23 unit tests authored (3 + 4 + 7 + 4 + 5), no deletions or skips
- [ ] Each fix is its own atomic commit; no test weakened, skipped, or deleted

**Tests**: run-only
**Gate**: test-unit

---

### T7: Full-suite run and count reconciliation

**What**: Run the full suite plus lint once; reconcile executed vs authored counts.
**Where**: project test suite
**Depends on**: T6
**Reuses**: Gate Check Commands (`test-all`)

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [ ] `pytest -q && ruff check . && ruff format --check .` exits 0
- [ ] Executed count = 23 (total authored across dev tasks); every skip justified

**Tests**: run-only
**Gate**: test-all

---

## Phase Execution Map

```
Phase 1 -> Phase 2 -> Phase 3 (Test Execution)

Phase 1:  T1, T2, T3
Phase 2:  T4, T5
Phase 3:  T6, T7
```

Execution is strictly sequential - there is no intra-phase parallelism. A single agent works one task at a time, in order.

---

## Diagram-Definition Cross-Check

| Task | Depends On (task body) | Diagram Shows | Status |
| --- | --- | --- | --- |
| T1 | None | (start) | ✅ Match |
| T2 | T1 | T1 → T2 | ✅ Match |
| T3 | T2 | T2 → T3 | ✅ Match |
| T4 | T1 | (cross-phase, not drawn) | ✅ Match |
| T5 | T2, T3, T4 | T4 → T5 (T2, T3 cross-phase) | ✅ Match |
| T6 | T5 | (cross-phase, not drawn) | ✅ Match |
| T7 | T6 | T6 → T7 | ✅ Match |

---

## Test Co-location Validation

| Task | Code Layer Created/Modified | Matrix Requires | Task Says | Status |
| --- | --- | --- | --- | --- |
| T1: `LGPD_NOTE` + section titles + `SAFE_GLYPH` | module constants | unit | unit | ✅ OK |
| T2: `ReportContent` + `build_report_content` + `ReportExportError` | IR + content builder | unit | unit | ✅ OK |
| T3: `render_markdown` | markdown renderer | unit | unit | ✅ OK |
| T4: `_safe_pdf_text` | glyph fallback | unit | unit | ✅ OK |
| T5: `render_pdf` | pdf renderer | unit | unit | ✅ OK |
| T6 | (no code layer) | run-only | run-only | ✅ OK |
| T7 | (no code layer) | run-only | run-only | ✅ OK |
