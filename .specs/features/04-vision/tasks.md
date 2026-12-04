# Vision Preprocessing Tasks

## Execution Protocol (MANDATORY -- do not skip)

Implement these tasks with the `tlc-spec-driven` skill: **activate it by name and follow its Execute flow and Critical Rules.** Do not search for skill files by filesystem path. The skill is the source of truth for the full flow (per-task cycle, sub-agent delegation, adequacy review, Verifier, discrimination sensor).

**If the skill cannot be activated, STOP and tell the user - do not proceed without it.**

---

**Design**: none — 04-vision is a Medium feature; no separate `design.md` is warranted. Design decisions are recorded inline below and in each task.

**Status**: Draft

---

## Inline design decisions

- **Module & API**: one module `src/vision/preprocessor.py` with six functions and two dataclasses (`ProcessedImage`, `ProcessedImageDataUrls`); `src/vision/__init__.py` is an empty package marker. Downstream (`src/pipeline/`, `src/api/`) imports via `from src.vision.preprocessor import normalize_image, image_to_data_url, pdf_to_data_urls`.
- **Output contract — DECIDED (return both)**: `normalize_image()` returns a `ProcessedImage` dataclass with `original: Image.Image` (EXIF-transposed + resized, colour preserved) and `enhanced: Image.Image` (grayscale CLAHE derivative of `original`). `pdf_to_data_urls()` returns a `ProcessedImageDataUrls` (original + enhanced Base64 data URLs) per page, in page order. Stage 1 OCR consumes the enhanced derivative; Stage 2 consumes the colour original.
- **Normalization pipeline order**: `ImageOps.exif_transpose` → proportional resize (longest edge ≤ 2048 px, never upscaling) produces `original`; `apply_clahe` on `original` produces `enhanced`. Both share identical dimensions/orientation.
- **CLAHE colour space**: `enhanced` is converted to grayscale (`mode "L"`) before `cv2.createCLAHE().apply()` and stays single-channel; `original` keeps its colour (mode unchanged). Grayscale CLAHE is deterministic (byte-identical across platforms, per the spec's Success Criteria) and targets faint handwriting. Colour-preserving L*a*b L-channel CLAHE is intentionally not used for the MVP.
- **PDF DPI — OPEN**: `rasterize_pdf` defaults to `dpi=200` (A4 ≈ 1654×2339 px, then normalized to the 2048 cap). The `dpi` parameter lets callers override without code change. 200 is a chosen default, not a spec-fixed value.
- **Encrypted/unreadable PDF**: `rasterize_pdf` raises `PdfRasterizationError` (a local `Exception` subclass) with a clear message naming the document via a `source` parameter; it catches `fitz` open/render failures and the `needs_pass` flag. The message is user-facing, so its text is pt-BR per `AGENTS.md`.
- **Data-URL format**: `image_to_data_url` defaults to PNG (lossless + deterministic → byte-identical output); JPEG is supported via the `format` parameter.
- **Determinism**: fixed CLAHE params (`clip_limit`, `tile_grid_size`), fixed PNG encoding, and fixed DPI keep a fixed input byte-identical across platforms.

## Test Coverage Matrix

> Generated from `AGENTS.md` (project guidelines: pytest + mypy + ruff; tests authored in every task, executed only in the final Test Execution phase) and the spec. Fixtures are small deterministic images generated with Pillow/NumPy, and tiny PDFs generated with `pymupdf` — no network, no real exam scans. No integration/e2e layer exists for this feature.

| Code Layer | Required Test Type | Coverage Expectation | Location Pattern | Run Command (used only in the Test Execution phase) |
| --- | --- | --- | --- | --- |
| Image normalization (`resize_longest_edge`, `apply_clahe`, `normalize_image`, `image_to_data_url`) | unit | VIS-01..04 1:1 to ACs + both listed edge cases (no-EXIF pass-through, no upscale) + determinism; `normalize_image` returns both original + enhanced; data URLs encode both colour and grayscale | `tests/test_preprocessor.py` | `pytest -q -m "not integration"` |
| PDF rasterization (`rasterize_pdf`, `pdf_to_data_urls`) | unit | VIS-05..07 1:1 to ACs + encrypted/unreadable error edge + page-order preservation; `pdf_to_data_urls` returns original + enhanced per page | `tests/test_preprocessor_pdf.py` | `pytest -q -m "not integration"` |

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

### Phase 1: Image normalization

**Worker profile**: judgement

The image pipeline: proportional resize, CLAHE contrast enhancement, the composition entry point (`ProcessedImage` with EXIF + resize original and CLAHE enhanced), and Base64 data-URL encoding. This is VIS-01..04.

```
T1 -> T2
T1 -> T3
T2 -> T3
T1 -> T4
```

### Phase 2: PDF rasterization

**Worker profile**: judgement

Page-by-page rasterization with a clear error for encrypted/unreadable documents, then the entry point that normalizes each page and returns ordered original + enhanced Base64 data URLs. This is VIS-05..07.

```
T5 -> T6
```

### Phase 3: Test Execution

**Worker profile**: test-execution

Reserved final phase. The only place tests are executed.

```
T7 -> T8
```

---

## Task Breakdown

### T1: Create `src/vision` package + `resize_longest_edge()`

**What**: Create the `src/vision` package marker and `resize_longest_edge()` — proportional resize so the longest edge is at most 2048 px, never upscaling.
**Where**: `src/vision/preprocessor.py`
**Depends on**: None
**Reuses**: 01-platform scaffolding (`pyproject.toml` with `pillow` dependency, `src/__init__.py`)
**Requirement**: VIS-02

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `src/vision/__init__.py` empty package marker exists
- [x] `MAX_EDGE_DEFAULT = 2048` module constant defined
- [x] `PREPROCESSOR_VERSION = "1"` module constant defined and importable via `from src.vision.preprocessor import PREPROCESSOR_VERSION` (consumed by 07-persistence's OCR cache key)
- [x] `resize_longest_edge(image: Image.Image, *, max_edge: int = MAX_EDGE_DEFAULT) -> Image.Image` returns a copy resized with `Image.Resampling.LANCZOS` (Pillow 13 spelling of `Image.LANCZOS`) so `max(width, height) == max_edge` when the input exceeds it, preserving aspect ratio
- [x] When the longest edge is already ≤ `max_edge`, the original image is returned unchanged (no upscaling)
- [x] Unit tests written (in `tests/test_preprocessor.py`, Pillow-generated fixtures): 6 test cases — oversized portrait → 2048 longest edge with preserved aspect; oversized landscape → 2048; square oversized → 2048×2048; already-≤2048 image unchanged (no upscale); exactly-2048 boundary unchanged; `PREPROCESSOR_VERSION` importable and equals `"1"` — compile, not executed
- [x] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [x] Test count: 6 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

---

### T2: Add `apply_clahe()` to `preprocessor.py`

**What**: `apply_clahe()` — the CLAHE contrast-enhanced grayscale derivative for faint handwriting.
**Where**: `src/vision/preprocessor.py`
**Depends on**: T1
**Reuses**: `src/vision/preprocessor.py` (module/package), `cv2`, `numpy`
**Requirement**: VIS-03

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `apply_clahe(image: Image.Image, *, clip_limit: float = 2.0, tile_grid_size: tuple[int, int] = (8, 8)) -> Image.Image` converts to `mode "L"`, runs `cv2.createCLAHE(clipLimit, tileGridSize).apply()` on the NumPy array, and returns a single-channel `Image.Image`
- [x] Output size equals input size; output mode is `"L"`
- [x] Deterministic: identical inputs yield byte-identical outputs
- [x] Unit tests written (in `tests/test_preprocessor.py`, NumPy/Pillow low-contrast fixtures): 4 test cases — contrast increases on a low-contrast grayscale input (histogram spread widens); output is `"L"` and same size; deterministic across two calls; accepts an RGB input (converts to L) — compile, not executed
- [x] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [x] Test count: 4 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

---

### T3: Add `normalize_image()` + `ProcessedImage` to `preprocessor.py`

**What**: `normalize_image()` and the `ProcessedImage` dataclass — the composition entry point returning both the normalized colour original and the grayscale CLAHE derivative.
**Where**: `src/vision/preprocessor.py`
**Depends on**: T1, T2
**Reuses**: `ImageOps.exif_transpose`, `resize_longest_edge` (T1), `apply_clahe` (T2)
**Requirement**: VIS-01, VIS-02, VIS-03

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `@dataclass(frozen=True)` `ProcessedImage` defined with `original: Image.Image` and `enhanced: Image.Image`
- [x] `normalize_image(image: Image.Image, *, max_edge: int = MAX_EDGE_DEFAULT) -> ProcessedImage` applies `ImageOps.exif_transpose` first, then `resize_longest_edge` to produce `.original`
- [x] `.enhanced` is `apply_clahe(.original)` — a grayscale `"L"` derivative; `.original` keeps its colour mode
- [x] `.original` and `.enhanced` share identical dimensions and orientation
- [x] An image with no EXIF metadata passes through the transpose step without rotation
- [x] Unit tests written (in `tests/test_preprocessor.py`, Pillow fixtures incl. an EXIF orientation tag set via `Image.Exif`): 5 test cases — EXIF orientation 6 → `.original` upright (dimensions swapped to the rotated orientation); no EXIF → no rotation; oversized input → `.original` capped at 2048 and `.enhanced` same dimensions; RGB input → `.original` stays `"RGB"` while `.enhanced` is `"L"`; `.enhanced` is a grayscale CLAHE derivative (mode `"L"`, same size as `.original`) — compile, not executed
- [x] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [x] Test count: 5 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

---

### T4: Add `image_to_data_url()` to `preprocessor.py`

**What**: `image_to_data_url()` — encode a single image (colour original or grayscale enhanced) as a Base64 data URL.
**Where**: `src/vision/preprocessor.py`
**Depends on**: T1
**Reuses**: `io.BytesIO`, `base64`, `PIL.Image`
**Requirement**: VIS-04 (covers both images — applied to `.original` and `.enhanced`)

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `image_to_data_url(image: Image.Image, *, format: str = "PNG") -> str` writes the image to an in-memory buffer and returns `f"data:image/{format.lower()};base64,{b64}"`
- [x] Default format PNG; JPEG is honoured when `format="JPEG"` (yields the `data:image/jpeg;base64,` prefix)
- [x] Encodes both a colour (`"RGB"`) image and a grayscale (`"L"`) image correctly
- [x] Deterministic: the same image yields an identical data-URL string
- [x] Unit tests written (in `tests/test_preprocessor.py`): 5 test cases — returns a string with the `data:image/png;base64,` prefix; colour base64 payload decodes to a PNG that Pillow reopens with identical size/pixels; grayscale `"L"` image decodes and reopens as `"L"`; `format="JPEG"` → `data:image/jpeg;base64,` prefix and a decodable JPEG; deterministic across two calls — compile, not executed
- [x] Build gate passes: `python -m compileall -q src tests && mypy src tests && pytest --collect-only -q`
- [x] Test count: 5 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: build

---

### T5: Add `rasterize_pdf()` + `PdfRasterizationError` to `preprocessor.py`

**What**: `rasterize_pdf()` — rasterize each PDF page to a separate `Image.Image` via `pymupdf`, raising a clear `PdfRasterizationError` for encrypted/unreadable documents.
**Where**: `src/vision/preprocessor.py`
**Depends on**: T1
**Reuses**: `pymupdf` (`fitz`), `PIL.Image`
**Requirement**: VIS-05, VIS-08

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `PdfRasterizationError(Exception)` defined in `preprocessor.py` with a clear pt-BR message naming the `source` document
- [x] `rasterize_pdf(data: bytes, *, dpi: int = 200, source: str = "PDF") -> list[Image.Image]` opens the document with `fitz.open(stream=data, filetype="pdf")`, renders each page with `page.get_pixmap(dpi=dpi)`, and returns one `Image.Image` per page in page order
- [x] A document with `needs_pass == True` (encrypted) or any `fitz` open/render failure raises `PdfRasterizationError`
- [x] `MAX_RASTERIZE_DIMENSION` and `MAX_RASTERIZE_PIXELS` module constants defined; before `page.get_pixmap`, each page's dimensions (via `page.rect`) are checked and a page exceeding either cap raises `PdfRasterizationError` (no oversized rasterization)
- [x] Unit tests written (in `tests/test_preprocessor_pdf.py`, PDFs generated in-test with `fitz`, no network): 8 test cases — single-page PDF → list of length 1; two-page PDF → list of length 2 with distinct images; page pixel dimensions match the requested `dpi` (within tolerance); encrypted PDF (saved with `fitz` encryption) raises `PdfRasterizationError`; corrupt bytes raise `PdfRasterizationError`; a page exceeding `MAX_RASTERIZE_DIMENSION`/`MAX_RASTERIZE_PIXELS` raises `PdfRasterizationError` before rasterization; a page exactly at the 8000 px dimension cap is accepted; a page one point over the cap is rejected — compile, not executed
- [x] Compile gate passes: `python -m compileall -q src tests && mypy src tests`
- [x] Test count: 8 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: compile

---

### T6: Add `pdf_to_data_urls()` + `ProcessedImageDataUrls` to `preprocessor.py`

**What**: `pdf_to_data_urls()` and the `ProcessedImageDataUrls` dataclass — the PDF entry point: rasterize, normalize each page, and return both the original and enhanced data URLs per page in page order.
**Where**: `src/vision/preprocessor.py`
**Depends on**: T5, T3, T4
**Reuses**: `rasterize_pdf` (T5), `normalize_image` (T3), `image_to_data_url` (T4)
**Requirement**: VIS-06, VIS-07

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `@dataclass(frozen=True)` `ProcessedImageDataUrls` defined with `original: str` and `enhanced: str`
- [x] `pdf_to_data_urls(data: bytes, *, dpi: int = 200) -> list[ProcessedImageDataUrls]` rasterizes via `rasterize_pdf`, runs `normalize_image` on each page, encodes `.original` and `.enhanced` via `image_to_data_url`, and returns the list in page order
- [x] Each `.original` and `.enhanced` is a `data:image/...;base64,` string; list length equals the page count
- [x] Propagates `PdfRasterizationError` from `rasterize_pdf` without swallowing
- [x] Unit tests written (in `tests/test_preprocessor_pdf.py`, multi-page PDFs generated in-test with `fitz`, no network): 6 test cases — two-page PDF → 2 `ProcessedImageDataUrls` in page order (page-1 marker appears in the first element's `.original`); each `.original` has the `data:image/...;base64,` prefix; each `.enhanced` has the `data:image/...;base64,` prefix; each decoded `.original` is normalized (longest edge ≤ 2048) and colour-preserved (`"RGB"`); each decoded `.enhanced` is grayscale `"L"` (CLAHE applied); encrypted PDF propagates `PdfRasterizationError` — compile, not executed
- [x] Build gate passes: `python -m compileall -q src tests && mypy src tests && pytest --collect-only -q`
- [x] Test count: 6 test cases declared (no silent deletions)

**Tests**: unit
**Gate**: build

---

### T7: Run unit tests and fix failures

**What**: Execute the unit suite; triage and fix every failure.
**Where**: project test suite (fixes touch only files implicated by a failure)
**Depends on**: T6
**Reuses**: Gate Check Commands (`test-unit`)

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `pytest -q -m "not integration"` exits 0
- [x] Executed count matches the 34 unit tests authored (6 + 4 + 5 + 5 + 8 + 6), no deletions or skips
- [x] Each fix is its own atomic commit; no test weakened, skipped, or deleted

**Tests**: run-only
**Gate**: test-unit

---

### T8: Full-suite run and count reconciliation

**What**: Run the full suite plus lint once; reconcile executed vs authored counts.
**Where**: project test suite
**Depends on**: T7
**Reuses**: Gate Check Commands (`test-all`)

**Tools**:
- MCP: NONE
- Skill: NONE

**Done when**:

- [x] `pytest -q && ruff check . && ruff format --check .` exits 0
- [x] Executed count = 34 (total authored across dev tasks); every skip justified

**Tests**: run-only
**Gate**: test-all

---

## Phase Execution Map

```
Phase 1 → Phase 2 → Phase 3 (Test Execution)

Phase 1:  T1 -> T2
          T1 -> T3
          T2 -> T3
          T1 -> T4
Phase 2:  T5 -> T6
Phase 3:  T7 -> T8
```

Execution is strictly sequential - there is no intra-phase parallelism. A single agent works one task at a time, in order.

---

## Diagram-Definition Cross-Check

| Task | Depends On (task body) | Diagram Shows | Status |
| --- | --- | --- | --- |
| T1 | None | (start) | ✅ Match |
| T2 | T1 | T1 → T2 | ✅ Match |
| T3 | T1, T2 | T1 → T3, T2 → T3 | ✅ Match |
| T4 | T1 | T1 → T4 | ✅ Match |
| T5 | T1 | (cross-phase, not drawn) | ✅ Match |
| T6 | T5, T3, T4 | T5 → T6 (T3, T4 cross-phase) | ✅ Match |
| T7 | T6 | (cross-phase, not drawn) | ✅ Match |
| T8 | T7 | T7 → T8 | ✅ Match |

---

## Test Co-location Validation

| Task | Code Layer Created/Modified | Matrix Requires | Task Says | Status |
| --- | --- | --- | --- | --- |
| T1: `resize_longest_edge` | image normalization | unit | unit | ✅ OK |
| T2: `apply_clahe` | image normalization | unit | unit | ✅ OK |
| T3: `normalize_image` + `ProcessedImage` | image normalization | unit | unit | ✅ OK |
| T4: `image_to_data_url` | image normalization | unit | unit | ✅ OK |
| T5: `rasterize_pdf` | PDF rasterization | unit | unit | ✅ OK |
| T6: `pdf_to_data_urls` + `ProcessedImageDataUrls` | PDF rasterization | unit | unit | ✅ OK |
| T7 | (no code layer) | run-only | run-only | ✅ OK |
| T8 | (no code layer) | run-only | run-only | ✅ OK |
