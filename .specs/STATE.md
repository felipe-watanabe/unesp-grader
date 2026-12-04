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

## Handoff

- **Feature**: all 10 features (`.specs/features/01-…-10-*/`)
- **Phase / Task**: Specify + Design + Tasks complete; Execute not started
- **Completed**: `spec.md` for all 10; `design.md` for 01-platform, 03-gateway, 06-evaluation, 09-api, 10-ui; `tasks.md` for all 10 — all validated (0 errors)
- **In-progress** (file:line): none
- **Test execution**: not started
- **Next step**: Begin Execute with `01-platform` Phase 1 (scaffolding), one atomic commit per task
- **Blockers**: none
- **Uncommitted files**: `README.md`, `AGENTS.md`, `.specs/**`, `local-docs/user-flow.md` (gitignored)
- **Branch**: main
