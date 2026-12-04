"""Unit tests for deterministic question enumeration and detection."""

from __future__ import annotations

from src.pipeline.questions import Question, parse_enumeration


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
