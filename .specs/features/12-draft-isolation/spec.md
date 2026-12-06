# Draft Isolation (Ignore Out-of-Box Handwriting) Specification

## Problem Statement

A response photo contains three kinds of content: the printed question statement (enunciado), the student's answer inside the bordered "RESOLUÇÃO E RESPOSTA" box, and handwritten drafts/notes outside that box (in a RASCUNHO area or any blank space). The transcriber today reads the whole page verbatim, so out-of-box handwriting leaks into both question detection (when the enunciado is derived from the response image) and the answer that gets graded, polluting grades and question text.

## Goals

- [ ] Exclude handwritten content outside the answer box from the response transcription.
- [ ] Exclude the same content from enunciado detection when the statement is derived from the response image (embedded mode).
- [ ] Let the user toggle draft-ignoring per document, defaulting to on.
- [ ] Fall back to full-page transcription with a notice when the box cannot be isolated.

## Out of Scope

| Feature | Reason |
| --- | --- |
| Masking/altering the response images sent to the grader | The grader grades from the filtered text; images stay as-is (Item 5) |
| Filtering the printed answer key (espelho) | Gabaritos are printed and have no draft box; only the response is filtered (Item 1) |
| Filtering the typed or uploaded enunciado | The enunciado is printed/typed and must never be cropped (Item 1) |
| Deterministic pixel-level handwriting-vs-print classification | Too fragile for the MVP; filtering is model-assisted (see assumptions) |
| Repairing or editing the enunciado text | Out of scope |

## Assumptions & Open Questions

| Assumption / decision | Chosen default | Rationale | Confirmed? |
| --- | --- | --- | --- |
| Scope | Response document only | Only the student's answer has drafts; enunciado and espelho are printed (Item 1) | y |
| Default | Ignore drafts = ON | User decision: rascunhos are ignored by default (Item 4) | y |
| Toggle surface | Checkbox on the response step | Control lives where the response is uploaded (Item 4) | y |
| Fallback | Transcribe full page + notice | Never block or silently lose content on poor photos (Item 3) | y |
| Grader images | Unchanged; filter the transcription text only | The grader grades from `<resposta>` text; images are multimodal context (Item 5) | y |
| Filtering mechanism | Model-assisted (the OCR model distinguishes printed vs handwritten and box boundaries via prompt instruction) | The vision model already receives the image and reads printed vs handwritten better than CV heuristics | n |
| Cache-key impact | The ignore-drafts flag must disambiguate cached transcriptions | Two transcriptions of the same image with different flags must not collide | n |

**Open questions:** none - all resolved or logged above.

## User Stories

### P1: Ignore out-of-box handwriting in the response transcription ⭐ MVP

**User Story**: As a grader, I want the response transcription to exclude handwritten drafts outside the answer box so the grade reflects only what the student wrote in the box.

**Why P1**: This is the core of the feature; without it, drafts keep polluting grades.

**Acceptance Criteria**:

1. The system SHALL enable the ignore-drafts option by default for every response document.
2. WHEN the ignore-drafts option is enabled THEN the system SHALL instruct the transcription to exclude handwritten content outside the answer box while retaining the printed question text and the content inside the box.
3. WHEN the ignore-drafts option is disabled THEN the system SHALL transcribe the full page verbatim, matching the current behavior.
4. The system SHALL NOT alter the response images sent to the grader; draft-ignoring SHALL affect only the transcription text.

**Independent Test**: Transcribe one response photo with a visible answer box and a handwritten draft outside it; confirm the draft text is absent from the transcription while the in-box answer and printed statement remain, and that toggling the option off reproduces the full-page transcription.

### P1: Filter enunciado detection in embedded mode ⭐ MVP

**User Story**: As a user who detects the enunciado from the response image, I want the out-of-box handwriting excluded so the detected questions come only from the printed statement.

**Why P1**: The user's stated primary concern; drafts otherwise become false questions or pollute the detected question text.

**Acceptance Criteria**:

1. WHEN the enunciado is detected from the response image (embedded mode) THEN the system SHALL apply the same ignore-drafts setting to that detection.

**Independent Test**: With ignore-drafts enabled and the statement mode set to "já está na resposta", detect questions from a response photo that carries a draft; confirm the detected questions contain no draft text.

### P1: Graceful fallback when the box cannot be isolated ⭐ MVP

**User Story**: As a user, I want the app to keep working when the box cannot be isolated, so I am never blocked and never silently lose content.

**Why P1**: Prevents the feature from breaking the flow on faded borders or badly angled photos.

**Acceptance Criteria**:

1. IF the answer box cannot be isolated THEN the system SHALL transcribe the full page and SHALL surface a notice stating that the box could not be isolated.

**Independent Test**: Transcribe a response photo with no detectable answer box; confirm the full page is transcribed and the notice is surfaced.

## Edge Cases

- IF the response image has no visible answer box THEN the system SHALL fall back to full-page transcription with the notice.
- IF the user changes the ignore-drafts option THEN the system SHALL produce a transcription consistent with the new setting, never a stale cached result from the previous setting.
- IF a multi-page response has a box on some pages but not others THEN the system SHALL apply the fallback per page, not for the whole document.

## Requirement Traceability

| Requirement ID | Story | Phase | Status |
| --- | --- | --- | --- |
| DRFT-01 | P1: Ignore out-of-box handwriting | - | Pending |
| DRFT-02 | P1: Ignore out-of-box handwriting | - | Pending |
| DRFT-03 | P1: Ignore out-of-box handwriting | - | Pending |
| DRFT-04 | P1: Ignore out-of-box handwriting | - | Pending |
| DRFT-05 | P1: Filter enunciado detection | - | Pending |
| DRFT-06 | P1: Graceful fallback | - | Pending |

**Coverage:** 6 total, 0 mapped to tasks, 6 unmapped ⚠️

## Success Criteria

- [ ] A response photo with a draft outside the box yields a transcription free of the draft, with the in-box answer and printed statement intact.
- [ ] Detecting the enunciado from the same photo yields questions free of draft text.
- [ ] Toggling ignore-drafts off restores the full-page transcription.
- [ ] A photo with no detectable box still transcribes and shows the notice.
