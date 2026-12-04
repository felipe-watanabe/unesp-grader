"""Unit tests for the Stage 1 transcription contract, prompt, and config."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from src.pipeline.transcriber import Transcription, TranscriptionLine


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
