# Document Input & Preprocessing Specification

## Problem Statement

Exam answers and answer keys arrive as photos, scans, or PDFs, in arbitrary orientation and often with faint handwriting or dense tables. The pipeline needs a deterministic preprocessor that rasterizes PDFs to page images and normalizes every page's orientation, size, and contrast before transcription and multimodal grading.

## Goals

- [ ] Rasterize PDF documents into page images deterministically.
- [ ] Normalize orientation, size, and contrast of every page image.
- [ ] Return page images as Base64 data URLs suitable for multimodal model payloads.

## Out of Scope

| Feature | Reason |
| --- | --- |
| PDF text-layer extraction | We rasterize pages and pass images; extracting embedded text is not required |
| Deskewing / perspective correction | Not required for the MVP pipeline |
| Line / text segmentation | Transcription handles layout, not preprocessing |

## Assumptions & Open Questions

| Assumption / decision | Chosen default | Rationale | Confirmed? |
| --- | --- | --- | --- |
| PDF-to-image reader | `pymupdf` (fitz) | Reliable pure-Python wheel with no system libraries; rasterizes pages at a chosen DPI | y |
| CV stack | `Pillow` plus `opencv-python-headless` | Headless build avoids `libGL.so.1` and GUI runtime issues on Linux | y |
| Longest-edge cap | 2048 px, proportional | The initial spec names 2048 px as the resize target | y |
| Contrast method | CLAHE via `cv2` | CLAHE handles faint handwriting better than global equalization | y |

**Open questions:** none - all resolved or logged above.

## User Stories

### P1: Normalize an image ⭐ MVP

**User Story**: As the transcription pipeline, I want a normalized image so OCR gets an upright, bounded, high-contrast input.

**Why P1**: Transcription quality depends directly on this step.

**Acceptance Criteria**:

1. WHEN an image carries EXIF orientation metadata THEN the system SHALL apply `ImageOps.exif_transpose` to normalize rotation.
2. WHEN an image's longest edge exceeds 2048 px THEN the system SHALL resize it proportionally so the longest edge equals 2048 px.
3. The system SHALL produce a CLAHE contrast-enhanced derivative for faint handwriting.
4. The system SHALL return the processed image as a Base64 data URL.

**Independent Test**: Feed a rotated, oversized, low-contrast photo; confirm the output is upright, within 2048 px, contrast-enhanced, and Base64-encoded.

### P1: Rasterize PDF input ⭐ MVP

**User Story**: As the pipeline, I want PDFs converted to page images so scanned answer sheets and answer keys are processed the same way as photos.

**Why P1**: The user uploads answers and answer keys as PDFs or images; PDF support is core to the question-grading flow.

**Acceptance Criteria**:

1. WHEN given a PDF document THEN the system SHALL rasterize each page into a separate image.
2. WHEN a PDF is rasterized THEN the system SHALL apply the same orientation, resize, and contrast normalization to each page image.
3. The system SHALL return the page images as Base64 data URLs in page order.
4. WHEN a PDF page exceeds a maximum rasterization dimension (8000 px on any side) or pixel count (40,000,000 px total) THEN the system SHALL reject the document with a clear error, without rasterizing the oversized page.

**Independent Test**: Feed a multi-page PDF; confirm one image per page, normalized and in order.

## Edge Cases

- IF an image has no EXIF metadata THEN the system SHALL pass it through without rotation.
- IF an image's longest edge is already 2048 px or smaller THEN the system SHALL NOT upscale it.
- IF a PDF is encrypted or unreadable THEN the system SHALL raise a clear error naming the document.
- IF a PDF page exceeds the rasterization dimension or pixel cap THEN the system SHALL reject the document with a clear error, without rasterizing the oversized page.

## Requirement Traceability

| Requirement ID | Story | Phase | Status |
| --- | --- | --- | --- |
| VIS-01 | P1: Normalize an image | - | Pending |
| VIS-02 | P1: Normalize an image | - | Pending |
| VIS-03 | P1: Normalize an image | - | Pending |
| VIS-04 | P1: Normalize an image | - | Pending |
| VIS-05 | P1: Rasterize PDF input | - | Pending |
| VIS-06 | P1: Rasterize PDF input | - | Pending |
| VIS-07 | P1: Rasterize PDF input | - | Pending |
| VIS-08 | P1: Rasterize PDF input | - | Pending |

**Coverage:** 8 total, 0 mapped to tasks, 8 unmapped ⚠️

## Success Criteria

- [ ] A fixed input produces byte-identical output across Windows, Ubuntu, and macOS.
- [ ] Every PDF page becomes exactly one normalized page image in order.
