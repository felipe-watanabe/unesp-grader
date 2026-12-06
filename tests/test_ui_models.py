"""Unit tests for the UI-local wire-mirror dataclasses."""

from __future__ import annotations

import pytest

from src.ui.models import (
    AI_DERIVED,
    UPLOADED,
    ConfirmedQuestion,
    DetectedQuestion,
    DocumentReference,
    EvaluationRequest,
    EvaluationResponse,
    EvaluationResult,
    Export,
    FileReference,
    HealthInfo,
    HistoryItem,
    HistoryQuestion,
    HistoryRecord,
    Line,
    QuestionResult,
    Step,
    Transcription,
    TranscriptionResponse,
)


def test_health_info_from_dict_round_trips() -> None:
    """UI-01: the health wire shape parses its four fields."""
    health = HealthInfo.from_dict(
        {
            "status": "ok",
            "gateway_provider": "deepseek",
            "keyring_backend": "keyring",
            "database": "ok",
        }
    )

    assert health.status == "ok"
    assert health.gateway_provider == "deepseek"
    assert health.keyring_backend == "keyring"
    assert health.database == "ok"


def test_line_round_trips_via_from_dict_and_to_dict() -> None:
    """UI-01: a line round-trips through the wire shape."""
    line = Line.from_dict({"numero": 7, "texto": "resposta do aluno"})

    assert line.numero == 7
    assert line.texto == "resposta do aluno"
    assert line.to_dict() == {"numero": 7, "texto": "resposta do aluno"}


def test_transcription_round_trips_nested_lines() -> None:
    """UI-01: a transcription round-trips its nested lines and totals."""
    transcription = Transcription.from_dict(
        {
            "linhas": [
                {"numero": 1, "texto": "primeira"},
                {"numero": 2, "texto": "segunda"},
            ],
            "total_linhas_validas": 2,
            "observacoes_visuais": ["rasura na linha 1"],
        }
    )

    assert [line.numero for line in transcription.linhas] == [1, 2]
    assert [line.texto for line in transcription.linhas] == ["primeira", "segunda"]
    assert transcription.total_linhas_validas == 2
    assert transcription.observacoes_visuais == ["rasura na linha 1"]
    assert transcription.to_dict() == {
        "linhas": [
            {"numero": 1, "texto": "primeira"},
            {"numero": 2, "texto": "segunda"},
        ],
        "total_linhas_validas": 2,
        "observacoes_visuais": ["rasura na linha 1"],
        "caixa_isolada": None,
    }


def test_transcription_parses_caixa_isolada_true() -> None:
    """DRFT-06: the wire model parses a successful box isolation (``True``)."""
    transcription = Transcription.from_dict(
        {
            "linhas": [{"numero": 1, "texto": "linha"}],
            "total_linhas_validas": 1,
            "observacoes_visuais": [],
            "caixa_isolada": True,
        }
    )

    assert transcription.caixa_isolada is True


def test_transcription_parses_caixa_isolada_false() -> None:
    """DRFT-06: the wire model parses a failed box isolation (``False``)."""
    transcription = Transcription.from_dict(
        {
            "linhas": [{"numero": 1, "texto": "linha"}],
            "total_linhas_validas": 1,
            "observacoes_visuais": [],
            "caixa_isolada": False,
        }
    )

    assert transcription.caixa_isolada is False


def test_transcription_defaults_caixa_isolada_to_none_when_absent() -> None:
    """DRFT-06: a payload without the field parses ``caixa_isolada`` as ``None``."""
    transcription = Transcription.from_dict(
        {
            "linhas": [{"numero": 1, "texto": "linha"}],
            "total_linhas_validas": 1,
            "observacoes_visuais": [],
        }
    )

    assert transcription.caixa_isolada is None


def test_detected_question_parses_label_and_texto() -> None:
    """UI-04: a detected question carries the pt-BR ``texto`` field."""
    question = DetectedQuestion.from_dict({"label": "1", "texto": "Enunciado da questão 1."})

    assert question.label == "1"
    assert question.texto == "Enunciado da questão 1."


def test_transcription_response_defaults_questions_to_none_when_absent() -> None:
    """UI-03: non-statement responses have no detected questions."""
    response = TranscriptionResponse.from_dict(
        {
            "document_id": 10,
            "document_type": "response",
            "transcription": {
                "linhas": [{"numero": 1, "texto": "linha"}],
                "total_linhas_validas": 1,
                "observacoes_visuais": [],
            },
        }
    )

    assert response.document_id == 10
    assert response.document_type == "response"
    assert response.questions is None


def test_transcription_response_round_trips_populated_questions() -> None:
    """UI-04: a statement response parses its detected questions list."""
    response = TranscriptionResponse.from_dict(
        {
            "document_id": 11,
            "document_type": "statement",
            "transcription": {
                "linhas": [{"numero": 1, "texto": "enunciado"}],
                "total_linhas_validas": 1,
                "observacoes_visuais": [],
            },
            "questions": [
                {"label": "1", "texto": "Questão 1."},
                {"label": "2", "texto": "Questão 2."},
            ],
        }
    )

    assert response.questions is not None
    assert [question.label for question in response.questions] == ["1", "2"]
    assert [question.texto for question in response.questions] == ["Questão 1.", "Questão 2."]


def test_confirmed_question_to_dict_emits_its_fields() -> None:
    """UI-06: a confirmed question serializes label, statement, max_score, and enunciado."""
    question = ConfirmedQuestion(label="1", statement="Enunciado.", max_score=4.0)

    assert question.to_dict() == {
        "label": "1",
        "statement": "Enunciado.",
        "max_score": 4.0,
        "enunciado": "",
    }


def test_step_round_trips_its_five_fields() -> None:
    """UI-07: a grading step parses its five wire fields."""
    step = Step.from_dict(
        {
            "step": 1,
            "title": "Identificar a equação",
            "maximum_points": 2.0,
            "awarded_points": 1.5,
            "rationale": "A equação foi montada corretamente.",
        }
    )

    assert step.step == 1
    assert step.title == "Identificar a equação"
    assert step.maximum_points == 2.0
    assert step.awarded_points == 1.5
    assert step.rationale == "A equação foi montada corretamente."


def test_question_result_uploaded_key_has_no_derived_answer() -> None:
    """UI-07: an uploaded-key result carries a null derived answer."""
    result = QuestionResult.from_dict(
        {
            "label": "1",
            "key_source": UPLOADED,
            "derived_answer": None,
            "score": 3.0,
            "max_score": 4.0,
            "steps": [
                {
                    "step": 1,
                    "title": "Etapa",
                    "maximum_points": 4.0,
                    "awarded_points": 3.0,
                    "rationale": "Bom.",
                }
            ],
            "feedback": {"strengths": "Bom trabalho.", "gaps": "", "study_guidance": ""},
        }
    )

    assert result.key_source == UPLOADED
    assert result.derived_answer is None
    assert result.score == 3.0
    assert result.max_score == 4.0
    assert result.steps[0].awarded_points == 3.0
    assert result.feedback.strengths == "Bom trabalho."


def test_question_result_ai_derived_key_carries_derived_answer() -> None:
    """UI-07: a derived-key result carries the AI-derived correct answer."""
    result = QuestionResult.from_dict(
        {
            "label": "2",
            "key_source": AI_DERIVED,
            "derived_answer": "A resposta correta é 42.",
            "score": 0.0,
            "max_score": 2.0,
            "steps": [],
            "feedback": {"strengths": "", "gaps": "Resposta em branco.", "study_guidance": ""},
        }
    )

    assert result.key_source == AI_DERIVED
    assert result.derived_answer == "A resposta correta é 42."


def test_evaluation_result_round_trips_questions_and_totals() -> None:
    """UI-07: the evaluation result parses its per-question results and totals."""
    result = EvaluationResult.from_dict(
        {
            "questions": [
                {
                    "label": "1",
                    "key_source": UPLOADED,
                    "derived_answer": None,
                    "score": 1.0,
                    "max_score": 2.0,
                    "steps": [],
                    "feedback": {"strengths": "", "gaps": "", "study_guidance": ""},
                }
            ],
            "total_score": 1.0,
            "total_max_score": 2.0,
        }
    )

    assert [question.label for question in result.questions] == ["1"]
    assert result.total_score == 1.0
    assert result.total_max_score == 2.0


def test_evaluation_response_round_trips_nested_result() -> None:
    """UI-07: the evaluation response nests a full evaluation result."""
    response = EvaluationResponse.from_dict(
        {
            "record_id": 55,
            "result": {
                "questions": [],
                "total_score": 0.0,
                "total_max_score": 0.0,
            },
        }
    )

    assert response.record_id == 55
    assert response.result.questions == []
    assert response.result.total_score == 0.0


def test_file_reference_round_trips() -> None:
    """UI-11: a file reference parses its position and filename."""
    reference = FileReference.from_dict({"position": 2, "original_filename": "pagina-2.png"})

    assert reference.position == 2
    assert reference.original_filename == "pagina-2.png"


def test_document_reference_round_trips_ordered_files() -> None:
    """UI-11: a document reference keeps its files in upload order."""
    document = DocumentReference.from_dict(
        {
            "id": 9,
            "kind": "response",
            "files": [
                {"position": 1, "original_filename": "a.png"},
                {"position": 2, "original_filename": "b.png"},
            ],
        }
    )

    assert document.id == 9
    assert document.kind == "response"
    assert [file.original_filename for file in document.files] == ["a.png", "b.png"]


def test_history_item_round_trips() -> None:
    """UI-11: a history item parses its id, timestamp, and score."""
    item = HistoryItem.from_dict({"id": 3, "created_at": "2026-12-04T10:00:00", "total_score": 7.5})

    assert item.id == 3
    assert item.created_at == "2026-12-04T10:00:00"
    assert item.total_score == 7.5


def test_history_question_round_trips_none_answer_key_section() -> None:
    """UI-11: a history question tolerates a null answer-key section."""
    question = HistoryQuestion.from_dict(
        {
            "label": "1",
            "text": "Enunciado.",
            "response_section": "Resposta do aluno.",
            "answer_key_section": None,
        }
    )

    assert question.label == "1"
    assert question.text == "Enunciado."
    assert question.response_section == "Resposta do aluno."
    assert question.answer_key_section is None


def test_history_record_round_trips_documents_questions_and_results() -> None:
    """UI-11: a history record parses documents, questions, and results."""
    record = HistoryRecord.from_dict(
        {
            "id": 12,
            "created_at": "2026-12-04T11:00:00",
            "response_document": {
                "id": 1,
                "kind": "response",
                "files": [{"position": 1, "original_filename": "resposta.png"}],
            },
            "statement_document": None,
            "answer_key_document": {
                "id": 2,
                "kind": "answer_key",
                "files": [{"position": 1, "original_filename": "gabarito.pdf"}],
            },
            "questions": [
                {
                    "label": "1",
                    "text": "Enunciado.",
                    "response_section": "Resposta.",
                    "answer_key_section": "Gabarito.",
                }
            ],
            "results": [
                {
                    "label": "1",
                    "key_source": UPLOADED,
                    "derived_answer": None,
                    "score": 2.0,
                    "max_score": 2.0,
                    "steps": [],
                    "feedback": {"strengths": "Correto.", "gaps": "", "study_guidance": ""},
                }
            ],
        }
    )

    assert record.id == 12
    assert record.response_document is not None
    assert record.response_document.files[0].original_filename == "resposta.png"
    assert record.statement_document is None
    assert record.answer_key_document is not None
    assert record.answer_key_document.kind == "answer_key"
    assert record.questions[0].answer_key_section == "Gabarito."
    assert record.results[0].score == 2.0


def test_evaluation_request_to_dict_emits_full_envelope_with_nulls() -> None:
    """UI-04: the evaluate envelope serializes transcriptions and null optionals."""
    request = EvaluationRequest(
        response_document_id=1,
        statement_document_id=None,
        answer_key_document_id=None,
        response_transcription=Transcription(
            linhas=[Line(numero=1, texto="resposta")],
            total_linhas_validas=1,
            observacoes_visuais=[],
        ),
        answer_key_transcription=None,
        questions=[ConfirmedQuestion(label="1", statement="Enunciado.", max_score=4.0)],
    )

    assert request.to_dict() == {
        "response_document_id": 1,
        "statement_document_id": None,
        "answer_key_document_id": None,
        "response_transcription": {
            "linhas": [{"numero": 1, "texto": "resposta"}],
            "total_linhas_validas": 1,
            "observacoes_visuais": [],
            "caixa_isolada": None,
        },
        "answer_key_transcription": None,
        "questions": [{"label": "1", "statement": "Enunciado.", "max_score": 4.0, "enunciado": ""}],
    }


def test_from_dict_raises_key_error_on_missing_required_field() -> None:
    """UI-01: a missing required wire field fails loudly with ``KeyError``."""
    with pytest.raises(KeyError):
        HealthInfo.from_dict(
            {
                "gateway_provider": "deepseek",
                "keyring_backend": "keyring",
                "database": "ok",
            }
        )


def test_export_holds_its_three_fields() -> None:
    """UI-08: the local export value carries content, media type, and filename."""
    export = Export(
        content=b"%PDF-1.4",
        media_type="application/pdf",
        filename="relatorio.pdf",
    )

    assert export.content == b"%PDF-1.4"
    assert export.media_type == "application/pdf"
    assert export.filename == "relatorio.pdf"
