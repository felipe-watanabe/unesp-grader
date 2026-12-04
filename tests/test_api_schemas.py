"""Unit tests for the REST API request/response schemas."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from src.api import schemas
from src.api.schemas import (
    ConfirmedQuestion,
    ErrorResponse,
    EvaluationRequest,
    EvaluationResponse,
    HealthResponse,
    TranscriptionResponse,
)
from src.pipeline.evaluator import (
    EvaluationResult,
    KeySource,
    QuestionResult,
    StepFeedback,
)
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


def _question_result(label: str = "1") -> QuestionResult:
    return QuestionResult(
        label=label,
        key_source=KeySource.UPLOADED,
        derived_answer=None,
        score=1.5,
        max_score=2.0,
        steps=[
            StepFeedback(
                step=1,
                title="Dedução",
                maximum_points=2.0,
                awarded_points=1.5,
                rationale="Dedução correta com imprecisão final.",
            )
        ],
        feedback="Bom trabalho.",
    )


def _evaluation_result() -> EvaluationResult:
    return EvaluationResult(
        questions=[_question_result()],
        total_score=1.5,
        total_max_score=2.0,
    )


def test_confirmed_question_accepts_a_positive_max_score() -> None:
    """API-09: a confirmed question carries label, statement, and positive max score."""
    question = ConfirmedQuestion(label="1", statement="Resolva a equação.", max_score=2.0)

    assert question.label == "1"
    assert question.statement == "Resolva a equação."
    assert question.max_score == 2.0


def test_confirmed_question_requires_max_score() -> None:
    """API-10: a question without max_score is rejected."""
    with pytest.raises(ValidationError):
        ConfirmedQuestion.model_validate({"label": "1", "statement": "Resolva a equação."})


def test_confirmed_question_rejects_zero_max_score() -> None:
    """API-10: a non-positive max_score is rejected with a pt-BR message."""
    message = "A pontuação máxima da questão deve ser maior que zero."
    with pytest.raises(ValidationError, match=message):
        ConfirmedQuestion(label="1", statement="Resolva a equação.", max_score=0)


def test_evaluation_request_accepts_two_questions() -> None:
    """API-09: the request carries the document refs, transcription, and questions."""
    request = EvaluationRequest(
        response_document_id=1,
        response_transcription=_transcription(),
        questions=[
            ConfirmedQuestion(label="1", statement="Resolva a equação.", max_score=2.0),
            ConfirmedQuestion(label="2", statement="Calcule a área.", max_score=3.0),
        ],
    )

    assert request.response_document_id == 1
    assert [question.label for question in request.questions] == ["1", "2"]
    assert [question.max_score for question in request.questions] == [2.0, 3.0]
    assert request.statement_document_id is None
    assert request.answer_key_document_id is None


def test_evaluation_request_rejects_empty_questions() -> None:
    """API-09: an evaluation request needs at least one question."""
    with pytest.raises(ValidationError, match="Informe ao menos uma questão para a correção."):
        EvaluationRequest(
            response_document_id=1,
            response_transcription=_transcription(),
            questions=[],
        )


def test_evaluation_response_round_trips_nested_result() -> None:
    """API-09: the response round-trips its per-question results and totals."""
    response = EvaluationResponse(record_id=42, result=_evaluation_result())

    parsed = EvaluationResponse.model_validate_json(response.model_dump_json())

    assert parsed.record_id == 42
    assert parsed.result.total_score == 1.5
    assert parsed.result.total_max_score == 2.0
    assert [result.label for result in parsed.result.questions] == ["1"]
    assert [result.score for result in parsed.result.questions] == [1.5]
    assert [result.max_score for result in parsed.result.questions] == [2.0]


def test_evaluation_request_answer_key_transcription_defaults_to_none() -> None:
    """API-09: the answer key transcription is optional."""
    request = EvaluationRequest(
        response_document_id=1,
        response_transcription=_transcription(),
        questions=[ConfirmedQuestion(label="1", statement="Resolva a equação.", max_score=2.0)],
    )

    assert request.answer_key_transcription is None


def test_evaluation_request_requires_response_transcription() -> None:
    """API-09: the edited response transcription is required."""
    with pytest.raises(ValidationError):
        EvaluationRequest.model_validate(
            {
                "response_document_id": 1,
                "questions": [
                    {"label": "1", "statement": "Resolva a equação.", "max_score": 2.0}
                ],
            }
        )
