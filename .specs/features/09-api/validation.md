# 09-api Validation

**Date**: 2026-12-04
**Spec**: `.specs/features/09-api/spec.md`
**Diff range**: `f605dce..HEAD` (5430bb5)
**Verifier**: independent sub-agent (author ≠ verifier)

---

## Task Completion

| Task | Status  | Notes |
| ---- | ------- | ----- |
| T1   | ✅ Done | `HealthResponse` + `ErrorResponse` |
| T2   | ✅ Done | `TranscriptionResponse` |
| T3   | ✅ Done | `ConfirmedQuestion` + `EvaluationRequest` + `EvaluationResponse` |
| T4   | ✅ Done | history schemas |
| T5   | ✅ Done | loopback constants + `validate_image_dimensions` + `ImageValidationError` |
| T6   | ✅ Done | `router` + `GET /health` |
| T7   | ✅ Done | `create_app` + CORS + 413 + handlers + DI |
| T8   | ✅ Done | `POST /transcribe` |
| T9   | ✅ Done | `POST /evaluate` |
| T10  | ✅ Done | `GET /history` |
| T11  | ✅ Done | `GET /history/{record_id}` |
| T12  | ✅ Done | `GET /history/{record_id}/export` |
| T13  | ✅ Done | unit suite green (27) |
| T14  | ✅ Done | integration suite green (34) |
| T15  | ✅ Done | full suite + lint green (61) |

All 15 tasks marked done; none blocked or partial.

---

## Spec-Anchored Acceptance Criteria

| Criterion (WHEN X THEN Y) | Spec-defined outcome | `file:line` + assertion | Result |
| ------------------------- | -------------------- | ----------------------- | ------ |
| API-01: bind `127.0.0.1:8000`, never `0.0.0.0` | `HOST == "127.0.0.1"`, `PORT == 8000` | `src/api/main.py:29-30` (`HOST`/`PORT`), `:186` (`uvicorn.run(app, host=HOST, port=PORT)`); `tests/test_api_safety.py:21-24` — `assert main.HOST == "127.0.0.1"` / `assert main.PORT == 8000` | ✅ PASS |
| API-02: CORS allowlist = exactly the two UI origins | external origin denied; both UI origins granted | `src/api/main.py:33` (`ALLOWED_ORIGINS`), `:152-157`; `tests/test_api_app.py:31-34` (no `access-control-allow-origin` for `evil.example.com`), `:37-48` (allow both UI origins) | ✅ PASS |
| API-03: `GET /health` → status, masked provider (zero raw keys), keyring, DB | 4 fields; no secret-bearing field/value | `src/api/routes.py:74-90`; `tests/test_api_routes_health.py:30-40` (four fields), `:43-68` (`secret not in response.text` + no `*_key`/token/secret field), `:71-87` (ok↔degraded), `:90-102` (provider name only) | ✅ PASS |
| API-04: body > cap → 413 | HTTP 413 + pt-BR `detail` | `src/api/main.py:69-89` (`BodySizeLimitMiddleware`); `tests/test_api_app.py:51-62` — `assert response.status_code == 413` and `== {"detail": "Arquivo muito grande."}` | ✅ PASS |
| API-05: dimension cap + `PIL.Image.MAX_IMAGE_PIXELS` guard | over-cap/bomb images rejected | `src/api/main.py:37-40` (MAX_IMAGE_PIXELS guard), `:47-66` (`validate_image_dimensions`); `tests/test_api_safety.py:33-55` (in-cap passes, over-cap raises, non-image raises, bomb raises) | ✅ PASS |
| API-06: `POST /transcribe` rasterize→cache→OCR→store→return | multi-file, in order; cache hit skips OCR; document persisted | `src/api/routes.py:114-178`; `tests/test_api_routes_transcribe.py:90-104` (image), `:107-119` (PDF), `:122-139` (two files merge in order), `:173-185` (`fake_client.calls == 1` across two identical uploads) | ✅ PASS |
| API-07: statement → detected questions | `questions` populated (labels + text) | `src/api/routes.py:172` (`detect_questions` when `statement`); `tests/test_api_routes_transcribe.py:142-155` — `[q["label"] ...] == ["1"]` | ✅ PASS |
| API-08: answer key transcribed like response (editable lines) | line-by-line editable `Transcription` | `src/api/routes.py:114-178` (same code path); `tests/test_api_routes_transcribe.py:158-170` — `document_type == "answer_key"` + line text asserted | ✅ PASS |
| API-09: `POST /evaluate` per-question results + persist | N questions → N `QuestionResult`s | `src/api/routes.py:195-281`; `tests/test_api_routes_evaluate.py:133-149` — `[r["label"] ...] == ["1","2"]`, `[r["score"] ...] == [1.0,1.0]`, `total_max_score == 5.0`, `fake_client.calls == 2` | ✅ PASS |
| API-10: missing/`<=0` `max_score` → 400 | HTTP 400 + pt-BR `detail` | `src/api/schemas.py:45-49` (validator), `src/api/main.py:112-131` (422→400 mapping); `tests/test_api_routes_evaluate.py:152-181` — `== "Informe a pontuação máxima da questão."`; unit `tests/test_api_schemas.py:193-203` | ✅ PASS |
| API-11: unsupported answer-key kind → 400 | HTTP 400 + pt-BR `detail` | `src/api/routes.py:212-216` (`kind != "answer_key"`); `tests/test_api_routes_evaluate.py:184-199` — `== "Tipo de espelho de correção não suportado."` | ✅ PASS |
| API-12: export `pdf`/`md` stream | 200, correct media type + body | `src/api/routes.py:346-378`; `tests/test_api_routes_export.py:99-107` (`application/pdf` + `%PDF`), `:110-121` (`text/markdown` + non-empty), `:124-131` (bad format 400), `:134-139` (unknown 404) | ✅ PASS |
| API-14: history list + get | list newest-first; get full record with matched sections + results | `src/api/routes.py:284-343`; `tests/test_api_routes_history.py:102-114` (`[id] == [second, first]`), `:117-122` (empty `[]`), `:125-154` (documents + questions + results), `:157-162` (404) | ✅ PASS |

**Status**: ✅ All 13 ACs (API-01..12, API-14) covered. API-13 (essay) is deferred per `AGENTS.md` — correctly not built.

---

## Edge Cases

- [x] **Non-decodable upload → 400.** `src/api/main.py:47-66` (`validate_image_dimensions`) + exception handler `:169-174`; `tests/test_api_routes_transcribe.py:188-197` — `== {"detail": "Documento inválido ou ilegível."}`.
- [x] **Unknown `record_id` → 404.** `src/api/routes.py:341-342` (history), `:355-356` (export), `:203-204` (evaluate doc); `tests/test_api_routes_history.py:157-162`, `tests/test_api_routes_export.py:134-139`, `tests/test_api_routes_evaluate.py:242-247`.
- [x] **Statement with no enumeration → single unlabeled question.** Reused `src/pipeline/questions.py:50-82` (`detect_questions`, invoked at `routes.py:172`); covered by `tests/test_questions.py:131-142` (`label == ""`, single question). Cross-feature reuse from 05 — correctly not re-implemented.

---

## Discrimination Sensor

Run in an isolated `git worktree` (`/tmp/opencode/scratch-09-api`) at HEAD; mutations applied to the scratch only, tests run via the venv interpreter with `PYTHONPATH` pointed at the scratch so `src` resolves to the mutated copy. Real worktree untouched (`git status --porcelain` empty before and after).

| # | Mutation | File:line | Description | Killed? |
| - | -------- | --------- | ----------- | ------- |
| 1 | `HOST = "0.0.0.0"` | `src/api/main.py:29` | Loopback constant flipped to wildcard | ✅ Killed (`test_api_safety.py:21`) |
| 2 | `ALLOWED_ORIGINS` + third origin | `src/api/main.py:33` | CORS allowlist widened | ✅ Killed (`test_api_app.py:31`) |
| 3 | `gateway_provider = get_settings().gateway_api_key` | `src/api/routes.py:87` | Health leaks raw key as provider | ✅ Killed (`test_api_routes_health.py:43`) |
| 4 | `length > MAX_BODY_BYTES * 1000` | `src/api/main.py:84` | 413 middleware passes oversized bodies | ✅ Killed (`test_api_app.py:51`) |
| 5 | `max(...) > max_dimension * 1000` | `src/api/main.py:65` | Dimension guard accepts over-cap images | ✅ Killed (`test_api_safety.py:38`) |
| 6 | drop `max_score` branch in `_request_validation_detail` | `src/api/main.py:117` | 400 detail loses pt-BR `max_score` message | ✅ Killed (`test_api_routes_evaluate.py:152`) |
| 7 | `if True:` (always OCR) | `src/api/routes.py:159` | Transcribe skips the OCR cache | ✅ Killed (`test_api_routes_transcribe.py:173`) |
| 8 | `document_id = 0` | `src/api/routes.py:170` | Transcribe fails to store the document | ✅ Killed (`test_api_routes_transcribe.py:90`) |
| 9 | `if False:` on answer-key kind check | `src/api/routes.py:212` | Evaluate accepts unsupported key kind | ✅ Killed (`test_api_routes_evaluate.py:184`) |
| 10 | `if False and response_document is None` | `src/api/routes.py:203` | Unknown response document no longer 404 | ✅ Killed (`test_api_routes_evaluate.py:242`) |
| 11 | `if format == "md":` (swap) | `src/api/routes.py:376` | Export swaps PDF/MD branches | ✅ Killed (`test_api_routes_export.py:99`) |
| 12 | `format: str` (Literal dropped) | `src/api/routes.py:350` | Export accepts unknown format | ✅ Killed (`test_api_routes_export.py:124`) |
| 13 | `reversed(...)` list_sessions | `src/api/routes.py:294` | History lists oldest-first | ✅ Killed (`test_api_routes_history.py:102`) |
| 14 | `response_sections = {q.label: "" ...}` | `src/api/routes.py:228` | Server-side section matching replaced by empty sections | ✅ Killed (`test_api_routes_evaluate.py:133` — score 1.0→0.0, `calls` 2→0) |

**Sensor depth**: lightweight+ (14 behavior-level mutations across all four source files, exceeding the ≥5 P0 threshold).
**Result**: 14/14 killed, 0 survived — PASS ✅

Note on #14: the kill is a genuine value assertion — an empty `response_section` short-circuits `grade_questions` to a zero-score result with no model call (`src/pipeline/evaluator.py:272`), so the observed `score` (1.0→0.0) and `fake_client.calls` (2→0) both change. A finer "swap two non-empty sections" mutation would not be caught here (the fake grader returns fixed scores), but the underlying label-matching logic is independently unit-tested in `tests/test_questions.py` (05). Residual risk is low; no action required.

---

## Code Quality

| Principle | Status |
| --------- | ------ |
| Minimum code | ✅ — thin orchestration layer; no re-implementation of pipeline/vision/db/export logic |
| Surgical changes | ✅ — diff touches only `src/api/*`, `tests/test_api_*.py`, and `tasks.md` status |
| No scope creep | ✅ — essay endpoint (API-13) correctly not built |
| Matches patterns | ✅ — reuse of 02/04/05/06/07/08 via imports, no circular import (`main` imports `routes` one-way) |
| Spec-anchored outcome check | ✅ — all asserted values match spec outcomes (status codes, pt-BR details, CORS header, score values) |
| Per-layer coverage (domain 1:1; routes happy+edge+error) | ✅ — schemas/helpers unit; every route has happy + edge + error integration test |
| Every test maps to a spec requirement | ✅ — each test docstring cites its API-xx / edge case |
| Documented guidelines followed | `AGENTS.md` (loopback, import boundary, zero credentials, pt-BR) |

---

## Test Execution

- **Command**: `uv run pytest -q && uv run ruff check . && uv run ruff format --check .`
- **Result**: `354 passed, 0 failed, 0 skipped` in 5.19s; `ruff check` all passed; `ruff format --check` 51 files already formatted.
- **Breakdown**: 281 unit (`pytest -m "not integration"`) + 73 integration (`pytest -m integration`).
- **Tests authored (api)**: 61 = 27 unit (T1:4 + T2:4 + T3:8 + T4:5 + T5:6) + 34 integration (T6:4 + T7:7 + T8:8 + T9:7 + T10:2 + T11:2 + T12:4). Collected: 61 (`test_api_*` files).
- **Repo total before feature**: 293 (354 − 61). **After**: 354. **Delta**: +61.
- **Skipped**: none. **Failures**: none.

---

## Summary

**Overall**: ✅ Ready

**Spec-anchored check**: 13/13 ACs matched spec outcome; 3/3 edge cases handled (1 via 05 reuse); 0 spec-precision gaps flagged as blocking.

**Sensor**: 14/14 mutations killed.

**Test execution**: 354 passed (281 unit + 73 integration); api's 61 authored all present and green.

**What works**: loopback-only bind with a non-`0.0.0.0` constant; two-origin CORS allowlist; masked health; 413 body cap; decompression-bomb + 8000px dimension guard; multi-file transcribe with whole-document OCR cache and statement question detection; answer-key editable transcription; per-question evaluation with server-side section matching and 400/404 error mapping; history list/get newest-first with matched sections; PDF/Markdown export with format validation.

**Minor note (non-blocking)**: `src/api/main.py:37-40` defines `MAX_IMAGE_PIXELS = 50_000_000` but only assigns it to `Image.MAX_IMAGE_PIXELS` when Pillow's default is `None` — which never happens (Pillow defaults to ~89.5M). The AC is still satisfied (Pillow's `MAX_IMAGE_PIXELS` guard is enforced, and `validate_image_dimensions` converts `DecompressionBombWarning` to an error; the hard 8000px dimension cap is the operative limit), but the 50M constant is effectively inert. Cosmetic, not a functional gap.

**Next steps**: none — feature ready.
