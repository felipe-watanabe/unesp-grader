"""Unit tests for deterministic question enumeration and detection."""

from __future__ import annotations

from src.pipeline.questions import (
    Question,
    detect_questions,
    detect_questions_from_text,
    match_sections,
    parse_enumeration,
    parse_question_header,
)
from src.pipeline.transcriber import Transcription, TranscriptionLine


def _transcription(*textos: str) -> Transcription:
    linhas = [
        TranscriptionLine(numero=index, texto=texto) for index, texto in enumerate(textos, start=1)
    ]
    return Transcription(linhas=linhas, total_linhas_validas=len(linhas))


def test_question_validates_label_and_texto() -> None:
    """TRSC-07: a question carries a string label and its text."""
    question = Question(label="1", texto="Resolva a equação.")

    assert Question.model_fields["label"].annotation is str
    assert Question.model_fields["texto"].annotation is str
    assert question.label == "1"
    assert question.texto == "Resolva a equação."


def test_parse_numeric_dot_enumeration() -> None:
    """TRSC-08: ``1.`` is a numeric enumeration normalized to ``1``."""
    assert parse_enumeration("1. Resolva a equação.") == "1"


def test_parse_alphanumeric_without_separator() -> None:
    """TRSC-08: ``1a`` is an alphanumeric enumeration normalized to ``1a``."""
    assert parse_enumeration("1a Faça o gráfico.") == "1a"


def test_parse_alphanumeric_second_label() -> None:
    """TRSC-08: ``1b`` is an alphanumeric enumeration normalized to ``1b``."""
    assert parse_enumeration("1b Calcule o valor.") == "1b"


def test_parse_alphabetic_paren_enumeration() -> None:
    """TRSC-08: ``a)`` is an alphabetic enumeration normalized to ``a``."""
    assert parse_enumeration("a) Primeira alternativa.") == "a"


def test_parse_alphabetic_second_label() -> None:
    """TRSC-08: ``b)`` is an alphabetic enumeration normalized to ``b``."""
    assert parse_enumeration("b) Segunda alternativa.") == "b"


def test_parse_roman_enumeration() -> None:
    """TRSC-08: ``I.`` and ``II.`` are roman enumerations normalized to their numerals."""
    assert parse_enumeration("I. Primeiro item.") == "I"
    assert parse_enumeration("II. Segundo item.") == "II"


def test_parse_non_enumeration_returns_none() -> None:
    """TRSC-08: a line without a leading enumeration has no label."""
    assert parse_enumeration("resposta qualquer do aluno") is None


def test_parse_numeric_paren_enumeration() -> None:
    """TRSC-08/AD-006: ``1)`` is a numeric enumeration normalized to ``1``."""
    assert parse_enumeration("1) Resolva a equação.") == "1"


def test_parse_alphabetic_dot_enumeration() -> None:
    """TRSC-08/AD-006: ``a.`` is an alphabetic enumeration normalized to ``a``."""
    assert parse_enumeration("a. Primeira alternativa.") == "a"


def test_detect_questions_splits_numeric_statement() -> None:
    """TRSC-07: numeric enumerations split the statement into labeled questions."""
    transcription = _transcription(
        "1. Resolva a equação.",
        "2. Calcule a área.",
        "3. Explique o resultado.",
    )

    questions = detect_questions(transcription)

    assert [question.label for question in questions] == ["1", "2", "3"]
    assert [question.texto for question in questions] == [
        "1. Resolva a equação.",
        "2. Calcule a área.",
        "3. Explique o resultado.",
    ]


def test_detect_questions_groups_multi_line_body() -> None:
    """TRSC-07: continuation lines belong to the preceding question."""
    transcription = _transcription(
        "1. Primeira questão",
        "com continuação",
        "e mais uma linha",
        "2. Segunda questão",
    )

    questions = detect_questions(transcription)

    assert [question.label for question in questions] == ["1", "2"]
    assert questions[0].texto == "1. Primeira questão\ncom continuação\ne mais uma linha"
    assert questions[1].texto == "2. Segunda questão"


def test_detect_questions_recognizes_mixed_styles() -> None:
    """TRSC-08: numeric, alphanumeric, alphabetic, and roman labels all split."""
    transcription = _transcription(
        "1. Numérica",
        "1a Alfa numérica",
        "a) Alfabética",
        "I. Romana",
    )

    questions = detect_questions(transcription)

    assert [question.label for question in questions] == ["1", "1a", "a", "I"]
    assert [question.texto for question in questions] == [
        "1. Numérica",
        "1a Alfa numérica",
        "a) Alfabética",
        "I. Romana",
    ]


def test_detect_questions_without_enumeration_returns_single_unlabeled() -> None:
    """TRSC-07 edge case: no enumeration yields one unlabeled question."""
    transcription = _transcription(
        "Este enunciado não tem enumeração",
        "e segue em duas linhas",
    )

    questions = detect_questions(transcription)

    assert len(questions) == 1
    assert questions[0].label == ""
    assert questions[0].texto == "Este enunciado não tem enumeração\ne segue em duas linhas"


def test_detect_questions_preserves_text_verbatim() -> None:
    """TRSC-02/TRSC-07: spelling and formatting survive question detection."""
    transcription = _transcription(
        "1. Calcule a area do triangulo",
        "2. Explique por que a soma e positiva",
    )

    questions = detect_questions(transcription)

    assert questions[0].texto == "1. Calcule a area do triangulo"
    assert questions[1].texto == "2. Explique por que a soma e positiva"


def test_detect_questions_empty_transcription_returns_empty_list() -> None:
    """TRSC-07 edge case: an empty transcription has no questions."""
    transcription = Transcription(linhas=[], total_linhas_validas=0)

    assert detect_questions(transcription) == []


def test_detect_questions_from_text_splits_numeric_lines() -> None:
    """TXT-01: numeric enumerations in raw text split into labeled questions."""
    text = "1. Resolva a equação.\n2. Calcule a área."

    questions = detect_questions_from_text(text)

    assert [question.label for question in questions] == ["1", "2"]


def test_detect_questions_from_text_labels_subitems_under_header() -> None:
    """TXT-01: a header plus alphabetic items yields combined labels ``1a``/``1b``."""
    text = "Questão 1\na) Primeiro item.\nb) Segundo item."

    questions = detect_questions_from_text(text)

    assert [question.label for question in questions] == ["1a", "1b"]


def test_detect_questions_from_text_without_enumeration_returns_single_unlabeled() -> None:
    """TXT-02 edge case: plain text yields a single unlabeled question."""
    text = "Este enunciado não tem enumeração."

    questions = detect_questions_from_text(text)

    assert len(questions) == 1
    assert questions[0].label == ""
    assert questions[0].texto == text


def test_detect_questions_from_text_empty_and_whitespace_return_empty() -> None:
    """TXT-04 edge case: empty and whitespace-only text have no questions."""
    assert detect_questions_from_text("") == []
    assert detect_questions_from_text("   \n\t\n  ") == []


def test_match_sections_maps_numeric_paren_labels() -> None:
    """TRSC-09: response sections labeled ``1)``/``2)`` map to questions ``1``/``2``."""
    transcription = _transcription(
        "1) Primeira resposta.",
        "2) Segunda resposta.",
    )
    questions = [
        Question(label="1", texto="Pergunta 1"),
        Question(label="2", texto="Pergunta 2"),
    ]

    sections = match_sections(transcription, questions)

    assert sections == {
        "1": "1) Primeira resposta.",
        "2": "2) Segunda resposta.",
    }


def test_match_sections_groups_multi_line_section() -> None:
    """TRSC-09: a section spans lines until the next label."""
    transcription = _transcription(
        "1) Primeira resposta.",
        "linha extra da resposta",
        "outra linha extra",
        "2) Segunda resposta.",
    )
    questions = [
        Question(label="1", texto="Pergunta 1"),
        Question(label="2", texto="Pergunta 2"),
    ]

    sections = match_sections(transcription, questions)

    assert sections["1"] == ("1) Primeira resposta.\nlinha extra da resposta\noutra linha extra")
    assert sections["2"] == "2) Segunda resposta."


def test_match_sections_maps_out_of_order_labels_by_label() -> None:
    """TRSC-09: sections in a different order than the questions still map by label."""
    transcription = _transcription(
        "2) Resposta da segunda.",
        "1) Resposta da primeira.",
    )
    questions = [
        Question(label="1", texto="Pergunta 1"),
        Question(label="2", texto="Pergunta 2"),
    ]

    sections = match_sections(transcription, questions)

    assert sections["1"] == "1) Resposta da primeira."
    assert sections["2"] == "2) Resposta da segunda."


def test_match_sections_omits_question_without_section() -> None:
    """TRSC-09: a question with no matching section is absent."""
    transcription = _transcription("1) Resposta da primeira.")
    questions = [
        Question(label="1", texto="Pergunta 1"),
        Question(label="2", texto="Pergunta 2"),
    ]

    sections = match_sections(transcription, questions)

    assert sections == {"1": "1) Resposta da primeira."}
    assert "2" not in sections


def test_match_sections_matches_alphanumeric_labels() -> None:
    """TRSC-09: alphanumeric labels ``1a``/``1b`` match their sections."""
    transcription = _transcription(
        "1a Resposta do item a.",
        "1b Resposta do item b.",
    )
    questions = [
        Question(label="1a", texto="Item a"),
        Question(label="1b", texto="Item b"),
    ]

    sections = match_sections(transcription, questions)

    assert sections == {
        "1a": "1a Resposta do item a.",
        "1b": "1b Resposta do item b.",
    }


def test_parse_question_header_recognizes_questao() -> None:
    """TRSC-08: ``Questão N`` headers are recognized with a zero-normalized number."""
    assert parse_question_header("Questão 1") == "1"
    assert parse_question_header("QUESTÃO 02") == "2"
    assert parse_question_header("Questao 3") == "3"


def test_parse_question_header_recognizes_resolucao() -> None:
    """TRSC-08: ``Resolução N`` answer-key headers are recognized like questions."""
    assert parse_question_header("Resolução 1") == "1"
    assert parse_question_header("RESOLUÇÃO 04") == "4"
    assert parse_question_header("Resolucao 2") == "2"


def test_parse_question_header_rejects_non_header() -> None:
    """TRSC-08: a line that is not a question header has no header number."""
    assert parse_question_header("1. Resolva a equação.") is None
    assert parse_question_header("a) Primeiro item.") is None
    assert parse_question_header("RESOLUÇÃO E RESPOSTA") is None


def test_detect_questions_labels_subitems_with_header() -> None:
    """TRSC-08: alphabetic sub-items under a header inherit its number (1a, 1b, 2a)."""
    transcription = _transcription(
        "Questão 1",
        "a) Primeiro item.",
        "b) Segundo item.",
        "Questão 2",
        "a) Item da segunda.",
    )

    questions = detect_questions(transcription)

    assert [question.label for question in questions] == ["1a", "1b", "2a"]
    assert [question.texto for question in questions] == [
        "a) Primeiro item.",
        "b) Segundo item.",
        "a) Item da segunda.",
    ]


def test_detect_questions_captures_source_text_as_enunciado() -> None:
    """TRSC-08: source text and reference before the sub-items become the enunciado."""
    transcription = _transcription(
        "QUESTÃO 01",
        "Analise a imagem e leia o excerto.",
        "(Mary Beard. SPQR: uma história da Roma Antiga, 2015.)",
        "a) Como um mito se relaciona ao estudo da história?",
        "b) Explique a frase citada.",
    )

    questions = detect_questions(transcription)

    assert [question.label for question in questions] == ["1a", "1b"]
    assert questions[0].enunciado == (
        "Analise a imagem e leia o excerto.\n(Mary Beard. SPQR: uma história da Roma Antiga, 2015.)"
    )
    assert questions[1].enunciado == questions[0].enunciado


def test_detect_questions_no_source_has_empty_enunciado() -> None:
    """TRSC-08: a header followed directly by items has no source enunciado."""
    transcription = _transcription("Questão 1", "a) Item a.", "b) Item b.")

    questions = detect_questions(transcription)

    assert [question.label for question in questions] == ["1a", "1b"]
    assert all(question.enunciado == "" for question in questions)


def test_detect_questions_labels_subitems_with_numeric_header() -> None:
    """TRSC-08: a numeric header followed by alphabetic items combines into 1a, 1b."""
    transcription = _transcription(
        "1. Primeira questão",
        "a) Item a.",
        "b) Item b.",
        "2. Segunda questão",
        "a) Item a.",
    )

    questions = detect_questions(transcription)

    assert [question.label for question in questions] == ["1a", "1b", "2a"]


def test_detect_questions_header_without_subitems_is_its_own_question() -> None:
    """TRSC-08: a header with no sub-items remains a leaf question (1, 2)."""
    transcription = _transcription(
        "Questão 1",
        "Primeira questão sem subitens.",
        "Questão 2",
        "Segunda questão sem subitens.",
    )

    questions = detect_questions(transcription)

    assert [question.label for question in questions] == ["1", "2"]


def test_detect_questions_ignores_numbered_quotes_in_body() -> None:
    """TRSC-08: numbered verses inside a ``Questão 03`` body are content, not questions."""
    transcription = _transcription(
        "Questão 03",
        "Leia trechos de um manifesto lançado na Europa em 1909.",
        "3. Tendo a literatura até aqui enaltecido a imobilidade pensativa.",
        "4. Nós declaramos que o esplendor do mundo se enriqueceu.",
        "7. Não há mais beleza senão na luta.",
        "a) Que movimento esse manifesto iniciou?",
        "b) Relacione esse manifesto com o momento político.",
    )

    questions = detect_questions(transcription)

    assert [question.label for question in questions] == ["3a", "3b"]


def test_detect_questions_ignores_roman_quotes_in_subitem_body() -> None:
    """TRSC-08: roman-numeral quotes listed under a sub-item are content, not questions."""
    transcription = _transcription(
        "QUESTÃO 32",
        "a) Considere os seguintes trechos do primeiro capítulo:",
        "I. \u201cRubião fitava a enseada, eram oito horas da manhã.\u201d",
        "II. \u201cCotejava o passado com o presente.\u201d",
        "III. \u201cVejam como Deus escreve direito por linhas tortas.\u201d",
        "IV. \u201cNão casou; ambos morreram.\u201d",
        "b) Identifique os sujeitos dos verbos sublinhados.",
    )

    questions = detect_questions(transcription)

    assert [question.label for question in questions] == ["32a", "32b"]


def test_detect_questions_literal_header_with_numbered_body_is_leaf() -> None:
    """TRSC-08: a ``Questão N`` with no sub-items and numbered quotes is one leaf."""
    transcription = _transcription(
        "Questão 2",
        "3. Um verso numerado.",
        "4. Outro verso numerado.",
        "Questão 3",
        "a) Item da terceira.",
    )

    questions = detect_questions(transcription)

    assert [question.label for question in questions] == ["2", "3a"]


def test_match_sections_maps_subitem_labels_under_headers() -> None:
    """TRSC-09: response sub-items under a header map to the combined labels."""
    transcription = _transcription(
        "Questão 1",
        "a) Resposta do item a.",
        "b) Resposta do item b.",
        "Questão 2",
        "a) Resposta da segunda.",
    )
    questions = [
        Question(label="1a", texto="Item a"),
        Question(label="1b", texto="Item b"),
        Question(label="2a", texto="Item a da segunda"),
    ]

    sections = match_sections(transcription, questions)

    assert sections == {
        "1a": "a) Resposta do item a.",
        "1b": "b) Resposta do item b.",
        "2a": "a) Resposta da segunda.",
    }


def test_detect_questions_normalizes_leading_zero() -> None:
    """TRSC-08: ``Questão 01`` yields labels ``1a``/``1b`` (no leading zero)."""
    transcription = _transcription(
        "Questão 01",
        "a) Primeiro item.",
        "b) Segundo item.",
    )

    questions = detect_questions(transcription)

    assert [question.label for question in questions] == ["1a", "1b"]


def test_detect_questions_stops_at_answer_boundary() -> None:
    """TRSC-07/AD-011: question detection stops at the answer boundary.

    An embedded statement (answer sheet) carries the printed question followed by
    the student's answer. Detection must keep only the printed items, not the
    duplicate items the student wrote under ``RESOLUÇÃO E RESPOSTA``.
    """
    transcription = _transcription(
        "Questão 01",
        "a) Item do enunciado.",
        "b) Item do enunciado.",
        "RASCUNHO",
        "RESOLUÇÃO E RESPOSTA",
        "a) Resposta do aluno.",
        "b) Resposta do aluno.",
    )

    questions = detect_questions(transcription)

    assert [question.label for question in questions] == ["1a", "1b"]
    assert [question.texto for question in questions] == [
        "a) Item do enunciado.",
        "b) Item do enunciado.",
    ]


def test_detect_questions_stops_at_dashed_answer_boundary() -> None:
    """TRSC-07/AD-011: the ``— RESOLUÇÃO E RESPOSTA —`` rule is framed by dashes.

    The Vunesp answer sheet prints the boundary rule with em-dashes on each side.
    Detection must still stop there, otherwise the student's re-labeled ``a)``/``b)``
    answer items inherit the question number and duplicate the printed labels.
    """
    transcription = _transcription(
        "Leia o trecho inicial para responder às questões 31 e 32.",
        "31.",
        "a) Item do enunciado a.",
        "b) Item do enunciado b.",
        "— RESOLUÇÃO E RESPOSTA —",
        "a) Resposta do aluno a.",
        "b) Resposta do aluno b.",
    )

    questions = detect_questions(transcription)

    assert [question.label for question in questions] == ["31a", "31b"]
    assert [question.texto for question in questions] == [
        "Leia o trecho inicial para responder às questões 31 e 32.\na) Item do enunciado a.",
        "b) Item do enunciado b.",
    ]


def test_match_sections_maps_answer_items_after_dashed_boundary() -> None:
    """TRSC-09: a dashed ``— RESOLUÇÃO E RESPOSTA —`` boundary also maps answers."""
    transcription = _transcription(
        "Questão 01",
        "a) Item do enunciado a.",
        "b) Item do enunciado b.",
        "— RESOLUÇÃO E RESPOSTA —",
        "a) Resposta do aluno a.",
        "b) Resposta do aluno b.",
    )
    questions = [
        Question(label="1a", texto="Item a"),
        Question(label="1b", texto="Item b"),
    ]

    sections = match_sections(transcription, questions)

    assert sections == {
        "1a": "a) Resposta do aluno a.",
        "1b": "b) Resposta do aluno b.",
    }


def test_match_sections_maps_answer_items_after_boundary() -> None:
    """TRSC-09: answer sections come after ``RESOLUÇÃO E RESPOSTA``, not before."""
    transcription = _transcription(
        "Questão 01",
        "a) Item do enunciado.",
        "b) Item do enunciado.",
        "RASCUNHO",
        "RESOLUÇÃO E RESPOSTA",
        "a) Resposta do aluno a.",
        "b) Resposta do aluno b.",
    )
    questions = [
        Question(label="1a", texto="Item a"),
        Question(label="1b", texto="Item b"),
    ]

    sections = match_sections(transcription, questions)

    assert sections == {
        "1a": "a) Resposta do aluno a.",
        "1b": "b) Resposta do aluno b.",
    }


def test_match_sections_only_answered_subitem_omits_unanswered() -> None:
    """TRSC-09: printed sub-items before the boundary are not student answers."""
    transcription = _transcription(
        "Questão 16",
        "a) Item do enunciado a.",
        "b) Item do enunciado b.",
        "RESOLUÇÃO E RESPOSTA",
        "a) Resposta do aluno a.",
    )
    questions = [
        Question(label="16a", texto="Item a"),
        Question(label="16b", texto="Item b"),
    ]

    sections = match_sections(transcription, questions)

    assert sections == {"16a": "a) Resposta do aluno a."}
    assert "16b" not in sections


def test_match_sections_maps_resolucao_header() -> None:
    """TRSC-09: a ``Resolução N`` answer-key header maps to the question labels."""
    transcription = _transcription(
        "Resolução 1",
        "a) Gabarito do item a.",
        "b) Gabarito do item b.",
        "Resolução 2",
        "a) Outra questão.",
    )
    questions = [
        Question(label="1a", texto="Item a"),
        Question(label="1b", texto="Item b"),
    ]

    sections = match_sections(transcription, questions)

    assert sections == {
        "1a": "a) Gabarito do item a.",
        "1b": "b) Gabarito do item b.",
    }
