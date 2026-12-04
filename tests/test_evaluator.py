"""Unit tests for the Stage 2 evaluation contract, prompt, and orchestration."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from src.pipeline.evaluator import (
    EnunciadoInput,
    EnunciadoSource,
    KeySource,
    QuestionInput,
)


def test_key_source_members_and_values() -> None:
    """EVAL-07: the key-source flag distinguishes uploaded from AI-derived answers."""
    assert set(KeySource) == {KeySource.UPLOADED, KeySource.AI_DERIVED}
    assert KeySource.UPLOADED.value == "uploaded"
    assert KeySource.AI_DERIVED.value == "ai_derived"


def test_enunciado_source_members_and_values() -> None:
    """EVAL-08/09: the enunciado arrives as typed text or as uploaded images."""
    assert set(EnunciadoSource) == {EnunciadoSource.TEXT, EnunciadoSource.FILE}
    assert EnunciadoSource.TEXT.value == "text"
    assert EnunciadoSource.FILE.value == "file"


def test_enunciado_input_text_mode_accepts_text() -> None:
    """EVAL-08: a text enunciado carries the statement as text."""
    enunciado = EnunciadoInput(source=EnunciadoSource.TEXT, text="Explique a fotossíntese.")

    assert enunciado.source is EnunciadoSource.TEXT
    assert enunciado.text == "Explique a fotossíntese."
    assert enunciado.image_data_urls == []


def test_enunciado_input_text_mode_rejects_empty_text() -> None:
    """EVAL-08 edge: a text enunciado without text is rejected."""
    with pytest.raises(ValidationError):
        EnunciadoInput(source=EnunciadoSource.TEXT, text="")


def test_enunciado_input_text_mode_rejects_missing_text() -> None:
    """EVAL-08 edge: a text enunciado with no text field is rejected."""
    with pytest.raises(ValidationError):
        EnunciadoInput(source=EnunciadoSource.TEXT)


def test_enunciado_input_file_mode_accepts_images() -> None:
    """EVAL-09: a file enunciado carries its rasterized page images."""
    urls = ["data:image/png;base64,abc"]
    enunciado = EnunciadoInput(source=EnunciadoSource.FILE, image_data_urls=urls)

    assert enunciado.source is EnunciadoSource.FILE
    assert enunciado.image_data_urls == urls


def test_enunciado_input_file_mode_rejects_missing_images() -> None:
    """EVAL-09 edge: a file enunciado with no images is rejected."""
    with pytest.raises(ValidationError):
        EnunciadoInput(source=EnunciadoSource.FILE)


def test_question_input_accepts_all_fields() -> None:
    """EVAL-01: a confirmed question carries its label, statement, sections, and score."""
    question = QuestionInput(
        label="1",
        statement="Calcule a área do círculo.",
        response_section="A = πr² = 12,56 cm²",
        answer_key_section="A = πr², com π ≈ 3,14.",
        max_score=2.0,
    )

    assert question.label == "1"
    assert question.statement == "Calcule a área do círculo."
    assert question.response_section == "A = πr² = 12,56 cm²"
    assert question.answer_key_section == "A = πr², com π ≈ 3,14."
    assert question.max_score == 2.0


def test_question_input_accepts_positive_max_score() -> None:
    """EVAL-01: any positive point value is a valid max_score."""
    question = QuestionInput(
        label="2",
        statement="Enuncie a lei de Ohm.",
        response_section="U = R · i",
        max_score=0.5,
    )

    assert question.max_score == 0.5


def test_question_input_rejects_zero_max_score() -> None:
    """EVAL-01 edge: a question worth zero points is rejected."""
    with pytest.raises(ValidationError):
        QuestionInput(
            label="3",
            statement="Explique a entropia.",
            response_section="A desordem aumenta.",
            max_score=0.0,
        )


def test_question_input_rejects_missing_max_score() -> None:
    """EVAL-01 edge: a confirmed question without max_score is rejected."""
    with pytest.raises(ValidationError):
        QuestionInput.model_validate(
            {
                "label": "4",
                "statement": "Defina inércia.",
                "response_section": "Tendência de manter o movimento.",
            }
        )


def test_question_input_defaults_answer_key_section_to_none() -> None:
    """EVAL-07: a question without an uploaded key section flags the AI-derived path."""
    question = QuestionInput(
        label="5",
        statement="Cite uma unidade de potência.",
        response_section="Watt.",
        max_score=1.0,
    )

    assert question.answer_key_section is None


def test_question_input_round_trips_json() -> None:
    """EVAL-01: the per-question input parses and round-trips its JSON shape."""
    payload = (
        '{"label": "1a", "statement": "Determine a velocidade média.", '
        '"response_section": "v = 20 m/s", '
        '"answer_key_section": "v = Δs/Δt", "max_score": 3.0}'
    )

    question = QuestionInput.model_validate_json(payload)

    assert question.label == "1a"
    assert question.answer_key_section == "v = Δs/Δt"
    assert question.max_score == 3.0
    assert QuestionInput.model_validate_json(question.model_dump_json()) == question
