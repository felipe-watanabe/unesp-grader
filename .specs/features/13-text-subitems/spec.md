# Text-Statement Subitem Detection Specification

## Problem Statement

The "Digite o enunciado" (typed statement) mode treats the whole typed text as one
question labeled `1`, even when the user pastes a multi-question statement with
enumerations (`a)`, `b)`, `1.`, `2.`, `Questão 1`). Every other statement source
(file, embedded) already splits the statement into questions by enumeration via
`detect_questions`; typed text does not, so a pasted multi-part question must be
graded as one blob. This feature brings typed statements in line with the other
sources.

## Goals

- [ ] Split a typed statement into one question per enumeration, reusing the same deterministic detection as OCR'd statements.
- [ ] Show the same confirmation checklist as the file/embedded modes so the user can select which detected questions to grade.
- [ ] Keep the single-question fallback (`label == "1"`) for statements with no enumeration.

## Out of Scope

| Feature | Reason |
| --- | --- |
| AI-assisted question detection | The existing deterministic enumeration grammar is the single source of truth; no model call |
| Editing/repairing the detected question text in the checklist | Matches the existing file/embedded checklist, which is read-only |
| Changing the file/embedded detection behavior | Only the typed-text path is wired in; existing detection is untouched |
| Enlarging the text area or reflowing the statement step | Unrelated UI polish |

## Assumptions & Open Questions

| Assumption / decision | Chosen default | Rationale | Confirmed? |
| --- | --- | --- | --- |
| Detection mechanism | Expose the existing `detect_questions` over the loopback API and reuse it | `src/ui/` cannot import `src/pipeline/`; one endpoint keeps the grammar as the single source of truth | y |
| Detection trigger | Live (re-runs as the text changes), cached by text | The current typed mode already updates state live; deterministic detection is cheap | n |
| Fallback label | Single question labeled `1` when no enumeration is found | Preserves the current typed-mode behavior for a plain statement | n |
| Checklist keys | Index-based (`key_prefix + index`), not label-based | Immune to duplicate-label collisions (see 12-draft-isolation's duplicate-key crash) | n |
| Endpoint shape | `POST /api/v1/detect-questions` with a JSON `{"text": ...}` body returning `list[Question]` | Mirrors the `/evaluate` JSON-body convention | y |

**Open questions:** none - all resolved or logged above.

## User Stories

### P1: Detect subitems in a typed statement ⭐ MVP

**User Story**: As a grader, I want the statement I type to be split into its subitems so each subitem is graded separately, exactly as it is for uploaded or embedded statements.

**Why P1**: This is the feature; without it the typed path cannot handle multi-part questions.

**Acceptance Criteria**:

1. WHEN the user types a statement containing enumerations THEN the system SHALL split it into one detected question per enumeration, using the same enumeration grammar as OCR'd statements (numeric `1.`/`1)`, alphabetic `a)`/`a.`, alphanumeric `1a`, roman `I.`, and `Questão N`/`Resolução N` headers).
2. WHEN the typed statement contains no enumeration THEN the system SHALL treat it as a single question labeled `1`.
3. WHEN detection yields questions THEN the system SHALL render a confirmation checklist with one checkbox per question, all checked by default, so the user can select which questions to grade.
4. WHEN the typed statement is empty or whitespace-only THEN the system SHALL confirm no questions and SHALL show the existing "Digite o enunciado para continuar." warning.
5. The typed-statement detection SHALL reuse the backend deterministic detection with no AI call and no OCR.

**Independent Test**: Type a statement with `Questão 1`, `a)`, and `b)` sub-items; confirm two detected questions (`1a`, `1b`) appear in a checklist, that the checklist drives the evaluation step, and that a plain paragraph still yields one question labeled `1`.

## Edge Cases

- IF the typed text has no enumeration THEN the system SHALL fall back to one question labeled `1`.
- IF the typed text is empty or whitespace-only THEN the system SHALL show the existing warning and confirm no questions.
- IF the typed text has a shared source line between the `Questão N` header and its sub-items THEN the system SHALL capture it as the shared `enunciado` of each subitem, matching OCR'd statements.

## Requirement Traceability

| Requirement ID | Story | Phase | Status |
| --- | --- | --- | --- |
| TXT-01 | P1: Detect subitems in a typed statement | T1, T3, T6 | ✅ Verified |
| TXT-02 | P1: Detect subitems in a typed statement | T6 | ✅ Verified |
| TXT-03 | P1: Detect subitems in a typed statement | T5, T6 | ✅ Verified |
| TXT-04 | P1: Detect subitems in a typed statement | T6 | ✅ Verified |
| TXT-05 | P1: Detect subitems in a typed statement | T1, T2, T3, T4 | ✅ Verified |

**Coverage:** 5 total, 5 mapped to tasks, 0 unmapped

## Success Criteria

- [ ] A typed multi-part statement yields one detected question per subitem with the same labels as an equivalent OCR'd statement.
- [ ] A plain typed statement still yields one question labeled `1`.
- [ ] The checklist lets the user select which detected questions to grade, and the evaluation step grades exactly the selected ones.
- [ ] Empty typed input keeps the existing warning and confirms no questions.
