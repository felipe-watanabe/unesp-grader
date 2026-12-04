"""Report rendering from a completed evaluation.

The module exposes the pt-BR report constants and the shared report content
model consumed by both the Markdown and PDF renderers.
"""

from __future__ import annotations

from src.pipeline.evaluator import KeySource

REPORT_TITLE = "Relatório de Correção"

LGPD_NOTE = (
    "Aviso LGPD: este relatório contém dados pessoais sensíveis. Guarde-o em local "
    "seguro, defina um prazo de retenção e anonimize os dados pessoais antes de "
    "compartilhá-lo."
)

HEADING_STATEMENT = "Enunciado"
HEADING_RESPONSE = "Resposta do estudante"
HEADING_SCORE = "Pontuação da questão"
HEADING_STEPS = "Correção passo a passo"
HEADING_FEEDBACK = "Feedback"
HEADING_DERIVED_ANSWER = "Resposta derivada pela IA"
HEADING_KEY_SOURCE = "Origem do gabarito"
HEADING_TOTALS = "Pontuação total"

SECTION_HEADINGS: tuple[str, ...] = (
    HEADING_STATEMENT,
    HEADING_RESPONSE,
    HEADING_SCORE,
    HEADING_STEPS,
    HEADING_FEEDBACK,
    HEADING_DERIVED_ANSWER,
)

KEY_SOURCE_LABELS: dict[KeySource, str] = {
    KeySource.UPLOADED: "Gabarito enviado",
    KeySource.AI_DERIVED: "Gabarito derivado pela IA",
}

SAFE_GLYPH = "?"
