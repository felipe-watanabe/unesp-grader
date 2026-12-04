# STATE

## Decisions

### AD-001
- **Decision**: Decompose the `local-docs/initial-specs` document into 10 modular feature specs under `.specs/features/`, one per `src/` package boundary.
- **Reason**: Each spec maps to a distinct package, so requirements stay independently traceable, verifiable, and committable instead of living in one monolithic spec.
- **Trade-off**: More files to maintain and cross-reference; interdependencies (pipeline consumes gateway + vision; API consumes pipeline + persistence) must be tracked explicitly.
- **Scope**: All future features in this repository.
- **Date**: 2026-12-03
- **Status**: active

### AD-002
- **Decision**: Enforce a loopback-only HTTP boundary between the thin Streamlit client (`src/ui/`) and the FastAPI backend, with a hard import boundary (`src/ui/` must never import backend packages).
- **Reason**: Keeps business logic, prompts, and report generation reusable by future Flutter/Tauri clients without rewrites, and keeps sensitive exam data local-first (LGPD).
- **Trade-off**: Extra HTTP serialization overhead and a second local process instead of a single in-process app.
- **Scope**: `src/ui/`, `src/api/`, `src/cli.py`.
- **Date**: 2026-12-03
- **Status**: active

### AD-003
- **Decision**: The answer key (espelho de correção) is passed to the grader as rasterized multimodal images, never OCR'd to text; both the student answer and the answer key accept PDF or image upload.
- **Reason**: Preserves tables, equations, and formatting that OCR would mangle, and matches the user's stated upload workflow.
- **Trade-off**: Requires a vision-capable question grader and a PDF-to-image rasterizer; a text-only grader cannot consume the answer key.
- **Scope**: `src/vision/`, `src/pipeline/evaluator.py`, `src/api/`, `src/ui/`, `src/db/`.
- **Date**: 2026-12-03
- **Status**: superseded by AD-004

### AD-004
- **Decision**: The answer key is transcribed (OCR'd) and user-editable like the response; the grader receives the edited text PLUS the original image. Questions are detected from the statement by enumeration and graded per-question.
- **Reason**: User requirements — reviewable/editable answer key, multi-photo upload, multi-question documents, and per-question grading.
- **Trade-off**: Adds OCR cost for the answer key and question-detection complexity; retains the original image so tables and embedded figures are preserved for the multimodal grader.
- **Scope**: `05-transcription`, `06-evaluation`, `07-persistence`, `08-export`, `09-api`, `10-ui`.
- **Date**: 2026-12-03
- **Status**: active

### AD-005
- **Decision**: For `provider=cloudflare`, `build_client` reuses the resolved `gateway_api_key` as the Cloudflare AI Gateway token — sent as `cf-aig-authorization: Bearer <token>` and also as the SDK `api_key`. No separate `cf_aig_authorization` field.
- **Reason**: `02-core` `Settings` has no CF-token field; a single key suffices for the MVP and avoids a cross-feature settings change.
- **Trade-off**: Cloudflare users cannot use a token distinct from the provider key.
- **Scope**: `src/gateway/`
- **Date**: 2026-12-03
- **Status**: active

### AD-006
- **Decision**: (1) `parse_enumeration` recognizes numeric (`1.`/`1)`), alphabetic (`a)`/`a.`), alphanumeric (`1a`/`1b`), and roman (`I.`/`II.`) enumerations, normalizing the label by stripping a trailing `.` or `)`. (2) `match_sections` returns `label -> section text` where the section text includes the label line plus its body.
- **Reason**: The `match_sections` tests label sections with `1)` (numeric paren), so the grammar must accept paren for numeric; including the label line keeps sections verbatim for the grader.
- **Scope**: `src/pipeline/questions.py`
- **Date**: 2026-12-03
- **Status**: active

### AD-007
- **Decision**: `TranscriptionLine.numero: int` is the authoritative line index; the `[L01]`/`[L02]` labels are prompt-level enumeration only and never appear literally in `texto`.
- **Reason**: The schema stores a structured index, not a textual label; the label is the model's enumeration mechanism.
- **Scope**: `src/pipeline/transcriber.py`
- **Date**: 2026-12-03
- **Status**: active

## Handoff

- **Feature**: all 10 features (`.specs/features/01-…-10-*/`)
- **Phase / Task**: Execute paused — 01-platform … 07-persistence complete (verified PASS); 08-export dev phases complete (T1–T5), Test Execution (T6–T7) next.
- **Completed**: 01-platform, 02-core, 03-gateway, 04-vision, 05-transcription, 06-evaluation, 07-persistence committed + Verifier PASS. 08-export T1–T5 committed: `0cb4ca9` (constants), `bddbb89` (IR + builder), `482fc12` (Markdown renderer), `f5b15d4` (`_safe_pdf_text`), `801f9fc` (`render_pdf` fpdf2) — 33 tests authored, collect-only = 293.
- **In-progress** (file:line): none — Phase 2 subagent `ses_dc129b100ffegrsHf0wjtBXDnI` completed.
- **Test execution**: green — 260 tests (221 unit + 39 integration) through 07-persistence; 08-export 33 tests authored but not yet executed.
- **Known lint debt** (from 08-export T1–T3, to fix in T7 or a dedicated fix task): `src/export/report.py` has an unused `QuestionResult` import (F401, from T2) and a `ruff format --check` diff in `_escape_markdown` (from T1/T3). These will fail T7's `ruff check . && ruff format --check .`; clean them before/at T7.
- **Next step** (on resume): (1) dispatch 08-export Test Execution (T6–T7), fixing the lint debt above during T7; (2) dispatch 08-export Verifier; (3) proceed to 09-api then 10-ui.
- **Blockers**: none (pending lint debt noted above)
- **Uncommitted files**: none (tree clean)
- **Branch**: main
