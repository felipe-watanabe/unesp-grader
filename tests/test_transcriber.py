"""Unit tests for the Stage 1 transcription contract, prompt, and config."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from src.pipeline.transcriber import (
    FIGURA_MARKER,
    ILEGIVEL_MARKER,
    RASURA_MARKER,
    SYSTEM_PROMPT,
    Transcription,
    TranscriptionLine,
)


def test_transcription_line_exposes_numero_and_texto() -> None:
    """TRSC-05: a line carries an integer index and its verbatim text."""
    line = TranscriptionLine(numero=1, texto="resposta do aluno")

    assert TranscriptionLine.model_fields["numero"].annotation is int
    assert TranscriptionLine.model_fields["texto"].annotation is str
    assert line.numero == 1
    assert line.texto == "resposta do aluno"


def test_transcription_exposes_three_fields_with_empty_default() -> None:
    """TRSC-05: the document shape has three fields and an empty visual-notes default."""
    assert set(Transcription.model_fields) == {
        "linhas",
        "total_linhas_validas",
        "observacoes_visuais",
    }

    transcription = Transcription(linhas=[], total_linhas_validas=0)

    assert transcription.observacoes_visuais == []


def test_model_validate_json_round_trips_spec_shape() -> None:
    """TRSC-05: the spec's JSON shape parses and round-trips without loss."""
    payload = (
        '{"linhas": [{"numero": 1, "texto": "resposta do aluno"}], '
        '"total_linhas_validas": 1, '
        '"observacoes_visuais": ["mancha no canto"]}'
    )

    transcription = Transcription.model_validate_json(payload)

    assert transcription.linhas[0].numero == 1
    assert transcription.linhas[0].texto == "resposta do aluno"
    assert transcription.total_linhas_validas == 1
    assert transcription.observacoes_visuais == ["mancha no canto"]
    assert Transcription.model_validate_json(transcription.model_dump_json()) == transcription


def test_transcription_line_rejects_missing_or_ill_typed_numero() -> None:
    """TRSC-05: ``numero`` is required and must be an integer."""
    with pytest.raises(ValidationError):
        TranscriptionLine.model_validate({"texto": "sem número"})

    with pytest.raises(ValidationError):
        TranscriptionLine.model_validate({"numero": "um", "texto": "tipo inválido"})


def test_system_prompt_is_non_empty_pt_br_and_requests_json() -> None:
    """TRSC-05: the prompt is written in pt-BR and specifies the JSON output shape."""
    prompt = SYSTEM_PROMPT.lower()

    assert SYSTEM_PROMPT.strip()
    assert "você" in prompt
    assert "transcreva" in prompt
    assert "linha" in prompt
    assert " you " not in prompt
    assert " the " not in prompt
    for field in (
        "linhas",
        "numero",
        "texto",
        "total_linhas_validas",
        "observacoes_visuais",
    ):
        assert field in prompt


def test_system_prompt_enumerates_physical_lines() -> None:
    """TRSC-01: each physical line is enumerated with ``[L01]``, ``[L02]``, …"""
    assert "[L01]" in SYSTEM_PROMPT
    assert "[L02]" in SYSTEM_PROMPT
    assert "linhas físicas" in SYSTEM_PROMPT


def test_system_prompt_mandates_verbatim_preservation() -> None:
    """TRSC-02: spelling, accentuation, punctuation, capitalization, hyphenation are kept."""
    prompt = SYSTEM_PROMPT.lower()

    for aspect in ("ortografia", "acentuação", "pontuação", "maiúsculas", "hifenização"):
        assert aspect in prompt
    assert "nunca corrija" in prompt


def test_system_prompt_marks_crossed_out_and_illegible_text() -> None:
    """TRSC-03/TRSC-04: crossed-out and illegible text receive their markers."""
    prompt = SYSTEM_PROMPT.lower()

    assert RASURA_MARKER in SYSTEM_PROMPT
    assert ILEGIVEL_MARKER in SYSTEM_PROMPT
    assert "risc" in prompt
    assert "ilegível" in prompt


def test_system_prompt_marks_embedded_figures() -> None:
    """TRSC-10: embedded images and drawings are flagged with the figure marker."""
    prompt = SYSTEM_PROMPT.lower()

    assert FIGURA_MARKER in SYSTEM_PROMPT
    assert "figura" in prompt
    assert "desenho" in prompt
    assert "imagem" in prompt


def test_marker_constants_have_exact_values_and_appear_in_prompt() -> None:
    """TRSC-03/TRSC-04/TRSC-10: the prompt uses the marker constants by value."""
    assert RASURA_MARKER == "[RASURA]"
    assert ILEGIVEL_MARKER == "[ILEGÍVEL]"
    assert FIGURA_MARKER == "[FIGURA]"
    assert RASURA_MARKER in SYSTEM_PROMPT
    assert ILEGIVEL_MARKER in SYSTEM_PROMPT
    assert FIGURA_MARKER in SYSTEM_PROMPT
