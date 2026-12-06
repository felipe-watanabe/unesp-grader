# Draft Isolation Context

**Gathered:** 2026-12-06
**Spec:** `.specs/features/12-draft-isolation/spec.md`
**Status:** Ready for design

---

## Feature Boundary

Ignore handwritten content that lies outside the answer box of the student's response photo, in both the response transcription and the enunciado detection (embedded mode). The printed enunciado and the in-box answer are always retained. The user can toggle this per document, defaulting to ignore.

---

## Implementation Decisions

### Scope (Item 1)

- The filter applies to the **response document only**. The typed/uploaded enunciado and the printed answer key (espelho) are never filtered.

### What "ignore rascunho" means (Item 2)

- **Keep:** printed question text (enunciado) and handwritten content **inside** the answer box.
- **Drop:** handwritten content **outside** the answer box, wherever it appears (RASCUNHO area, margins, blank space between/around printed lines).
- The answer box has a visible printed border; the drafts can appear anywhere blank on the page outside the box, so the filter must distinguish printed from handwritten outside the box rather than rely on a single clean draft region.

### Fallback (Item 3)

- If the box cannot be isolated, transcribe the full page and surface a notice ("não foi possível isolar a caixa de resposta; transcrevendo a página inteira"). Never block, never silently drop content.

### Toggle surface (Item 4)

- A checkbox "Ignorar rascunhos (fora da caixa de resposta)" on the response step, checked by default.

### Grader images (Item 5)

- Only the transcription text is filtered; the original response images sent to the grader are unchanged.

### Agent's Discretion

- The filtering mechanism (prompt-based instruction vs a light CV box-detection hint vs hybrid) is left to Design. The stated expectation is model-assisted and therefore probabilistic, not deterministic pixel masking.

### Declined / Undiscussed Gray Areas → Assumptions

- None outstanding; the five product decisions above cover the gray areas raised. The filtering mechanism and cache-key handling are agent defaults logged in the spec's Assumptions table, to be finalized at Design time.

---

## Specific References

- `logs/fotos/22.jpg` and `logs/fotos/32.jpg` are example response photos (22.jpg is portrait after EXIF rotation, with a visible printed answer-box border and handwritten text outside the box).
- The Vunesp answer sheet already carries `RASCUNHO` and `RESOLUÇÃO E RESPOSTA` boundaries recognized in `src/pipeline/questions.py`.

---

## Deferred Ideas

None - discussion stayed within feature scope.
