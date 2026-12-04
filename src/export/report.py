"""Report rendering from a completed evaluation.

The module exposes the pt-BR report constants and the shared report content
model consumed by both the Markdown and PDF renderers.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from fpdf import FPDF
from fpdf.enums import XPos, YPos

from src.pipeline.evaluator import (
    EvaluationResult,
    KeySource,
    QuestionInput,
    QuestionResult,
    StepFeedback,
)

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


class ReportExportError(Exception):
    """Raised when a report cannot be built from the available data."""

    def __init__(
        self,
        message: str = "Não há avaliação concluída para exportar o relatório.",
    ) -> None:
        super().__init__(message)


@dataclass(frozen=True)
class QuestionSection:
    """One graded question rendered in the report."""

    label: str
    statement: str
    response: str
    score: float
    max_score: float
    key_source: KeySource
    derived_answer: str | None
    steps: list[StepFeedback]
    feedback: str


@dataclass(frozen=True)
class ReportContent:
    """The shared report content consumed by every renderer."""

    title: str
    lgpd_note: str
    sections: list[QuestionSection]
    total_score: float
    total_max_score: float


def build_report_content(
    *,
    questions: list[QuestionInput],
    result: EvaluationResult | None,
) -> ReportContent:
    """Assemble the report content from the inputs and the completed evaluation.

    Question statements and responses come from ``questions``; every graded
    field comes from the ``QuestionResult`` matched by label.
    """
    if result is None:
        raise ReportExportError()

    results_by_label = {
        question_result.label: question_result for question_result in result.questions
    }

    sections: list[QuestionSection] = []
    for question in questions:
        question_result = results_by_label.get(question.label)
        if question_result is None:
            raise ReportExportError(
                f"Não há resultado de correção para a questão {question.label}."
            )
        sections.append(
            QuestionSection(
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
        )

    return ReportContent(
        title=REPORT_TITLE,
        lgpd_note=LGPD_NOTE,
        sections=sections,
        total_score=result.total_score,
        total_max_score=result.total_max_score,
    )


_MARKDOWN_SPECIAL_CHARS = frozenset("\\`*_{}[]()#+-.!|>~")


def _format_score(value: float) -> str:
    """Format a score with one decimal and a pt-BR decimal comma."""
    return f"{value:.1f}".replace(".", ",")


def _escape_markdown(text: str) -> str:
    """Escape Markdown control syntax so arbitrary text renders literally."""
    return "".join(
        f"\\{char}" if char in _MARKDOWN_SPECIAL_CHARS else char for char in text
    )


def _safe_pdf_text(text: str) -> str:
    """Replace characters outside Latin-1 with the safe glyph.

    The core PDF font only covers Latin-1, so arbitrary transcription Unicode
    (emoji, CJK, math symbols) degrades to ``SAFE_GLYPH`` instead of raising.
    """
    safe_chars: list[str] = []
    for char in text:
        try:
            char.encode("latin-1")
        except UnicodeEncodeError:
            safe_chars.append(SAFE_GLYPH)
        else:
            safe_chars.append(char)
    return "".join(safe_chars)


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

    for section in content.sections:
        lines.extend(
            [
                f"## Questão {section.label}",
                "",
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
            [
                f"**{HEADING_FEEDBACK}:**",
                "",
                _escape_markdown(section.feedback),
                "",
            ]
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

    for section in content.sections:
        _pdf_write(pdf, f"Questão {section.label}", size=13.0, bold=True, height=7.0)
        pdf.ln(1)

        _pdf_write(pdf, f"{HEADING_STATEMENT}:", bold=True)
        _pdf_write(pdf, section.statement)
        pdf.ln(1)

        _pdf_write(pdf, f"{HEADING_RESPONSE}:", bold=True)
        _pdf_write(pdf, section.response)
        pdf.ln(1)

        _pdf_write(
            pdf,
            f"{HEADING_SCORE}: {_format_score(section.score)} / {_format_score(section.max_score)}",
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
        _pdf_write(pdf, section.feedback)
        pdf.ln(4)

    return bytes(pdf.output())
