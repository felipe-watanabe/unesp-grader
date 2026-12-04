# Stage 2 Pedagogical Evaluation Specification

## Problem Statement

Transcription alone does not grade a student. Stage 2 must evaluate open-ended question responses step by step, comparing the student's answer against either an uploaded answer key (espelho de correção) or an AI-derived correct answer, and award proportional partial credit. The question statement may arrive as text, an uploaded PDF/image, or embedded in the student's answer. Essay grading against the Vunesp rubric is a future feature and is deferred.

## Goals

- [ ] Grade open-ended questions step by step, verifying math/science derivations, units, and conceptual accuracy.
- [ ] Grade against an uploaded answer key, or derive the correct answer with AI when no key is provided.
- [ ] Accept the question statement as text, an uploaded PDF/image, or embedded in the student answer.
- [ ] Award proportional partial credit with pt-BR feedback.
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
| Question grader model | `openai/gpt-6.2-sol`, overridable via `STEM_GRADER_MODEL` | Initial-spec default; slug re-verified against the live catalog at design time | y |
| Question grader vision | Must be vision-capable | The answer key, enunciado, and student answer may be passed as images | y |
| Answer key handling | Rasterized to images and passed multimodally; never OCR'd | Preserves tables, equations, and formatting that OCR would mangle | y |
| Answer key fallback | When no key is uploaded, the grader derives the correct answer itself | The user asked to use AI capabilities to obtain the answer | y |
| Enunciado file input | Rasterized to images and passed multimodally; never OCR'd | Consistent with the answer-key decision | y |
| Enunciado embedded input | Grader extracts the question from the transcription + original image | The question is already in the student's uploaded document | y |
| Essay grader model (future) | `anthropic/claude-sonnet-5.5`, overridable via `ESSAY_GRADER_MODEL` | Initial-spec default; deferred with essay grading | y |
| Line-count penalties (future) | Configurable/versioned, never hardcoded | Non-official heuristics; revalidate before essay release | y |

**Open questions:** none - all resolved or logged above.

## User Stories

### P1: Open-ended question grading ⭐ MVP

**User Story**: As a grader, I want a step-by-step evaluation of a student's answer so I can grade questions quickly and consistently.

**Why P1**: This is the core grading path for the current MVP.

**Acceptance Criteria**:

1. WHEN evaluating an open-ended question THEN the system SHALL grade the student's reasoning step by step, verifying math/science derivations, units, and conceptual accuracy.
2. WHEN the answer key is supplied as a PDF or image THEN the system SHALL pass its rasterized page image(s) to a vision-capable grader in the multimodal payload.
3. The system SHALL award proportional partial credit and SHALL return structured pt-BR JSON with the score, step-by-step rationale, and feedback.

**Independent Test**: Feed a question with a partially correct derivation plus a PDF answer key; confirm step-by-step feedback, partial credit, and pt-BR output.

### P1: Answer key optional (AI-derived answer) ⭐ MVP

**User Story**: As a grader without an official answer key, I want the system to derive the correct answer itself so I can still grade.

**Why P1**: Answer keys are not always available; the fallback keeps the flow usable.

**Acceptance Criteria**:

1. IF no answer key is uploaded THEN the system SHALL derive the correct answer using the grader model and SHALL grade the student's answer against that derived answer.
2. The system SHALL flag in the result whether grading used an uploaded answer key or an AI-derived answer and SHALL include the derived answer when one was used.

**Independent Test**: Grade a question without an answer key; confirm the result includes the AI-derived answer and flags it as such.

### P1: Question statement input modes ⭐ MVP

**User Story**: As a grader, I want to provide the question statement by typing, uploading a file, or marking it as already in the answer document so I can work with whatever I have.

**Why P1**: The question statement is required for grading, but its source varies by exam sheet.

**Acceptance Criteria**:

1. WHEN the enunciado is provided as typed text THEN the system SHALL pass it to the grader as text.
2. WHEN the enunciado is uploaded as a PDF or image THEN the system SHALL rasterize it and SHALL pass its page image(s) to the grader.
3. WHEN the user marks the enunciado as embedded in the student answer THEN the system SHALL instruct the grader to extract the question from the provided transcription and original image.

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

- IF the transcription is empty THEN the system SHALL return a zero score with a rationale noting the empty response.
- IF both an uploaded answer key and a request for an AI-derived answer are present THEN the system SHALL use the uploaded answer key and flag it accordingly.
- IF the enunciado is missing and not marked embedded THEN the system SHALL reject the request with a clear validation error.

## Requirement Traceability

| Requirement ID | Story | Phase | Status |
| --- | --- | --- | --- |
| EVAL-01 | P1: Open-ended question grading | - | Pending |
| EVAL-02 | P1: Open-ended question grading | - | Pending |
| EVAL-03 | P1: Open-ended question grading | - | Pending |
| EVAL-04 | P1: Answer key optional (AI-derived answer) | - | Pending |
| EVAL-05 | P1: Answer key optional (AI-derived answer) | - | Pending |
| EVAL-06 | P1: Question statement input modes | - | Pending |
| EVAL-07 | P1: Question statement input modes | - | Pending |
| EVAL-08 | P1: Question statement input modes | - | Pending |
| EVAL-09 | P2: UNESP essay grading (deferred) | - | Pending |
| EVAL-10 | P2: UNESP essay grading (deferred) | - | Pending |
| EVAL-11 | P2: UNESP essay grading (deferred) | - | Pending |
| EVAL-12 | P2: UNESP essay grading (deferred) | - | Pending |
| EVAL-13 | P2: UNESP essay grading (deferred) | - | Pending |
| EVAL-14 | P2: UNESP essay grading (deferred) | - | Pending |
| EVAL-15 | P2: Text-only grading toggle | - | Pending |

**Coverage:** 15 total, 0 mapped to tasks, 15 unmapped ⚠️

## Success Criteria

- [ ] A question with a partially correct answer receives proportional partial credit.
- [ ] A question graded without an answer key still produces a flagged, AI-derived reference answer.
- [ ] The question statement reaches the grader from all three input modes.
