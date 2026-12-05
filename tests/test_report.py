"""Unit tests for the pt-BR report constants, content builder, and renderers."""

from __future__ import annotations

import pymupdf as fitz
import pytest

from src.export import report
from src.export.report import (
    HEADING_DERIVED_ANSWER,
    HEADING_FEEDBACK,
    HEADING_FULL_STATEMENT,
    HEADING_GAPS,
    HEADING_KEY_SOURCE,
    HEADING_RESPONSE,
    HEADING_SCORE,
    HEADING_STATEMENT,
    HEADING_STEPS,
    HEADING_STRENGTHS,
    HEADING_STUDY_GUIDANCE,
    HEADING_SUBQUESTION,
    HEADING_TOTALS,
    KEY_SOURCE_LABELS,
    LGPD_NOTE,
    REPORT_TITLE,
    SAFE_GLYPH,
    SECTION_HEADINGS,
    QuestionGroup,
    QuestionSection,
    ReportContent,
    ReportExportError,
    _safe_pdf_text,
    build_report_content,
    render_markdown,
    render_pdf,
)
from src.pipeline.evaluator import (
    EvaluationResult,
    Feedback,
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
    assert len(SECTION_HEADINGS) == 11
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
    enunciado: str = "",
) -> QuestionInput:
    return QuestionInput(
        label=label,
        statement=statement,
        response_section=response_section,
        answer_key_section=answer_key_section,
        max_score=max_score,
        enunciado=enunciado,
    )


def _make_question_result(
    label: str,
    *,
    score: float = 6.0,
    max_score: float = 10.0,
    key_source: KeySource = KeySource.UPLOADED,
    derived_answer: str | None = None,
    steps: list[StepFeedback] | None = None,
    feedback: Feedback | None = None,
) -> QuestionResult:
    return QuestionResult(
        label=label,
        key_source=key_source,
        derived_answer=derived_answer,
        score=score,
        max_score=max_score,
        steps=steps if steps is not None else [_make_step()],
        feedback=feedback if feedback is not None else Feedback(strengths="Bom trabalho."),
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
    assert isinstance(first, QuestionGroup)
    assert first.label == "1"
    assert first.enunciado == ""
    assert len(first.sections) == 1
    section = first.sections[0]
    assert isinstance(section, QuestionSection)
    assert section.label == "1"
    assert section.statement == "Enunciado 1"
    assert section.response == "Resposta 1"
    assert section.score == 6.0
    assert section.max_score == 10.0
    assert section.key_source == KeySource.UPLOADED
    assert section.steps == [step]
    assert section.feedback == Feedback(strengths="Bom trabalho.")
    assert second.label == "2"
    assert second.sections[0].statement == "Enunciado 2"
    assert second.sections[0].response == "Resposta 2"
    assert second.sections[0].score == 4.0


def test_build_groups_subquestions_under_parent_with_enunciado() -> None:
    """EXPT-01: sub-questions sharing a parent are grouped with its enunciado once."""
    questions = [
        _make_question_input(
            "1a", "a) Como um mito se relaciona?", "Resposta a", enunciado="Texto-fonte."
        ),
        _make_question_input("1b", "b) Explique a frase.", "Resposta b", enunciado="Texto-fonte."),
    ]
    result = EvaluationResult(
        questions=[_make_question_result("1a"), _make_question_result("1b")],
        total_score=12.0,
        total_max_score=20.0,
    )

    content = build_report_content(questions=questions, result=result)

    assert len(content.sections) == 1
    group = content.sections[0]
    assert group.label == "1"
    assert group.enunciado == "Texto-fonte."
    assert [section.label for section in group.sections] == ["1a", "1b"]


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

    section = build_report_content(questions=questions, result=result).sections[0].sections[0]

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

    section = build_report_content(questions=questions, result=result).sections[0].sections[0]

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


def _make_section(
    label: str = "1",
    *,
    statement: str = "Enunciado da questão",
    response: str = "Resposta do estudante",
    score: float = 6.0,
    max_score: float = 10.0,
    key_source: KeySource = KeySource.UPLOADED,
    derived_answer: str | None = None,
    steps: list[StepFeedback] | None = None,
    feedback: Feedback | None = None,
) -> QuestionSection:
    return QuestionSection(
        label=label,
        statement=statement,
        response=response,
        score=score,
        max_score=max_score,
        key_source=key_source,
        derived_answer=derived_answer,
        steps=steps if steps is not None else [_make_step()],
        feedback=feedback
        if feedback is not None
        else Feedback(
            strengths="Você acertou a fórmula.",
            gaps="Faltou a unidade de medida.",
            study_guidance="Revise unidades de medida.",
        ),
    )


def _make_group(
    label: str = "1",
    *,
    enunciado: str = "",
    sections: list[QuestionSection] | None = None,
) -> QuestionGroup:
    return QuestionGroup(
        label=label,
        enunciado=enunciado,
        sections=sections if sections is not None else [_make_section(label=label)],
    )


def _make_content(
    sections: list[QuestionGroup] | None = None,
    *,
    total_score: float = 9.0,
    total_max_score: float = 20.0,
) -> ReportContent:
    return ReportContent(
        title=REPORT_TITLE,
        lgpd_note=LGPD_NOTE,
        sections=sections if sections is not None else [_make_group()],
        total_score=total_score,
        total_max_score=total_max_score,
    )


def test_render_markdown_returns_non_empty_string() -> None:
    """EXPT-01: the Markdown renderer yields a non-empty string."""
    markdown = render_markdown(_make_content())

    assert isinstance(markdown, str)
    assert markdown.strip()


def test_render_markdown_header_has_title_and_lgpd_before_sections() -> None:
    """EXPT-03: the title and LGPD note appear before any question section."""
    markdown = render_markdown(_make_content())

    assert REPORT_TITLE in markdown
    assert LGPD_NOTE in markdown
    assert markdown.index(REPORT_TITLE) < markdown.index(LGPD_NOTE)
    assert markdown.index(LGPD_NOTE) < markdown.index("## Questão 1")


def test_render_markdown_renders_one_section_per_question_by_label() -> None:
    """EXPT-01: each question section is introduced by its label."""
    content = _make_content([_make_group("1"), _make_group("2")])

    markdown = render_markdown(content)

    assert markdown.count("## Questão ") == 2
    assert "## Questão 1" in markdown
    assert "## Questão 2" in markdown


def test_render_markdown_renders_statement_and_response() -> None:
    """EXPT-01: the question statement and the student response are rendered."""
    section = _make_section(
        statement="Qual é a área do triângulo?",
        response="A área é 12 cm²",
    )

    markdown = render_markdown(_make_content([_make_group(sections=[section])]))

    assert "Qual é a área do triângulo?" in markdown
    assert "A área é 12 cm²" in markdown


def test_render_markdown_renders_score_and_max_score() -> None:
    """EXPT-01: the per-question score shows awarded over maximum points."""
    section = _make_section(score=6.0, max_score=10.0)

    markdown = render_markdown(_make_content([_make_group(sections=[section])]))

    assert f"**{HEADING_SCORE}:** 6,0 / 10,0" in markdown


def test_render_markdown_renders_each_step_with_partial_credit() -> None:
    """EXPT-01: every step shows its title, partial credit, and rationale."""
    step = _make_step(
        title="Cálculo da área",
        awarded_points=2.0,
        maximum_points=5.0,
        rationale="Uso correto da fórmula",
    )
    section = _make_section(steps=[step])

    markdown = render_markdown(_make_content([_make_group(sections=[section])]))

    assert "Cálculo da área" in markdown
    assert "2,0 / 5,0" in markdown
    assert "Uso correto da fórmula" in markdown


def test_render_markdown_renders_feedback() -> None:
    """EXPT-01: the section renders the feedback text."""
    section = _make_section(feedback=Feedback(gaps="Reveja as unidades de medida"))

    markdown = render_markdown(_make_content([_make_group(sections=[section])]))

    assert "Reveja as unidades de medida" in markdown


def test_render_markdown_renders_three_part_feedback() -> None:
    """EXPT-01: the three didactic feedback parts render under labeled headings."""
    section = _make_section(
        feedback=Feedback(
            strengths="Você citou corretamente o trecho",
            gaps="Faltou explicar por quê",
            study_guidance="Revise suserania e vassalagem",
        )
    )

    markdown = render_markdown(_make_content([_make_group(sections=[section])]))

    assert f"**{HEADING_STRENGTHS}:**" in markdown
    assert "Você citou corretamente o trecho" in markdown
    assert f"**{HEADING_GAPS}:**" in markdown
    assert "Faltou explicar por quê" in markdown
    assert f"**{HEADING_STUDY_GUIDANCE}:**" in markdown
    assert "Revise suserania e vassalagem" in markdown


def test_render_markdown_shows_enunciado_before_subquestions() -> None:
    """EXPT-01: the full enunciado appears once above the sub-question sections."""
    section_a = _make_section(label="1a", statement="a) Item a.")
    section_b = _make_section(label="1b", statement="b) Item b.")
    group = _make_group(
        "1", enunciado="Texto fonte e referência bibliográfica", sections=[section_a, section_b]
    )

    markdown = render_markdown(_make_content([group]))

    assert "## Questão 1" in markdown
    assert f"**{HEADING_FULL_STATEMENT}:**" in markdown
    assert "Texto fonte e referência bibliográfica" in markdown
    assert f"### {HEADING_SUBQUESTION} 1a" in markdown
    assert f"### {HEADING_SUBQUESTION} 1b" in markdown
    assert (
        markdown.index("## Questão 1")
        < markdown.index("Texto fonte e referência bibliográfica")
        < markdown.index(f"### {HEADING_SUBQUESTION} 1a")
    )


def test_render_markdown_ai_derived_section_has_answer_and_flag() -> None:
    """EXPT-01: an AI-derived key renders the derived answer and source flag."""
    section = _make_section(
        key_source=KeySource.AI_DERIVED,
        derived_answer="A resposta correta é 42",
    )

    markdown = render_markdown(_make_content([_make_group(sections=[section])]))

    assert HEADING_DERIVED_ANSWER in markdown
    assert "A resposta correta é 42" in markdown
    assert KEY_SOURCE_LABELS[KeySource.AI_DERIVED] in markdown


def test_render_markdown_renders_totals_line() -> None:
    """EXPT-01: the header renders the total score over the total maximum."""
    content = _make_content(total_score=9.0, total_max_score=20.0)

    markdown = render_markdown(content)

    assert "**Pontuação total:** 9,0 / 20,0" in markdown


def test_render_markdown_escapes_markdown_syntax_in_user_text() -> None:
    """EXPT-01: Markdown syntax inside student or model text renders literally."""
    section = _make_section(
        statement="# Título\n*ênfase* [link](url)",
        response="**forte**",
    )

    markdown = render_markdown(_make_content([_make_group(sections=[section])]))

    assert "\\# Título" in markdown
    assert "\\*ênfase\\*" in markdown
    assert "\\[link\\]\\(url\\)" in markdown
    assert "\\*\\*forte\\*\\*" in markdown
    # A backslash-escaped "# Título" still contains the "# Título" substring, so
    # verify the raw heading is absent at a line boundary (where it would parse).
    assert "\n# Título" not in markdown
    # A backslash-escaped "[link](url)" breaks the "]" adjacency, so the raw link
    # form genuinely cannot appear.
    assert "[link](url)" not in markdown


def test_safe_pdf_text_keeps_ascii_unchanged() -> None:
    """EXPT-02: plain ASCII text passes through the glyph fallback unchanged."""
    text = "Questao 1: resultado = 42 pontos (aprox.)"

    assert _safe_pdf_text(text) == text


def test_safe_pdf_text_keeps_pt_br_accents_unchanged() -> None:
    """EXPT-02: every pt-BR accented letter is Latin-1 and survives unchanged."""
    text = "á é í ó ú â ê ô ã õ ç ü à"

    assert _safe_pdf_text(text) == text


def test_safe_pdf_text_replaces_non_latin1_characters() -> None:
    """EXPT-02 edge case: emoji and CJK outside Latin-1 become the safe glyph."""
    assert _safe_pdf_text("🫀") == SAFE_GLYPH
    assert _safe_pdf_text("漢") == SAFE_GLYPH
    assert _safe_pdf_text("∫") == SAFE_GLYPH


def test_safe_pdf_text_replaces_only_non_latin1_in_mixed_text() -> None:
    """EXPT-02 edge case: only unrepresentable characters are replaced."""
    text = "Área do triângulo 🫀 é 12 cm²"

    assert _safe_pdf_text(text) == f"Área do triângulo {SAFE_GLYPH} é 12 cm²"


def test_safe_pdf_text_returns_empty_string_for_empty_input() -> None:
    """EXPT-02: the empty string maps to the empty string."""
    assert _safe_pdf_text("") == ""


def test_safe_pdf_text_maps_smart_punctuation_to_ascii() -> None:
    """EXPT-02: curly quotes, dashes, and ellipses map to ASCII, not the safe glyph."""
    text = "\u201ccitação\u201d \u2014 \u2018aspas\u2019 \u2026 fim"

    assert _safe_pdf_text(text) == "\"citação\" - 'aspas' ... fim"


def test_safe_pdf_text_still_replaces_unrepresentable_symbols() -> None:
    """EXPT-02: emoji, CJK, and math symbols still degrade to the safe glyph."""
    assert _safe_pdf_text("\u201c\u201d\U0001fac0") == '""?'


def _extract_pdf_text(pdf_bytes: bytes) -> str:
    with fitz.open(stream=pdf_bytes, filetype="pdf") as document:
        return "\n".join(page.get_text() for page in document)


def _normalize_whitespace(text: str) -> str:
    return " ".join(text.split())


def test_render_pdf_returns_in_memory_pdf_bytes() -> None:
    """EXPT-02: the renderer yields a well-formed PDF in memory, never a file."""
    pdf_bytes = render_pdf(_make_content())

    assert isinstance(pdf_bytes, bytes)
    assert pdf_bytes.startswith(b"%PDF-")
    assert pdf_bytes.rstrip().endswith(b"%%EOF")


def test_render_pdf_is_deterministic() -> None:
    """EXPT-02: two renders are byte-identical and the creation date is pinned."""
    content = _make_content([_make_group("1"), _make_group("2")])

    first = render_pdf(content)
    assert first == render_pdf(content)
    # The pinned creation date (2000-01-01 UTC) must be embedded, so a live
    # timestamp would change the bytes and break cross-run determinism.
    assert b"D:20000101000000Z" in first


def test_render_pdf_header_has_title_lgpd_note_and_headings() -> None:
    """EXPT-02/EXPT-03: the PDF carries the title, LGPD note, and section headings."""
    text = _normalize_whitespace(_extract_pdf_text(render_pdf(_make_content())))

    assert REPORT_TITLE in text
    assert _normalize_whitespace(LGPD_NOTE) in text
    for heading in (
        HEADING_TOTALS,
        HEADING_STATEMENT,
        HEADING_RESPONSE,
        HEADING_SCORE,
        HEADING_KEY_SOURCE,
        HEADING_STEPS,
        HEADING_FEEDBACK,
        HEADING_STRENGTHS,
        HEADING_GAPS,
        HEADING_STUDY_GUIDANCE,
    ):
        assert heading in text


def test_render_pdf_renders_score_and_step_rationale() -> None:
    """EXPT-02: the PDF shows the per-question score and the step-by-step rationale."""
    step = _make_step(
        title="Cálculo da área",
        awarded_points=2.0,
        maximum_points=5.0,
        rationale="Uso correto da fórmula",
    )
    section = _make_section(score=6.0, max_score=10.0, steps=[step])

    text = _normalize_whitespace(
        _extract_pdf_text(render_pdf(_make_content([_make_group(sections=[section])])))
    )

    assert f"{HEADING_SCORE}: 6,0 / 10,0" in text
    assert "Cálculo da área - 2,0 / 5,0" in text
    assert "Uso correto da fórmula" in text


def test_render_pdf_renders_statement_and_response() -> None:
    """EXPT-02: the PDF carries the question statement and the student response."""
    section = _make_section(
        statement="Qual é a área do triângulo?",
        response="A área é 12 cm²",
    )

    text = _normalize_whitespace(
        _extract_pdf_text(render_pdf(_make_content([_make_group(sections=[section])])))
    )

    assert "Qual é a área do triângulo?" in text
    assert "A área é 12 cm²" in text


def test_render_pdf_replaces_non_latin1_characters_without_raising() -> None:
    """EXPT-02 edge case: unrepresentable Unicode degrades to the safe glyph."""
    section = _make_section(
        statement="Área 🫀 do triângulo",
        response="Resposta 🫀",
    )

    pdf_bytes = render_pdf(_make_content([_make_group(sections=[section])]))
    text = _normalize_whitespace(_extract_pdf_text(pdf_bytes))

    assert "🫀" not in text
    assert "Área ? do triângulo" in text
    assert "Resposta ?" in text
