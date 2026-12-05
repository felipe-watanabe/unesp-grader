"""Report rendering from a completed evaluation.

The module exposes the pt-BR report constants and the shared report content
model consumed by both the Markdown and PDF renderers.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime

from fpdf import FPDF
from fpdf.enums import XPos, YPos

from src.pipeline.evaluator import (
    EvaluationResult,
    Feedback,
    KeySource,
    QuestionInput,
    StepFeedback,
)

REPORT_TITLE = "Relatório de Correção"

LGPD_NOTE = (
    "Aviso LGPD: este relatório contém dados pessoais sensíveis. Guarde-o em local "
    "seguro, defina um prazo de retenção e anonimize os dados pessoais antes de "
    "compartilhá-lo."
)

HEADING_STATEMENT = "Enunciado"
HEADING_FULL_STATEMENT = "Enunciado completo"
HEADING_SUBQUESTION = "Subquestão"
HEADING_RESPONSE = "Resposta do estudante"
HEADING_SCORE = "Pontuação da questão"
HEADING_STEPS = "Correção passo a passo"
HEADING_FEEDBACK = "Feedback"
HEADING_STRENGTHS = "O que você acertou"
HEADING_GAPS = "O que faltou ou está errado"
HEADING_STUDY_GUIDANCE = "Orientação de estudo"
HEADING_DERIVED_ANSWER = "Resposta derivada pela IA"
HEADING_KEY_SOURCE = "Origem do gabarito"
HEADING_TOTALS = "Pontuação total"

SECTION_HEADINGS: tuple[str, ...] = (
    HEADING_STATEMENT,
    HEADING_FULL_STATEMENT,
    HEADING_SUBQUESTION,
    HEADING_RESPONSE,
    HEADING_SCORE,
    HEADING_STEPS,
    HEADING_FEEDBACK,
    HEADING_STRENGTHS,
    HEADING_GAPS,
    HEADING_STUDY_GUIDANCE,
    HEADING_DERIVED_ANSWER,
)

KEY_SOURCE_LABELS: dict[KeySource, str] = {
    KeySource.UPLOADED: "Gabarito enviado",
    KeySource.AI_DERIVED: "Gabarito derivado pela IA",
}

SAFE_GLYPH = "?"

# Common typographic punctuation folded to its ASCII/Latin-1 equivalent so the
# core-font PDF shows ordinary punctuation instead of ``?``.
_SMART_PUNCTUATION = {
    "\u2018": "'",  # ‘ left single quotation mark
    "\u2019": "'",  # ’ right single quotation mark
    "\u201a": "'",  # ‚ single low-9 quotation mark
    "\u201b": "'",  # ‛ single high-reversed-9 quotation mark
    "\u201c": '"',  # “ left double quotation mark
    "\u201d": '"',  # ” right double quotation mark
    "\u201e": '"',  # „ double low-9 quotation mark
    "\u201f": '"',  # ‟ double high-reversed-9 quotation mark
    "\u2013": "-",  # – en dash
    "\u2014": "-",  # — em dash
    "\u2015": "-",  # ― horizontal bar
    "\u2026": "...",  # … horizontal ellipsis
}


class ReportExportError(Exception):
    """Raised when a report cannot be built from the available data."""

    def __init__(
        self,
        message: str = "Não há avaliação concluída para exportar o relatório.",
    ) -> None:
        super().__init__(message)


@dataclass(frozen=True)
class QuestionSection:
    """One graded sub-question (item) rendered in the report."""

    label: str
    statement: str
    response: str
    score: float
    max_score: float
    key_source: KeySource
    derived_answer: str | None
    steps: list[StepFeedback]
    feedback: Feedback


@dataclass(frozen=True)
class QuestionGroup:
    """One parent question with its shared enunciado and graded sub-questions."""

    label: str
    enunciado: str
    sections: list[QuestionSection]


@dataclass(frozen=True)
class ReportContent:
    """The shared report content consumed by every renderer."""

    title: str
    lgpd_note: str
    sections: list[QuestionGroup]
    total_score: float
    total_max_score: float


def _parent_label(label: str) -> str:
    """Derive the parent question label from a sub-question label (``1a`` → ``1``)."""
    return re.sub(r"[a-z]+$", "", label)


def build_report_content(
    *,
    questions: list[QuestionInput],
    result: EvaluationResult | None,
) -> ReportContent:
    """Assemble the report content from the inputs and the completed evaluation.

    Question statements and responses come from ``questions``; every graded
    field comes from the ``QuestionResult`` matched by label. Sub-questions sharing
    a parent (``1a``, ``1b``) are grouped under ``Questão 1``, with the parent's
    full ``enunciado`` (source text and bibliographic reference) shown once above
    them.
    """
    if result is None:
        raise ReportExportError()

    results_by_label = {
        question_result.label: question_result for question_result in result.questions
    }

    groups: dict[str, list[QuestionSection]] = {}
    enunciados: dict[str, str] = {}
    order: list[str] = []

    for question in questions:
        question_result = results_by_label.get(question.label)
        if question_result is None:
            raise ReportExportError(
                f"Não há resultado de correção para a questão {question.label}."
            )
        section = QuestionSection(
            label=question.label,
            statement=question.statement,
            response=question.response_section,
            score=question_result.score,
            max_score=question_result.max_score,
            key_source=question_result.key_source,
            derived_answer=question_result.derived_answer,
            steps=list(question_result.steps),
            feedback=question_result.feedback,
        )
        parent = _parent_label(question.label)
        if parent not in groups:
            groups[parent] = []
            enunciados[parent] = question.enunciado
            order.append(parent)
        groups[parent].append(section)

    return ReportContent(
        title=REPORT_TITLE,
        lgpd_note=LGPD_NOTE,
        sections=[
            QuestionGroup(label=parent, enunciado=enunciados[parent], sections=groups[parent])
            for parent in order
        ],
        total_score=result.total_score,
        total_max_score=result.total_max_score,
    )


_MARKDOWN_SPECIAL_CHARS = frozenset("\\`*_{}[]()#+-.!|>~")


def _format_score(value: float) -> str:
    """Format a score with one decimal and a pt-BR decimal comma."""
    return f"{value:.1f}".replace(".", ",")


def _escape_markdown(text: str) -> str:
    """Escape Markdown control syntax so arbitrary text renders literally."""
    return "".join(f"\\{char}" if char in _MARKDOWN_SPECIAL_CHARS else char for char in text)


def _safe_pdf_text(text: str) -> str:
    """Map common Unicode punctuation to ASCII and degrade the rest to the safe glyph.

    The core PDF font only covers Latin-1. Curly quotes, dashes, and ellipses are
    folded to their ASCII equivalents so the PDF shows ordinary punctuation instead
    of ``?``; genuinely unrepresentable characters (emoji, CJK, math symbols) still
    fall back to ``SAFE_GLYPH``.
    """
    safe_chars: list[str] = []
    for char in text:
        mapped = _SMART_PUNCTUATION.get(char)
        if mapped is not None:
            safe_chars.append(mapped)
            continue
        try:
            char.encode("latin-1")
        except UnicodeEncodeError:
            safe_chars.append(SAFE_GLYPH)
        else:
            safe_chars.append(char)
    return "".join(safe_chars)


def _feedback_markdown_lines(feedback: Feedback) -> list[str]:
    """Render the three didactic feedback parts, skipping empty ones."""
    lines: list[str] = []
    for heading, text in (
        (HEADING_STRENGTHS, feedback.strengths),
        (HEADING_GAPS, feedback.gaps),
        (HEADING_STUDY_GUIDANCE, feedback.study_guidance),
    ):
        if text.strip():
            lines.extend([f"**{heading}:**", "", _escape_markdown(text), ""])
    return lines


def render_markdown(content: ReportContent) -> str:
    """Render the report content to a pt-BR Markdown document."""
    lines: list[str] = [
        f"# {content.title}",
        "",
        f"> {content.lgpd_note}",
        "",
        f"**{HEADING_TOTALS}:** {_format_score(content.total_score)} / "
        f"{_format_score(content.total_max_score)}",
        "",
    ]

    for group in content.sections:
        lines.extend([f"## Questão {group.label}", ""])
        if group.enunciado.strip():
            lines.extend(
                [
                    f"**{HEADING_FULL_STATEMENT}:**",
                    "",
                    _escape_markdown(group.enunciado),
                    "",
                ]
            )
        for section in group.sections:
            if len(group.sections) > 1:
                lines.extend([f"### {HEADING_SUBQUESTION} {section.label}", ""])
            lines.extend(
                [
                    f"**{HEADING_STATEMENT}:**",
                    "",
                    _escape_markdown(section.statement),
                    "",
                    f"**{HEADING_RESPONSE}:**",
                    "",
                    _escape_markdown(section.response),
                    "",
                    f"**{HEADING_SCORE}:** {_format_score(section.score)} / "
                    f"{_format_score(section.max_score)}",
                    "",
                    f"**{HEADING_KEY_SOURCE}:** {KEY_SOURCE_LABELS[section.key_source]}",
                    "",
                    f"**{HEADING_STEPS}:**",
                    "",
                ]
            )
            for step in section.steps:
                lines.extend(
                    [
                        f"{step.step}. **{step.title}** — "
                        f"{_format_score(step.awarded_points)} / "
                        f"{_format_score(step.maximum_points)}",
                        "",
                        _escape_markdown(step.rationale),
                        "",
                    ]
                )
            if section.key_source is KeySource.AI_DERIVED:
                lines.extend(
                    [
                        f"**{HEADING_DERIVED_ANSWER}:**",
                        "",
                        _escape_markdown(section.derived_answer or ""),
                        "",
                    ]
                )
            lines.extend(
                [f"**{HEADING_FEEDBACK}:**", "", *_feedback_markdown_lines(section.feedback)]
            )

    return "\n".join(lines).rstrip() + "\n"


_PDF_CREATION_DATE = datetime(2000, 1, 1, tzinfo=UTC)


def _pdf_write(
    pdf: FPDF,
    text: str,
    *,
    size: float = 10.0,
    bold: bool = False,
    height: float = 5.0,
) -> None:
    """Write one wrapped block with the core font, sanitizing arbitrary Unicode."""
    pdf.set_font("Helvetica", "B" if bold else "", size)
    pdf.multi_cell(
        0,
        height,
        _safe_pdf_text(text),
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT,
    )


def render_pdf(content: ReportContent) -> bytes:
    """Render the report content to a deterministic, in-memory pt-BR PDF."""
    pdf = FPDF()
    pdf.set_creation_date(_PDF_CREATION_DATE)
    pdf.set_margins(15, 15, 15)
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()

    _pdf_write(pdf, content.title, size=16.0, bold=True, height=8.0)
    _pdf_write(pdf, content.lgpd_note, size=9.0, height=4.5)
    pdf.ln(2)
    _pdf_write(
        pdf,
        f"{HEADING_TOTALS}: {_format_score(content.total_score)} / "
        f"{_format_score(content.total_max_score)}",
        bold=True,
    )
    pdf.ln(4)

    for group in content.sections:
        _pdf_write(pdf, f"Questão {group.label}", size=13.0, bold=True, height=7.0)
        pdf.ln(1)

        if group.enunciado.strip():
            _pdf_write(pdf, f"{HEADING_FULL_STATEMENT}:", bold=True)
            _pdf_write(pdf, group.enunciado)
            pdf.ln(1)

        for section in group.sections:
            if len(group.sections) > 1:
                _pdf_write(
                    pdf,
                    f"{HEADING_SUBQUESTION} {section.label}",
                    size=12.0,
                    bold=True,
                    height=6.0,
                )
                pdf.ln(1)

            _pdf_write(pdf, f"{HEADING_STATEMENT}:", bold=True)
            _pdf_write(pdf, section.statement)
            pdf.ln(1)

            _pdf_write(pdf, f"{HEADING_RESPONSE}:", bold=True)
            _pdf_write(pdf, section.response)
            pdf.ln(1)

            _pdf_write(
                pdf,
                f"{HEADING_SCORE}: {_format_score(section.score)} / "
                f"{_format_score(section.max_score)}",
                bold=True,
            )
            _pdf_write(
                pdf,
                f"{HEADING_KEY_SOURCE}: {KEY_SOURCE_LABELS[section.key_source]}",
                bold=True,
            )
            pdf.ln(1)

            _pdf_write(pdf, f"{HEADING_STEPS}:", bold=True)
            for step in section.steps:
                _pdf_write(
                    pdf,
                    f"{step.step}. {step.title} - "
                    f"{_format_score(step.awarded_points)} / "
                    f"{_format_score(step.maximum_points)}",
                    bold=True,
                )
                _pdf_write(pdf, step.rationale)
                pdf.ln(1)

            if section.key_source is KeySource.AI_DERIVED:
                _pdf_write(pdf, f"{HEADING_DERIVED_ANSWER}:", bold=True)
                _pdf_write(pdf, section.derived_answer or "")
                pdf.ln(1)

            _pdf_write(pdf, f"{HEADING_FEEDBACK}:", bold=True)
            for heading, text in (
                (HEADING_STRENGTHS, section.feedback.strengths),
                (HEADING_GAPS, section.feedback.gaps),
                (HEADING_STUDY_GUIDANCE, section.feedback.study_guidance),
            ):
                if text.strip():
                    _pdf_write(pdf, f"{heading}:", bold=True)
                    _pdf_write(pdf, text)
                    pdf.ln(1)

        pdf.ln(4)

    return bytes(pdf.output())
