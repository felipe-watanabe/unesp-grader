"""Unit tests for the REST API request/response schemas."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from src.api import schemas
from src.api.schemas import ErrorResponse, HealthResponse, TranscriptionResponse
from src.pipeline.questions import Question
from src.pipeline.transcriber import Transcription, TranscriptionLine


def test_health_response_exposes_its_four_fields() -> None:
    """API-03: health carries status, provider, keyring backend, and DB status."""
    response = HealthResponse(
        status="ok",
        gateway_provider="deepseek",
        keyring_backend="keyring",
        database="ok",
    )

    assert response.status == "ok"
    assert response.gateway_provider == "deepseek"
    assert response.keyring_backend == "keyring"
    assert response.database == "ok"


def test_health_response_round_trips_json_and_rejects_unknown_status() -> None:
    """API-03: the health shape round-trips; only ok/degraded are valid statuses."""
    response = HealthResponse.model_validate_json(
        '{"status": "degraded", "gateway_provider": "openrouter", '
        '"keyring_backend": "env", "database": "unavailable"}'
    )

    assert response.status == "degraded"
    assert response.gateway_provider == "openrouter"
    assert response.keyring_backend == "env"
    assert response.database == "unavailable"

    with pytest.raises(ValidationError):
        HealthResponse.model_validate(
            {
                "status": "down",
                "gateway_provider": "openrouter",
                "keyring_backend": "env",
                "database": "unavailable",
            }
        )


def test_error_response_round_trips_a_portuguese_detail() -> None:
    """API-03: errors carry a pt-BR detail through a JSON round-trip."""
    response = ErrorResponse.model_validate_json('{"detail": "Registro não encontrado."}')

    assert response.detail == "Registro não encontrado."
    assert response.model_dump() == {"detail": "Registro não encontrado."}


def test_schemas_module_imports_cleanly() -> None:
    """API-03: the schemas module exposes the health and error models."""
    assert schemas.HealthResponse is HealthResponse
    assert schemas.ErrorResponse is ErrorResponse


def _transcription() -> Transcription:
    return Transcription(
        linhas=[
            TranscriptionLine(numero=1, texto="Primeira linha."),
            TranscriptionLine(numero=2, texto="Segunda linha."),
        ],
        total_linhas_validas=2,
        observacoes_visuais=["Rasura na segunda linha."],
    )


def test_transcription_response_round_trips_nested_transcription() -> None:
    """API-06: the transcribe response carries a full Transcription through JSON."""
    response = TranscriptionResponse(
        document_id=7,
        document_type="response",
        transcription=_transcription(),
    )

    parsed = TranscriptionResponse.model_validate_json(response.model_dump_json())

    assert parsed.document_id == 7
    assert parsed.transcription.linhas == _transcription().linhas
    assert parsed.transcription.total_linhas_validas == 2
    assert parsed.transcription.observacoes_visuais == ["Rasura na segunda linha."]


def test_transcription_response_rejects_unknown_document_type() -> None:
    """API-06: only response/statement/answer_key are valid document types."""
    with pytest.raises(ValidationError):
        TranscriptionResponse.model_validate(
            {
                "document_id": 7,
                "document_type": "essay",
                "transcription": _transcription(),
            }
        )


def test_transcription_response_questions_default_to_none() -> None:
    """API-07: questions stay None for documents that are not statements."""
    response = TranscriptionResponse(
        document_id=7,
        document_type="response",
        transcription=_transcription(),
    )

    assert response.questions is None


def test_transcription_response_round_trips_detected_questions() -> None:
    """API-07: a statement response round-trips its detected questions."""
    response = TranscriptionResponse(
        document_id=7,
        document_type="statement",
        transcription=_transcription(),
        questions=[
            Question(label="1", texto="Resolva a equação."),
            Question(label="2", texto="Calcule a área."),
        ],
    )

    parsed = TranscriptionResponse.model_validate_json(response.model_dump_json())

    assert parsed.questions is not None
    assert [question.label for question in parsed.questions] == ["1", "2"]
    assert [question.texto for question in parsed.questions] == [
        "Resolva a equação.",
        "Calcule a área.",
    ]
