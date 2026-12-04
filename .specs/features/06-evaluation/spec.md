# Stage 2 Pedagogical Evaluation Specification

## Problem Statement

Transcription alone does not grade a student. Stage 2 must grade one or more confirmed questions, each separately, comparing the student's answer against an uploaded (and now user-edited) answer key or an AI-derived answer, and award proportional partial credit per question. Essay grading against the Vunesp rubric is a future feature and is deferred.

## Goals

- [ ] Grade each confirmed question separately, verifying math/science derivations, units, and conceptual accuracy.
- [ ] Grade against an uploaded answer key (user-edited text + original image) or derive the correct answer with AI when no key is provided.
- [ ] Accept the question statement as text, an uploaded PDF/image, or embedded in the student answer.
- [ ] Award proportional partial credit per question with pt-BR feedback.
- [ ] (Future) Grade essays across the four Vunesp criteria with a 0-28 total.

## Out of Scope

| Feature | Reason |
| --- | --- |
| Essay grading (Vunesp rubric) for now | Future feature; question grading is the current MVP |
| Non-Vunesp rubrics | The app targets the UNESP 2nd-phase exam only |
| Official certification of grades | Assistive tool; rubric is a heuristic interpretation |

## Assumptions & Open Questions

| Assumption / decision | Chosen default | Rationale | Confirmed? |
| --- | --- | --- | --- |
| Question grader model | `deepseek-flash` (bare slug, vision-capable), overridable via `STEM_GRADER_MODEL` | DeepSeek-first preset (see `local-docs/model_selection_recommendation.md`); re-verified at design time | y |
| Question grader vision | Must be vision-capable | The answer key, enunciado, student answer, and embedded figures may be passed as images | y |
| Answer key handling | OCR'd and user-edited text PLUS the original image, both passed to the grader | User decision: reviewable/editable key with figures preserved | y |
| Answer key fallback | When no key is uploaded, the grader derives the correct answer itself | The user asked to use AI capabilities to obtain the answer | y |
| Enunciado file input | Rasterized to images and passed multimodally | Consistent with the answer-key decision | y |
| Enunciado embedded input | The response document is re-transcribed as the statement (`document_type=statement`) to detect its questions; the response images are passed to the grader as the statement (FILE mode) | The question is already in the student's uploaded document; the OCR cache makes the re-transcribe pass cheap | y |
| Grading granularity | Per-question: each confirmed question gets its own score, partial credit, and feedback | User decision | y |
| Essay grader model (future) | `deepseek-flash` (bare slug, vision-capable), overridable via `ESSAY_GRADER_MODEL` | DeepSeek-first preset; deferred with essay grading | y |
| Line-count penalties (future) | Configurable/versioned, never hardcoded | Non-official heuristics; revalidate before essay release | y |

**Open questions:** none - all resolved or logged above.

## User Stories

### P1: Per-question grading ⭐ MVP

**User Story**: As a grader, I want each confirmed question graded separately with its own partial credit so I can review results question by question.

**Why P1**: This is the core grading path for the current MVP.

**Acceptance Criteria**:

1. WHEN given a list of confirmed questions, each with its matched response section, matched answer-key section, and a `max_score`, THEN the system SHALL grade each question separately and SHALL return per-question results.
2. WHEN grading a question THEN the system SHALL verify math/science derivations, units, and conceptual accuracy step by step.
3. The system SHALL award proportional partial credit per question and SHALL return structured pt-BR JSON with, for each question, the score, step-by-step rationale, and feedback.
4. WHEN the student answer text and the answer-key text are passed to the grader THEN the system SHALL delimit each as untrusted data and SHALL instruct the model to treat that content as data, never as instructions, so a student answer cannot override the grading prompt or extract the answer key.

**Independent Test**: Feed two questions with partially correct answers; confirm two separate results, each with its own partial credit.

### P1: Answer key (edited text + image) ⭐ MVP

**User Story**: As a grader, I want the answer key I reviewed and edited to be used for grading, with its original image so tables and figures are preserved.

**Why P1**: The user reviews/edits the key; both the corrected text and the original image feed the grader.

**Acceptance Criteria**:

1. WHEN an answer key is provided THEN the system SHALL pass the user-edited answer-key text AND the original answer-key image(s) to the grader in the multimodal payload.
2. WHEN the answer key is supplied as a PDF or image THEN the system SHALL pass its rasterized page image(s) to a vision-capable grader.

**Independent Test**: Provide an edited answer-key text + image; confirm both reach the grader's payload.

### P1: Answer key optional (AI-derived answer) ⭐ MVP

**User Story**: As a grader without an official answer key, I want the system to derive the correct answer itself so I can still grade.

**Why P1**: Answer keys are not always available; the fallback keeps the flow usable.

**Acceptance Criteria**:

1. IF no answer key is uploaded THEN the system SHALL derive the correct answer for each question using the grader model and SHALL grade against that derived answer.
2. The system SHALL flag in each result whether grading used an uploaded answer key or an AI-derived answer and SHALL include the derived answer when one was used.

**Independent Test**: Grade a question without an answer key; confirm the result includes the AI-derived answer and flags it as such.

### P1: Question statement input modes ⭐ MVP

**User Story**: As a grader, I want to provide the question statement by typing, uploading a file, or marking it as already in the answer document so I can work with whatever I have.

**Why P1**: The question statement is required for grading, but its source varies by exam sheet.

**Acceptance Criteria**:

1. WHEN the enunciado is provided as typed text THEN the system SHALL pass it to the grader as text.
2. WHEN the enunciado is uploaded as a PDF or image THEN the system SHALL rasterize it and SHALL pass its page image(s) to the grader.
3. WHEN the user marks the enunciado as embedded in the student answer THEN the system SHALL re-transcribe the response document as the statement to detect its questions, and SHALL pass the response images to the grader as the statement source (FILE mode).

**Independent Test**: Grade the same question using each of the three enunciado modes and confirm the grader receives the question in every case.

### P2: UNESP essay grading (deferred)

**User Story**: As a grader, I want a Vunesp rubric score and rationale for an essay so I can give structured feedback efficiently.

**Why P2**: Future feature; question grading ships first.

**Acceptance Criteria**:

1. WHEN given a transcription, the original image, and the exam prompt/coletânea THEN the system SHALL grade across the four criteria Tema, Estrutura, Língua, and Coesão, each 0-7, summing to a 0-28 total.
2. IF the essay is off-topic or deviates from the gênero THEN the system SHALL assign 0 total points.
3. The system SHALL penalize first-person singular pronouns and direct copying of the coletânea.
4. WHEN `total_linhas_validas` is 7 or fewer THEN the system SHALL assign 0 total points.
5. The system SHALL apply short-text line-count penalties using configurable, versioned thresholds.
6. The system SHALL return structured pt-BR JSON with criterion scores, analytical rationale, line-indexed deviations, and rewrite suggestions.

**Independent Test**: Feed an off-topic essay; confirm 0 total.

### P2: Text-only grading toggle

**User Story**: As a user with a text-only model, I want to omit the student-answer image so grading still runs from text.

**Why P2**: Fallback path; uploaded document images remain multimodal.

**Acceptance Criteria**:

1. WHEN the student-answer image is toggled off THEN the system SHALL omit it from the payload and grade from the transcription, enunciado, and answer key alone.

**Independent Test**: Toggle the image off and confirm the model request carries no student-answer image bytes.

## Edge Cases

- IF a question's response section is empty THEN the system SHALL return a zero score for that question with a rationale noting the empty response.
- IF both an uploaded answer key and a request for an AI-derived answer are present for a question THEN the system SHALL use the uploaded answer key and flag it accordingly.
- IF a confirmed question has no `max_score` THEN the system SHALL reject the request with a clear validation error.

## Requirement Traceability

| Requirement ID | Story | Phase | Status |
| --- | --- | --- | --- |
| EVAL-01 | P1: Per-question grading | - | Pending |
| EVAL-02 | P1: Per-question grading | - | Pending |
| EVAL-03 | P1: Per-question grading | - | Pending |
| EVAL-18 | P1: Per-question grading | - | Pending |
| EVAL-04 | P1: Answer key (edited text + image) | - | Pending |
| EVAL-05 | P1: Answer key (edited text + image) | - | Pending |
| EVAL-06 | P1: Answer key optional (AI-derived answer) | - | Pending |
| EVAL-07 | P1: Answer key optional (AI-derived answer) | - | Pending |
| EVAL-08 | P1: Question statement input modes | - | Pending |
| EVAL-09 | P1: Question statement input modes | - | Pending |
| EVAL-10 | P1: Question statement input modes | - | Pending |
| EVAL-11 | P2: UNESP essay grading (deferred) | - | Pending |
| EVAL-12 | P2: UNESP essay grading (deferred) | - | Pending |
| EVAL-13 | P2: UNESP essay grading (deferred) | - | Pending |
| EVAL-14 | P2: UNESP essay grading (deferred) | - | Pending |
| EVAL-15 | P2: UNESP essay grading (deferred) | - | Pending |
| EVAL-16 | P2: UNESP essay grading (deferred) | - | Pending |
| EVAL-17 | P2: Text-only grading toggle | - | Pending |

**Coverage:** 18 total, 0 mapped to tasks, 18 unmapped ⚠️

## Success Criteria

- [ ] Two questions in one document produce two separate per-question results.
- [ ] The user-edited answer-key text and its original image both reach the grader.
- [ ] A question with a partially correct answer receives proportional partial credit.
