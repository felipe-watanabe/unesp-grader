# 10-ui Validation

**Date**: 2026-12-04
**Spec**: `.specs/features/10-ui/spec.md`
**Diff range**: `4296c3a..c34d3b0` (HEAD)
**Verifier**: independent sub-agent (author ≠ verifier)

---

## Validation: 10-ui — PASS ✅

**Result**: ✅ PASS

---

## Task Completion

| Task | Status | Notes |
| ---- | ------ | ----- |
| T1  | ✅ Done | `models.py` wire-mirror dataclasses (20 tests) |
| T2  | ✅ Done | `ApiClient` core + `ApiError` + `health()` (7 tests) |
| T3  | ✅ Done | `filter_empty_lines` (4 tests) |
| T4  | ✅ Done | `transcribe()` (6 tests) |
| T5  | ✅ Done | `evaluate()` (6 tests) |
| T6  | ✅ Done | `list_history`/`get_history`/`export_report` (6 tests) |
| T7  | ✅ Done | `app.py` response/transcribe/edit (declarative, no test layer) |
| T8  | ✅ Done | `app.py` statement 3-mode + checklist (declarative) |
| T9  | ✅ Done | `app.py` answer-key/max_score/evaluate/results (declarative) |
| T10 | ✅ Done | `app.py` export + history selector (declarative) |
| T11 | ✅ Done | import-boundary architectural test (3 tests) |
| T12 | ✅ Done | `pytest -q -m "not integration"` green (333 unit) |
| T13 | ✅ Done | `pytest -q` + `ruff check` + `ruff format --check` green |

UI-10 (essay mode) is **deferred** per `AGENTS.md` ("Question grading is the MVP") and `tasks.md` — the mode selector renders **Redação UNESP** disabled; no essay-evaluate call or `proposta_texto` input is built. This is intentional, not a gap.

---

## Spec-Anchored Acceptance Criteria

| Criterion (WHEN X THEN Y) | Spec-defined outcome | `file:line` + assertion | Result |
| ------------------------- | -------------------- | ----------------------- | ------ |
| UI-01: connect exclusively to `API_BASE_URL` (default `http://127.0.0.1:8000/api/v1`) via httpx; wire shapes 1:1 + strict `from_dict` | loopback default; arg > env > default precedence; `KeyError` on missing wire field | `src/ui/api_client.py:27` `DEFAULT_API_BASE_URL`; `:82` `base_url or os.environ.get("API_BASE_URL") or DEFAULT_API_BASE_URL`; `tests/test_ui_api_client.py:34-36` `== "http://127.0.0.1:8000/api/v1"` + `startswith("http://127.0.0.1")`; `:46` env override; `:56` arg override; `tests/test_ui_models.py:382` `pytest.raises(KeyError)` | ✅ PASS |
| UI-01/07/11: wire-mirror `to_dict` 1:1 with 09-api field names incl. pt-BR (`linhas`/`numero`/`texto`/`total_linhas_validas`/`observacoes_visuais`) | exact dict equality | `tests/test_ui_models.py:53` `to_dict() == {"numero": 7, "texto": ...}`; `:73-80` nested `linhas`+totals+notes; `:366-377` `EvaluationRequest.to_dict()` full envelope with `None` optionals | ✅ PASS |
| UI-02: pt-BR user-facing strings + `ApiError` pt-BR + unreachable message | pt-BR constants, verbatim `detail`, generic fallback | `src/ui/api_client.py:28-31` `UNREACHABLE_MESSAGE`/`GENERIC_ERROR_MESSAGE`; `tests/test_ui_api_client.py:99` `== "Serviço indisponível."`; `:117` `== GENERIC_ERROR_MESSAGE`; `:135` `== UNREACHABLE_MESSAGE`; `app.py` pt-BR static read (see below) | ✅ PASS |
| UI-03: upload response files + statement (text/file/embedded) → transcribe + editable lines; `transcribe` multipart `document_type` + multi-`files` | `POST /transcribe` with `data={"document_type":...}` + repeated `files` parts in order | `src/ui/api_client.py:107-114`; `tests/test_ui_api_client.py:217` `b'name="document_type"' in body` + `:220` `filename="resposta.pdf"`; `:247` `body.count(b'name="files"') == 2` + ordered content | ✅ PASS |
| UI-04: detected questions → checklist + confirm which to grade | `statement` transcription parses `questions` list; one checkbox per question | `src/ui/models.py:39-46` `DetectedQuestion`; `tests/test_ui_api_client.py:278-281` `[q.label] == ["1","2"]`; `app.py:260-282` `_render_question_checklist` checkbox per question | ✅ PASS |
| UI-05: answer key → editable transcription alongside response | `document_type="answer_key"` transcribed like response, editable | `tests/test_ui_api_client.py:301-302` `document_type == "answer_key"` + `linhas[0].texto`; `app.py:285-326` answer-key uploader + two-column editors | ✅ PASS |
| UI-06: per-question `max_score` entry | `ConfirmedQuestion` serializes `{label, statement, max_score}` | `tests/test_ui_models.py:137` `== {"label":"1","statement":"Enunciado.","max_score":4.0}`; `tests/test_ui_api_client.py:507-510` two-item `questions` array; `app.py:340-347` `st.number_input` per confirmed question | ✅ PASS |
| UI-07: evaluate → per-question step feedback, partial credit, score; IF no key → AI-derived answer | nested `EvaluationResponse` parse; `ai_derived` → non-null `derived_answer` | `src/ui/api_client.py:116-118`; `tests/test_ui_api_client.py:540-544` nested result; `:578-579` `key_source == "ai_derived"` + `derived_answer == "A resposta correta é 42."`; `app.py:533-549` `_render_question_result` (steps + derived answer) | ✅ PASS |
| UI-08: download button hits `/api/v1/history/{record_id}/export` | content bytes + media type + filename; `md` default `relatorio.md` | `src/ui/api_client.py:128-134`; `tests/test_ui_api_client.py:715-717` `content == b"%PDF-1.4 relatorio"` + `application/pdf` + `relatorio-42.pdf`; `:739-741` `text/markdown` + `relatorio.md`; `app.py:438-460` `st.download_button` per format | ✅ PASS |
| UI-09: no `src/ui/` module imports backend packages (`core`/`gateway`/`vision`/`pipeline`/`db`/`export` + `api`/`cli`) | zero violations via `ast` walk | `tests/test_ui_import_boundary.py:49-53` modules exist; `:56-58` `_violations(BACKEND_PACKAGES) == []`; `:61-63` `_violations(SERVICE_PACKAGES) == []` | ✅ PASS |
| UI-10: essay mode | **DEFERRED** (not required) | `app.py:107-117` mode radio with `disabled=True`; no essay-evaluate call | ⏭️ Deferred |
| UI-11: history select → retrieve + display transcription & results | `list_history`/`get_history` parse; 404 → pt-BR `detail` | `src/ui/api_client.py:120-126`; `tests/test_ui_api_client.py:645-646` two items; `:663-670` full record; `:688` `== "Registro não encontrado."`; `app.py:475-516` selector + record render | ✅ PASS |

**Status**: ✅ All in-scope ACs covered (UI-01..09, UI-11). UI-10 deferred by design.

### `app.py` pt-BR / safety static read (declarative, `Tests: none`)

- **pt-BR only**: every `st.*` string is pt-BR — `page_title="Corretor UNESP"`, mode options `"Questão Dissertativa"`/`"Redação UNESP"`, labels `"Resposta do aluno"`, `"Enunciado"`, `"Espelho de resposta (opcional)"`, `"Avaliar"`, `"Baixar relatório"`, `"Histórico"`, health badge `"Servidor operacional"`/`"Servidor com degradação"`. English appears only in code identifiers, docstrings, comments, and internal `STATE_*` keys (never rendered).
- **Essay disabled**: `src/ui/app.py:115` `disabled=True` on the mode radio (Redação UNESP captioned "Disponível em uma versão futura.").
- **No HTML injection**: all `st.markdown` of untrusted content passes `unsafe_allow_html=False` (`app.py:526,529,544,547,549`); no `unsafe_allow_html=True` anywhere (grep-confirmed).
- **No traceback**: `_call` (`app.py:90-99`) and `_render_health_badge` (`app.py:123-142`) catch `ApiError` (and a bare `Exception` fallback) and render `st.error`; no `st.exception`/`traceback` usage (grep-confirmed).

---

## Edge Cases

- [x] **Backend unreachable → pt-BR connection error with health-badge state, not a traceback**: `tests/test_ui_api_client.py:121-136` (`httpx.ConnectError` → `ApiError(UNREACHABLE_MESSAGE)`); `app.py:123-142` `_render_health_badge` catches `ApiError` → `st.error(error.message)`.
- [x] **Line edited to empty → excluded from submission**: `src/ui/api_client.py:57-59` `filter_empty_lines` (`.strip()` non-empty); `tests/test_ui_api_client.py:139-171` (blank + whitespace-only dropped, order/`numero` preserved); wired in `app.py:418-424` `_build_transcription`.
- [x] **No question confirmed → evaluate disabled + pt-BR prompt**: `app.py:348-351` `st.warning("Confirme pelo menos uma questão para habilitar a avaliação.")`; `app.py:360` `disabled=not can_evaluate` (and `can_evaluate` requires `bool(confirmed)` at `app.py:354-359`).

---

## Discrimination Sensor

Sensor ran in an isolated git worktree (`/tmp/opencode/ui-sensor` at HEAD), mutations applied to scratch copies, then discarded via `git worktree remove --force`. Real tree `git status --porcelain` was empty before and after.

| Mutation | File:line | Description | Killed? |
| -------- | --------- | ----------- | ------- |
| 1 | `src/ui/models.py:32` | `from_dict` uses `data.get("status")` → silently returns partial object instead of `KeyError` | ✅ Killed |
| 2 | `src/ui/api_client.py:82` | `ApiClient` drops `os.environ.get("API_BASE_URL")` → ignores env | ✅ Killed |
| 3 | `src/ui/api_client.py:97` | `health()` maps connect error to `GENERIC_ERROR_MESSAGE` instead of `UNREACHABLE_MESSAGE` | ✅ Killed |
| 4 | `src/ui/api_client.py:59` | `filter_empty_lines` drops `.strip()` → keeps whitespace-only lines | ✅ Killed |
| 5 | `src/ui/api_client.py:111` | `transcribe` omits the `document_type` form field | ✅ Killed |
| 6 | `src/ui/models.py:278` | `EvaluationRequest.to_dict` filters `None` → optionals serialized as missing instead of `null` | ✅ Killed |
| 7 | `src/ui/models.py:106` | `QuestionResult.from_dict` forces `derived_answer=None` → drops `ai_derived` answer | ✅ Killed |
| 8 | `src/ui/api_client.py:132` | `export_report` fallback filename hard-coded `.pdf` → wrong for `md` | ✅ Killed |
| 9 | `src/ui/models.py` (injected) | `import src.db` added to a `src/ui` module → boundary test must flag it | ✅ Killed |

**Sensor depth**: lightweight (9 behavior-level mutations — exceeds the default 1-3 for high-risk boundary/evaluation paths).
**Result**: 9/9 killed — PASS ✅. Isolation verified (`git status --porcelain` clean post-removal).

---

## Code Quality

| Principle | Status |
| --------- | ------ |
| Minimum code | ✅ |
| Surgical changes | ✅ (only `src/ui/*` + `tests/test_ui_*` touched) |
| No scope creep | ✅ (essay mode correctly deferred) |
| Matches patterns | ✅ (mirrors `09-api` wire contract by value; `ast` walk matches design B1) |
| Spec-anchored outcome check (asserted values match spec) | ✅ |
| Per-layer Coverage Expectation met (domain 1:1 ACs; client covers happy + edge + error) | ✅ |
| Every test maps to a spec requirement — no unclaimed tests | ✅ |
| Documented guidelines followed: `AGENTS.md` (pytest+mypy+ruff; loopback; pt-BR; import boundary) | ✅ |

---

## Test Execution

- **Command**: `uv run pytest -q && uv run ruff check . && uv run ruff format --check .`
- **Result**: **406 passed, 0 failed, 0 skipped** (full suite).
- **Breakdown**: `pytest -q -m "not integration"` → 333 passed (unit); `pytest -q -m integration` → 73 passed.
- **Ruff**: `ruff check .` → "All checks passed!"; `ruff format --check .` → "58 files already formatted".
- **Tests authored for 10-ui**: 52 = 20 (`test_ui_models.py`) + 29 (`test_ui_api_client.py`) + 3 (`test_ui_import_boundary.py`); all 52 collected and green (`pytest --collect-only` on the three files → 52).
- **Executed == authored**: ✅ 52 present, no deletions, no skips.
- **Test count before/after**: not separately re-derived here; the feature's 52 unit tests are additive and the suite reconciles (406 total = 333 unit + 73 integration).

---

## Summary

**Overall**: ✅ Ready

**Spec-anchored check**: 9/9 in-scope ACs matched spec outcome (UI-01..09, UI-11); UI-10 deferred by design; 3/3 edge cases handled.

**Sensor**: 9/9 mutations killed.

**Test execution**: 406 passed (333 unit + 73 integration); ui-authored 52 present.

**What works**: loopback-only `ApiClient` with arg/env/default precedence; strict 1:1 wire mirror (pt-BR field names) with loud `KeyError` on drift; pt-BR `ApiError` mapping incl. unreachable/generic; multipart `document_type` + multi-`files` transcribe; question detection → confirmation checklist; answer-key editable transcription; per-question `max_score`; nested `EvaluationResult` parse with `ai_derived` answer; export content/media/filename; history list/get; and the `ast`-walk import-boundary test over the 8 forbidden packages.

**Issues found**: none.

**Next steps**: none — feature is validated. (Recommended traceability: mark UI-01..09, UI-11 `✅ Verified` and UI-10 `Deferred` in `spec.md`.)
