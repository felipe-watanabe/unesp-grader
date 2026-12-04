"""Unit tests for the Stage 2 evaluation contract, prompt, and orchestration."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from src.pipeline.evaluator import (
    EnunciadoInput,
    EnunciadoSource,
    KeySource,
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
