# Stage 1 Diplomatic Transcription Specification

## Problem Statement

Grading depends on faithful OCR of handwritten exam sheets. If transcription silently corrects a student's grammar or spelling, the pedagogical grade is polluted. Stage 1 must therefore transcribe strictly line by line, verbatim, marking any crossed-out or illegible text instead of guessing.

## Goals

- [ ] Produce a line-by-line transcription that preserves every original spelling, accentuation, punctuation, capitalization, and hyphenation error.
- [ ] Return structured JSON the evaluator and cache can consume deterministically.

## Out of Scope

| Feature | Reason |
| --- | --- |
| Pedagogical correction or scoring | Stage 2 owns grading; Stage 1 is diplomatic only |
| Printed/machine text OCR | The exam sheets are handwritten |
| Line bounding-box geometry | The output is line text plus a line index, not coordinates |

## Assumptions & Open Questions

| Assumption / decision | Chosen default | Rationale | Confirmed? |
| --- | --- | --- | --- |
| Default OCR model | `google/gemini-4-argon`, overridable to `google/gemini-3.8-flash` via `OCR_MODEL` | Initial-spec default; slug re-verified against the live catalog at design time | y |
| Transcription prompt language | pt-BR | Mandated by the language/localization mandate | y |
| Crossed-out / illegible markers | `[RASURA]` for crossed-out, `[ILEGÍVEL]` for illegible | Mandated by the initial spec | y |

**Open questions:** none - all resolved or logged above.

## User Stories

### P1: Verbatim line-by-line transcription ⭐ MVP

**User Story**: As a grader, I want a faithful line-by-line transcription so the essay I grade is exactly what the student wrote.

**Why P1**: This is the input to all grading and the cache key; correctness here gates everything downstream.

**Acceptance Criteria**:

1. WHEN given one or more preprocessed page images THEN the system SHALL transcribe them line by line, matching the physical lines on the sheet and labeling each with its line index (`[L01]`, `[L02]`, and so on).
2. The system SHALL preserve every original spelling, accentuation, punctuation, capitalization, and hyphenation mistake verbatim.
3. IF a word is crossed out THEN the system SHALL mark it as `[RASURA]`.
4. IF a word is illegible THEN the system SHALL mark it as `[ILEGÍVEL]`.
5. The system SHALL return structured JSON containing `linhas` (`[{numero: int, texto: str}]`), `total_linhas_validas` (excluding blank or fully crossed-out lines), and `observacoes_visuais` (margin overflow, block paragraphs, block letters).

**Independent Test**: Feed an image with a known handwritten line plus a crossed-out word; confirm the output lists each line verbatim with the crossed-out word marked `[RASURA]` and a correct `total_linhas_validas`.

### P2: Configurable model

**User Story**: As a cost-sensitive user, I want to switch the OCR model so I can trade accuracy for speed and price.

**Why P2**: A fixed default works for MVP; the cheaper alternative is a config knob.

**Acceptance Criteria**:

1. The system SHALL select the OCR model from the `OCR_MODEL` setting with a configurable fallback chain.

**Independent Test**: Set `OCR_MODEL` to a different slug and confirm it is used.

## Edge Cases

- IF a line is blank THEN the system SHALL exclude it from `total_linhas_validas`.
- IF the image contains no legible text THEN the system SHALL return an empty `linhas` array with `total_linhas_validas` equal to 0.
- IF the input spans multiple page images THEN the system SHALL transcribe each page in order and continue line numbering across pages.

## Requirement Traceability

| Requirement ID | Story | Phase | Status |
| --- | --- | --- | --- |
| TRSC-01 | P1: Verbatim line-by-line transcription | - | Pending |
| TRSC-02 | P1: Verbatim line-by-line transcription | - | Pending |
| TRSC-03 | P1: Verbatim line-by-line transcription | - | Pending |
| TRSC-04 | P1: Verbatim line-by-line transcription | - | Pending |
| TRSC-05 | P1: Verbatim line-by-line transcription | - | Pending |
| TRSC-06 | P2: Configurable model | - | Pending |

**Coverage:** 6 total, 0 mapped to tasks, 6 unmapped ⚠️

## Success Criteria

- [ ] A transcription with a deliberate spelling error reproduces the error verbatim.
- [ ] `total_linhas_validas` equals the number of non-blank, non-fully-crossed-out lines.
