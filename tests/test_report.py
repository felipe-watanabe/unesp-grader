"""Unit tests for the pt-BR report constants, content builder, and renderers."""

from __future__ import annotations

import pytest

from src.export import report
from src.export.report import (
    KEY_SOURCE_LABELS,
    LGPD_NOTE,
    REPORT_TITLE,
    SAFE_GLYPH,
    SECTION_HEADINGS,
    QuestionSection,
    ReportContent,
    ReportExportError,
    build_report_content,
)
from src.pipeline.evaluator import (
    EvaluationResult,
    KeySource,
    QuestionInput,
    QuestionResult,
    StepFeedback,
)


def test_report_module_imports_cleanly() -> None:
    """EXPT-01/EXPT-03: the report module exposes its public constants."""
    assert report.REPORT_TITLE
    assert report.LGPD_NOTE
    assert report.SAFE_GLYPH
    assert report.KEY_SOURCE_LABELS


def test_lgpd_note_is_short_pt_br_with_retention_and_anonymization() -> None:
    """EXPT-03: the header note discloses data retention and anonymization in pt-BR."""
    note = LGPD_NOTE.strip()
    assert note
    assert "LGPD" in note
    assert "retenção" in note.lower()
    assert "anonimiz" in note.lower()
    assert "seguro" in note.lower()


def test_report_title_is_non_empty_pt_br() -> None:
    """EXPT-01: the report carries a pt-BR title."""
    assert REPORT_TITLE.strip()
    assert "Relatório" in REPORT_TITLE


def test_section_headings_are_non_empty_pt_br() -> None:
    """EXPT-01: every section heading is a non-empty pt-BR string."""
    assert len(SECTION_HEADINGS) == 6
    for heading in SECTION_HEADINGS:
        assert isinstance(heading, str)
        assert heading.strip()
    assert any(char in "".join(SECTION_HEADINGS) for char in "áéíóúâêôãõç")


def test_safe_glyph_is_ascii_question_mark() -> None:
    """EXPT-02 edge case: the fallback glyph is ASCII and font-encodable."""
    assert SAFE_GLYPH == "?"


def test_key_source_labels_are_non_empty_pt_br() -> None:
    """EXPT-01: both key sources have human-readable pt-BR labels."""
    assert set(KEY_SOURCE_LABELS) == {KeySource.UPLOADED, KeySource.AI_DERIVED}
    for label in KEY_SOURCE_LABELS.values():
        assert isinstance(label, str)
        assert label.strip()
        assert "Gabarito" in label
    assert len(set(KEY_SOURCE_LABELS.values())) == 2


def _make_step(
    step: int = 1,
    title: str = "Cálculo da área",
    maximum_points: float = 5.0,
    awarded_points: float = 2.0,
    rationale: str = "Aplicou a fórmula correta, mas errou a unidade.",
) -> StepFeedback:
    return StepFeedback(
        step=step,
        title=title,
        maximum_points=maximum_points,
        awarded_points=awarded_points,
        rationale=rationale,
    )


def _make_question_input(
    label: str,
    statement: str,
    response_section: str,
    max_score: float = 10.0,
    answer_key_section: str | None = "Gabarito",
) -> QuestionInput:
    return QuestionInput(
        label=label,
        statement=statement,
        response_section=response_section,
        answer_key_section=answer_key_section,
        max_score=max_score,
    )


def _make_question_result(
    label: str,
    *,
    score: float = 6.0,
    max_score: float = 10.0,
    key_source: KeySource = KeySource.UPLOADED,
    derived_answer: str | None = None,
    steps: list[StepFeedback] | None = None,
    feedback: str = "Bom trabalho.",
) -> QuestionResult:
    return QuestionResult(
        label=label,
        key_source=key_source,
        derived_answer=derived_answer,
        score=score,
        max_score=max_score,
        steps=steps if steps is not None else [_make_step()],
        feedback=feedback,
    )


def test_build_two_questions_yields_two_matched_sections() -> None:
    """EXPT-01: one section per question, joined by label (not by index)."""
    questions = [
        _make_question_input("1", "Enunciado 1", "Resposta 1"),
        _make_question_input("2", "Enunciado 2", "Resposta 2"),
    ]
    step = _make_step()
    results = [
        _make_question_result("2", score=4.0),
        _make_question_result("1", score=6.0, steps=[step]),
    ]
    result = EvaluationResult(questions=results, total_score=10.0, total_max_score=20.0)

    content = build_report_content(questions=questions, result=result)

    assert len(content.sections) == 2
    first, second = content.sections
    assert isinstance(first, QuestionSection)
    assert first.label == "1"
    assert first.statement == "Enunciado 1"
    assert first.response == "Resposta 1"
    assert first.score == 6.0
    assert first.max_score == 10.0
    assert first.key_source == KeySource.UPLOADED
    assert first.steps == [step]
    assert first.feedback == "Bom trabalho."
    assert second.label == "2"
    assert second.statement == "Enunciado 2"
    assert second.response == "Resposta 2"
    assert second.score == 4.0


def test_build_without_result_raises_pt_br_error() -> None:
    """Edge case: a report without a completed evaluation fails clearly in pt-BR."""
    questions = [_make_question_input("1", "Enunciado", "Resposta")]

    with pytest.raises(ReportExportError) as excinfo:
        build_report_content(questions=questions, result=None)

    assert "avaliação concluída" in str(excinfo.value)


def test_build_ai_derived_carries_derived_answer() -> None:
    """EXPT-01: an AI-derived key passes its derived answer into the section."""
    questions = [
        _make_question_input("1", "Enunciado", "Resposta", answer_key_section=None),
    ]
    result = EvaluationResult(
        questions=[
            _make_question_result(
                "1",
                key_source=KeySource.AI_DERIVED,
                derived_answer="Resposta correta derivada.",
            )
        ],
        total_score=6.0,
        total_max_score=10.0,
    )

    section = build_report_content(questions=questions, result=result).sections[0]

    assert section.key_source == KeySource.AI_DERIVED
    assert section.derived_answer == "Resposta correta derivada."


def test_build_uploaded_key_has_no_derived_answer() -> None:
    """EXPT-01: an uploaded key produces a section with no derived answer."""
    questions = [_make_question_input("1", "Enunciado", "Resposta")]
    result = EvaluationResult(
        questions=[_make_question_result("1", key_source=KeySource.UPLOADED)],
        total_score=6.0,
        total_max_score=10.0,
    )

    section = build_report_content(questions=questions, result=result).sections[0]

    assert section.derived_answer is None


def test_build_totals_echo_the_evaluation_result() -> None:
    """EXPT-01: the report totals are carried through from the evaluation."""
    questions = [_make_question_input("1", "Enunciado", "Resposta")]
    result = EvaluationResult(
        questions=[_make_question_result("1")],
        total_score=12.5,
        total_max_score=20.0,
    )

    content = build_report_content(questions=questions, result=result)

    assert content.total_score == 12.5
    assert content.total_max_score == 20.0


def test_build_empty_selection_yields_empty_sections_and_zero_totals() -> None:
    """EXPT-01: an empty selection renders no sections and zero totals without raising."""
    result = EvaluationResult(questions=[], total_score=0.0, total_max_score=0.0)

    content = build_report_content(questions=[], result=result)

    assert isinstance(content, ReportContent)
    assert content.sections == []
    assert content.total_score == 0.0
    assert content.total_max_score == 0.0
