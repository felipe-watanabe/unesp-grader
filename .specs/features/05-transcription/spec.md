# Stage 1 Diplomatic Transcription Specification

## Problem Statement

Grading depends on faithful OCR of handwritten exam sheets, and now on structuring multi-question documents. If transcription silently corrects a student's grammar or spelling, the pedagogical grade is polluted; if questions are not detected, the app cannot grade them individually. Stage 1 must therefore transcribe strictly line by line, verbatim, detect questions by their enumeration, mark embedded figures, and handle multi-page/multi-image documents.

## Goals

- [ ] Produce a line-by-line transcription that preserves every original spelling, accentuation, punctuation, capitalization, and hyphenation error.
- [ ] Detect questions in the statement document by their enumeration (1, 2, 3, 1a, 1b, a, b, I, II, …).
- [ ] Mark embedded figures/drawings in the transcription.
- [ ] Handle one or more page images (multi-page PDF or multiple photos) in order.

## Out of Scope

| Feature | Reason |
| --- | --- |
| Pedagogical correction or scoring | Stage 2 owns grading; Stage 1 is diplomatic only |
| Printed/machine text OCR of the answer key | The answer key is transcribed like any document; it is not graded |
| Line bounding-box geometry | The output is line text plus a line index, not coordinates |

## Assumptions & Open Questions

| Assumption / decision | Chosen default | Rationale | Confirmed? |
| --- | --- | --- | --- |
| Default OCR model | `deepseek-flash` (bare slug, vision-capable), overridable via `OCR_MODEL` | DeepSeek-first preset (see `local-docs/model_selection_recommendation.md`); re-verified at design time | y |
| Fallback chain | Config-driven via `ocr_model_fallbacks` | User decision | y |
| Transcription prompt language | pt-BR | Mandated by the language/localization mandate | y |
| Crossed-out / illegible markers | `[RASURA]` for crossed-out, `[ILEGÍVEL]` for illegible | Mandated by the initial spec | y |
| Figure marker | `[FIGURA]` for an embedded image/drawing | Non-text content must be flagged for the multimodal grader | y |
| Question detection source | The statement document (enunciado) defines the questions | User decision | y |

**Open questions:** none - all resolved or logged above.

## User Stories

### P1: Verbatim line-by-line transcription ⭐ MVP

**User Story**: As a grader, I want a faithful line-by-line transcription so what I grade is exactly what the student wrote.

**Why P1**: This is the input to all grading and the cache key; correctness here gates everything downstream.

**Acceptance Criteria**:

1. WHEN given one or more preprocessed page images THEN the system SHALL transcribe them line by line, matching the physical lines on the sheet and labeling each with its line index (`[L01]`, `[L02]`, and so on).
2. The system SHALL preserve every original spelling, accentuation, punctuation, capitalization, and hyphenation mistake verbatim.
3. IF a word is crossed out THEN the system SHALL mark it as `[RASURA]`.
4. IF a word is illegible THEN the system SHALL mark it as `[ILEGÍVEL]`.
5. The system SHALL return structured JSON containing `linhas` (`[{numero: int, texto: str}]`), `total_linhas_validas` (excluding blank, fully crossed-out, or fully illegible lines), and `observacoes_visuais`.

**Independent Test**: Feed an image with a known handwritten line plus a crossed-out word; confirm the output lists each line verbatim with the crossed-out word marked `[RASURA]` and a correct `total_linhas_validas`.

### P1: Question detection ⭐ MVP

**User Story**: As a grader, I want questions detected by their enumeration so the app can confirm which ones I want to grade.

**Why P1**: Multi-question grading depends on it; the app cannot confirm questions it cannot detect.

**Acceptance Criteria**:

1. WHEN given a transcribed statement document THEN the system SHALL detect question boundaries by their enumeration and SHALL return a list of questions, each with a label and its text.
2. The system SHALL recognize numeric (`1.`, `2.`), alphanumeric (`1a`, `1b`), alphabetic (`a)`, `b)`), and roman-numeral (`I.`, `II.`) enumerations.
3. The system SHALL match the response document's answer sections and the answer-key sections to the detected questions by their labels.

**Independent Test**: Feed a statement with questions `1.`, `2.`, `3.`; confirm three questions are returned with the correct labels and text.

### P1: Figure marking ⭐ MVP

**User Story**: As a grader, I want embedded figures and drawings flagged so the multimodal grader knows to look at them.

**Why P1**: Exams contain diagrams and graphs; losing them corrupts the grade.

**Acceptance Criteria**:

1. WHEN a document contains an embedded image or drawing THEN the system SHALL mark its location with a `[FIGURA]` marker in the transcription.

**Independent Test**: Feed a document with a drawing between text lines; confirm the transcription contains a `[FIGURA]` marker at the drawing's location.

### P2: Configurable model

**User Story**: As a cost-sensitive user, I want to switch the OCR model so I can trade accuracy for speed and price.

**Why P2**: A fixed default works for MVP; the cheaper alternative is a config knob.

**Acceptance Criteria**:

1. The system SHALL select the OCR model from the `OCR_MODEL` setting, falling back through the config-driven `ocr_model_fallbacks` chain.

**Independent Test**: Set `OCR_MODEL` to a different slug and confirm it is used.

## Edge Cases

- IF a line is blank THEN the system SHALL exclude it from `total_linhas_validas`.
- IF the image contains no legible text THEN the system SHALL return an empty `linhas` array with `total_linhas_validas` equal to 0.
- IF the input spans multiple page images THEN the system SHALL transcribe each page in order and continue line numbering across pages.
- IF the statement contains no recognizable enumeration THEN the system SHALL return a single unlabeled question.

## Requirement Traceability

| Requirement ID | Story | Phase | Status |
| --- | --- | --- | --- |
| TRSC-01 | P1: Verbatim line-by-line transcription | - | Pending |
| TRSC-02 | P1: Verbatim line-by-line transcription | - | Pending |
| TRSC-03 | P1: Verbatim line-by-line transcription | - | Pending |
| TRSC-04 | P1: Verbatim line-by-line transcription | - | Pending |
| TRSC-05 | P1: Verbatim line-by-line transcription | - | Pending |
| TRSC-06 | P2: Configurable model | - | Pending |
| TRSC-07 | P1: Question detection | - | Pending |
| TRSC-08 | P1: Question detection | - | Pending |
| TRSC-09 | P1: Question detection | - | Pending |
| TRSC-10 | P1: Figure marking | - | Pending |

**Coverage:** 10 total, 0 mapped to tasks, 10 unmapped ⚠️

## Success Criteria

- [ ] A transcription with a deliberate spelling error reproduces the error verbatim.
- [ ] A statement with `1.`, `2.`, `1a`, `1b` enumerations is split into the correct questions.
- [ ] An embedded drawing is marked `[FIGURA]` at the correct location.
