"""Unit tests for the UI HTTP client wrapper."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from src.core.logging import get_log_path as backend_log_path
from src.ui.api_client import (
    DEFAULT_API_BASE_URL,
    GENERIC_ERROR_MESSAGE,
    UNREACHABLE_MESSAGE,
    ApiClient,
    ApiError,
    filter_empty_lines,
    generic_error_message,
    get_log_path,
)
from src.ui.models import (
    ConfirmedQuestion,
    DetectedQuestion,
    EvaluationRequest,
    Line,
    Transcription,
)

HEALTH_PAYLOAD = {
    "status": "ok",
    "gateway_provider": "deepseek",
    "keyring_backend": "keyring",
    "database": "ok",
}


def test_default_base_url_is_loopback_api_v1(monkeypatch: pytest.MonkeyPatch) -> None:
    """UI-01: with no override the client targets the loopback ``/api/v1`` URL."""
    monkeypatch.delenv("API_BASE_URL", raising=False)

    client = ApiClient()

    assert client.base_url == DEFAULT_API_BASE_URL
    assert client.base_url == "http://127.0.0.1:8000/api/v1"
    assert client.base_url.startswith("http://127.0.0.1")
    client.close()


def test_env_api_base_url_overrides_default(monkeypatch: pytest.MonkeyPatch) -> None:
    """UI-01: the ``API_BASE_URL`` environment variable overrides the default."""
    monkeypatch.setenv("API_BASE_URL", "http://127.0.0.1:9100/api/v1")

    client = ApiClient()

    assert client.base_url == "http://127.0.0.1:9100/api/v1"
    client.close()


def test_explicit_base_url_overrides_env_and_default(monkeypatch: pytest.MonkeyPatch) -> None:
    """UI-01: an explicit ``base_url`` argument wins over the environment."""
    monkeypatch.setenv("API_BASE_URL", "http://127.0.0.1:9100/api/v1")

    client = ApiClient("http://127.0.0.1:9200/api/v1")

    assert client.base_url == "http://127.0.0.1:9200/api/v1"
    client.close()


def test_health_issues_get_request_and_parses_health_info() -> None:
    """UI-01: ``health`` sends ``GET /health`` and parses the four fields."""
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=HEALTH_PAYLOAD)

    client = ApiClient(
        base_url="http://127.0.0.1:8000/api/v1",
        transport=httpx.MockTransport(handler),
    )

    health = client.health()

    assert len(seen) == 1
    assert seen[0].method == "GET"
    assert seen[0].url.path == "/api/v1/health"
    assert health.status == "ok"
    assert health.gateway_provider == "deepseek"
    assert health.keyring_backend == "keyring"
    assert health.database == "ok"
    client.close()


def test_non_2xx_with_detail_raises_api_error_carrying_detail() -> None:
    """UI-02: a backend pt-BR ``detail`` is surfaced verbatim."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, json={"detail": "Serviço indisponível."})

    client = ApiClient(
        base_url="http://127.0.0.1:8000/api/v1",
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(ApiError) as excinfo:
        client.health()

    assert excinfo.value.message == "Serviço indisponível."
    client.close()


def test_non_2xx_without_detail_raises_generic_api_error() -> None:
    """UI-02: a non-2xx response with no ``detail`` falls back to the generic message."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="internal failure")

    client = ApiClient(
        base_url="http://127.0.0.1:8000/api/v1",
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(ApiError) as excinfo:
        client.health()

    assert excinfo.value.message == GENERIC_ERROR_MESSAGE
    client.close()


def test_connect_error_raises_unreachable_message() -> None:
    """UI-02: a connection failure maps to the pt-BR unreachable message."""

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused")

    client = ApiClient(
        base_url="http://127.0.0.1:8000/api/v1",
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(ApiError) as excinfo:
        client.health()

    assert excinfo.value.message == UNREACHABLE_MESSAGE
    client.close()


def test_filter_empty_lines_drops_blank_texto() -> None:
    """UI-03: a line edited to empty is excluded from the payload."""
    lines = [Line(numero=1, texto="mantida"), Line(numero=2, texto="")]

    assert filter_empty_lines(lines) == [Line(numero=1, texto="mantida")]


def test_filter_empty_lines_drops_whitespace_only_texto() -> None:
    """UI-03: a whitespace-only line counts as empty and is excluded."""
    lines = [Line(numero=1, texto="   "), Line(numero=2, texto="\t\n")]

    assert filter_empty_lines(lines) == []


def test_filter_empty_lines_keeps_non_empty_in_order_with_numero() -> None:
    """UI-03: surviving lines keep their ``numero`` and original order."""
    lines = [
        Line(numero=3, texto="terceira"),
        Line(numero=4, texto="  "),
        Line(numero=5, texto="quinta"),
    ]

    result = filter_empty_lines(lines)

    assert [line.numero for line in result] == [3, 5]
    assert [line.texto for line in result] == ["terceira", "quinta"]


def test_filter_empty_lines_returns_empty_for_all_empty_input() -> None:
    """UI-03: an all-empty input yields an empty list."""
    lines = [Line(numero=1, texto=""), Line(numero=2, texto="   ")]

    assert filter_empty_lines(lines) == []


def _transcription_body(
    *,
    document_id: int = 1,
    document_type: str = "response",
    questions: list[dict] | None = None,
) -> dict:
    payload: dict = {
        "document_id": document_id,
        "document_type": document_type,
        "transcription": {
            "linhas": [{"numero": 1, "texto": "linha transcrita"}],
            "total_linhas_validas": 1,
            "observacoes_visuais": [],
        },
    }
    if questions is not None:
        payload["questions"] = questions
    return payload


def test_transcribe_response_builds_multipart_request() -> None:
    """UI-03: a response upload sends ``document_type`` plus one ``files`` part."""
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=_transcription_body(document_type="response"))

    client = ApiClient(
        base_url="http://127.0.0.1:8000/api/v1",
        transport=httpx.MockTransport(handler),
    )

    client.transcribe(
        document_type="response",
        files=[("resposta.pdf", b"%PDF-conteudo", "application/pdf")],
    )

    assert len(seen) == 1
    request = seen[0]
    assert request.method == "POST"
    assert request.url.path == "/api/v1/transcribe"
    body = request.read()
    assert b'name="document_type"' in body
    assert b"\r\n\r\nresponse\r\n" in body
    assert b'name="files"' in body
    assert b'filename="resposta.pdf"' in body
    assert b"%PDF-conteudo" in body
    client.close()


def test_transcribe_ignore_drafts_true_sends_the_form_field() -> None:
    """DRFT-02: enabling ignore-drafts sends the ``ignore_drafts=true`` form field."""
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=_transcription_body(document_type="response"))

    client = ApiClient(
        base_url="http://127.0.0.1:8000/api/v1",
        transport=httpx.MockTransport(handler),
    )

    client.transcribe(
        document_type="response",
        files=[("resposta.pdf", b"%PDF-conteudo", "application/pdf")],
        ignore_drafts=True,
    )

    body = seen[0].read()
    assert b'name="ignore_drafts"' in body
    assert b"\r\n\r\ntrue\r\n" in body
    client.close()


def test_transcribe_without_ignore_drafts_omits_the_form_field() -> None:
    """DRFT-02: the default transcription body carries no ``ignore_drafts`` field."""
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=_transcription_body(document_type="response"))

    client = ApiClient(
        base_url="http://127.0.0.1:8000/api/v1",
        transport=httpx.MockTransport(handler),
    )

    client.transcribe(
        document_type="response",
        files=[("resposta.pdf", b"%PDF-conteudo", "application/pdf")],
    )

    body = seen[0].read()
    assert b'name="document_type"' in body
    assert b'name="ignore_drafts"' not in body
    client.close()


def test_transcribe_two_files_builds_two_ordered_files_parts() -> None:
    """UI-03: multi-file upload sends two ``files`` parts in upload order."""
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=_transcription_body())

    client = ApiClient(
        base_url="http://127.0.0.1:8000/api/v1",
        transport=httpx.MockTransport(handler),
    )

    client.transcribe(
        document_type="response",
        files=[
            ("primeira.png", b"conteudo-um", "image/png"),
            ("segunda.png", b"conteudo-dois", "image/png"),
        ],
    )

    body = seen[0].read()
    assert body.count(b'name="files"') == 2
    assert body.index(b"conteudo-um") < body.index(b"conteudo-dois")
    client.close()


def test_transcribe_statement_parses_detected_questions() -> None:
    """UI-04: a statement transcription carries its detected questions."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json=_transcription_body(
                document_id=20,
                document_type="statement",
                questions=[
                    {"label": "1", "texto": "Questão 1."},
                    {"label": "2", "texto": "Questão 2."},
                ],
            ),
        )

    client = ApiClient(
        base_url="http://127.0.0.1:8000/api/v1",
        transport=httpx.MockTransport(handler),
    )

    response = client.transcribe(
        document_type="statement",
        files=[("enunciado.pdf", b"%PDF", "application/pdf")],
    )

    assert response.document_type == "statement"
    assert response.questions is not None
    assert [question.label for question in response.questions] == ["1", "2"]
    assert [question.texto for question in response.questions] == ["Questão 1.", "Questão 2."]
    client.close()


def test_transcribe_answer_key_parses_editable_transcription() -> None:
    """UI-05: the answer key is transcribed like the response, line by line."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=_transcription_body(document_type="answer_key"))

    client = ApiClient(
        base_url="http://127.0.0.1:8000/api/v1",
        transport=httpx.MockTransport(handler),
    )

    response = client.transcribe(
        document_type="answer_key",
        files=[("espelho.png", b"png-bytes", "image/png")],
    )

    assert response.document_type == "answer_key"
    assert response.transcription.linhas[0].texto == "linha transcrita"
    client.close()


def test_transcribe_parses_full_transcription_response() -> None:
    """UI-03: the full transcription is parsed, including totals and visual notes."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "document_id": 33,
                "document_type": "response",
                "transcription": {
                    "linhas": [
                        {"numero": 1, "texto": "primeira"},
                        {"numero": 2, "texto": "segunda"},
                    ],
                    "total_linhas_validas": 2,
                    "observacoes_visuais": ["rasura na linha 2"],
                },
            },
        )

    client = ApiClient(
        base_url="http://127.0.0.1:8000/api/v1",
        transport=httpx.MockTransport(handler),
    )

    response = client.transcribe(
        document_type="response",
        files=[("pagina.png", b"png-bytes", "image/png")],
    )

    assert response.document_id == 33
    assert [line.numero for line in response.transcription.linhas] == [1, 2]
    assert [line.texto for line in response.transcription.linhas] == ["primeira", "segunda"]
    assert response.transcription.total_linhas_validas == 2
    assert response.transcription.observacoes_visuais == ["rasura na linha 2"]
    assert response.questions is None
    client.close()


def test_transcribe_4xx_raises_api_error_with_detail() -> None:
    """UI-03: a rejected upload surfaces the backend pt-BR ``detail``."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"detail": "Documento inválido ou ilegível."})

    client = ApiClient(
        base_url="http://127.0.0.1:8000/api/v1",
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(ApiError) as excinfo:
        client.transcribe(
            document_type="response",
            files=[("ruim.png", b"nao-e-imagem", "image/png")],
        )

    assert excinfo.value.message == "Documento inválido ou ilegível."
    client.close()


def test_detect_questions_posts_text_and_parses_questions() -> None:
    """TXT-05: detection posts the typed text and parses the question list."""
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(
            200,
            json=[
                {"label": "1", "texto": "Questão 1.", "enunciado": "Enunciado."},
                {"label": "2", "texto": "Questão 2.", "enunciado": ""},
            ],
        )

    client = ApiClient(
        base_url="http://127.0.0.1:8000/api/v1",
        transport=httpx.MockTransport(handler),
    )

    questions = client.detect_questions("1. Questão 1.\n2. Questão 2.")

    assert len(seen) == 1
    assert seen[0].method == "POST"
    assert seen[0].url.path == "/api/v1/detect-questions"
    assert json.loads(seen[0].read()) == {"text": "1. Questão 1.\n2. Questão 2."}
    assert [question.label for question in questions] == ["1", "2"]
    assert [question.texto for question in questions] == ["Questão 1.", "Questão 2."]
    assert questions[0] == DetectedQuestion(label="1", texto="Questão 1.", enunciado="Enunciado.")
    client.close()


def test_detect_questions_non_2xx_raises_api_error_with_detail() -> None:
    """TXT-05: a failed detection surfaces the backend pt-BR ``detail``."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"detail": "Informe o texto do enunciado."})

    client = ApiClient(
        base_url="http://127.0.0.1:8000/api/v1",
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(ApiError) as excinfo:
        client.detect_questions("")

    assert excinfo.value.message == "Informe o texto do enunciado."
    client.close()


def _transcription(numero: int = 1, texto: str = "resposta") -> Transcription:
    return Transcription(
        linhas=[Line(numero=numero, texto=texto)],
        total_linhas_validas=1,
        observacoes_visuais=[],
    )


def _evaluation_request(*, with_optional: bool = True) -> EvaluationRequest:
    return EvaluationRequest(
        response_document_id=1,
        statement_document_id=2 if with_optional else None,
        answer_key_document_id=3 if with_optional else None,
        response_transcription=_transcription(),
        answer_key_transcription=_transcription(1, "gabarito") if with_optional else None,
        questions=[ConfirmedQuestion(label="1", statement="Enunciado.", max_score=4.0)],
    )


def _question_result(
    label: str,
    *,
    key_source: str = "uploaded",
    derived_answer: str | None = None,
    score: float = 1.0,
    max_score: float = 2.0,
) -> dict:
    return {
        "label": label,
        "key_source": key_source,
        "derived_answer": derived_answer,
        "score": score,
        "max_score": max_score,
        "steps": [
            {
                "step": 1,
                "title": "Etapa",
                "maximum_points": max_score,
                "awarded_points": score,
                "rationale": "Justificativa.",
            }
        ],
        "feedback": {"strengths": "Feedback.", "gaps": "", "study_guidance": ""},
    }


def test_evaluate_builds_post_with_json_body_equal_to_envelope() -> None:
    """UI-04: the evaluate body is the request envelope, sent as JSON."""
    seen: list[httpx.Request] = []
    request = _evaluation_request()

    def handler(http_request: httpx.Request) -> httpx.Response:
        seen.append(http_request)
        return httpx.Response(
            200,
            json={
                "record_id": 7,
                "result": {
                    "questions": [_question_result("1")],
                    "total_score": 1.0,
                    "total_max_score": 2.0,
                },
            },
        )

    client = ApiClient(
        base_url="http://127.0.0.1:8000/api/v1",
        transport=httpx.MockTransport(handler),
    )

    client.evaluate(request)

    assert len(seen) == 1
    assert seen[0].method == "POST"
    assert seen[0].url.path == "/api/v1/evaluate"
    assert json.loads(seen[0].read()) == request.to_dict()
    client.close()


def test_evaluate_none_optionals_serialize_as_json_null() -> None:
    """UI-04: absent optional documents and key serialize as JSON ``null``."""
    seen: list[httpx.Request] = []
    request = _evaluation_request(with_optional=False)

    def handler(http_request: httpx.Request) -> httpx.Response:
        seen.append(http_request)
        return httpx.Response(
            200,
            json={
                "record_id": 8,
                "result": {"questions": [], "total_score": 0.0, "total_max_score": 0.0},
            },
        )

    client = ApiClient(
        base_url="http://127.0.0.1:8000/api/v1",
        transport=httpx.MockTransport(handler),
    )

    client.evaluate(request)

    body = json.loads(seen[0].read())
    assert body["statement_document_id"] is None
    assert body["answer_key_document_id"] is None
    assert body["answer_key_transcription"] is None
    client.close()


def test_evaluate_serializes_two_confirmed_questions_in_order() -> None:
    """UI-06: each confirmed question serializes label, statement, and max_score."""
    seen: list[httpx.Request] = []
    request = EvaluationRequest(
        response_document_id=1,
        statement_document_id=None,
        answer_key_document_id=None,
        response_transcription=_transcription(),
        answer_key_transcription=None,
        questions=[
            ConfirmedQuestion(label="1", statement="Primeira.", max_score=2.0),
            ConfirmedQuestion(label="2", statement="Segunda.", max_score=3.0),
        ],
    )

    def handler(http_request: httpx.Request) -> httpx.Response:
        seen.append(http_request)
        return httpx.Response(
            200,
            json={
                "record_id": 9,
                "result": {"questions": [], "total_score": 0.0, "total_max_score": 0.0},
            },
        )

    client = ApiClient(
        base_url="http://127.0.0.1:8000/api/v1",
        transport=httpx.MockTransport(handler),
    )

    client.evaluate(request)

    body = json.loads(seen[0].read())
    assert body["questions"] == [
        {"label": "1", "statement": "Primeira.", "max_score": 2.0, "enunciado": ""},
        {"label": "2", "statement": "Segunda.", "max_score": 3.0, "enunciado": ""},
    ]
    client.close()


def test_evaluate_parses_nested_response_with_two_question_results() -> None:
    """UI-07: the response parses a nested result with per-question results."""

    def handler(http_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "record_id": 44,
                "result": {
                    "questions": [
                        _question_result("1", score=1.0, max_score=2.0),
                        _question_result("2", score=0.5, max_score=3.0),
                    ],
                    "total_score": 1.5,
                    "total_max_score": 5.0,
                },
            },
        )

    client = ApiClient(
        base_url="http://127.0.0.1:8000/api/v1",
        transport=httpx.MockTransport(handler),
    )

    response = client.evaluate(_evaluation_request())

    assert response.record_id == 44
    assert [question.label for question in response.result.questions] == ["1", "2"]
    assert response.result.questions[1].score == 0.5
    assert response.result.total_score == 1.5
    assert response.result.total_max_score == 5.0
    client.close()


def test_evaluate_parses_ai_derived_answer() -> None:
    """UI-07: an AI-derived result carries a non-null derived answer."""

    def handler(http_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "record_id": 45,
                "result": {
                    "questions": [
                        _question_result(
                            "1",
                            key_source="ai_derived",
                            derived_answer="A resposta correta é 42.",
                        )
                    ],
                    "total_score": 1.0,
                    "total_max_score": 2.0,
                },
            },
        )

    client = ApiClient(
        base_url="http://127.0.0.1:8000/api/v1",
        transport=httpx.MockTransport(handler),
    )

    response = client.evaluate(_evaluation_request(with_optional=False))

    result = response.result.questions[0]
    assert result.key_source == "ai_derived"
    assert result.derived_answer == "A resposta correta é 42."
    client.close()


def test_evaluate_4xx_raises_api_error_with_detail() -> None:
    """UI-04: a rejected evaluation surfaces the backend pt-BR ``detail``."""

    def handler(http_request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"detail": "Informe a pontuação máxima da questão."})

    client = ApiClient(
        base_url="http://127.0.0.1:8000/api/v1",
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(ApiError) as excinfo:
        client.evaluate(_evaluation_request())

    assert excinfo.value.message == "Informe a pontuação máxima da questão."
    client.close()


def _history_record_payload(record_id: int = 12) -> dict:
    return {
        "id": record_id,
        "created_at": "2026-12-04T11:00:00",
        "response_document": {
            "id": 1,
            "kind": "response",
            "files": [{"position": 1, "original_filename": "resposta.png"}],
        },
        "statement_document": None,
        "answer_key_document": None,
        "questions": [
            {
                "label": "1",
                "text": "Enunciado.",
                "response_section": "Resposta.",
                "answer_key_section": None,
            }
        ],
        "results": [_question_result("1")],
    }


def test_list_history_parses_two_items() -> None:
    """UI-11: the history list parses each summary item."""

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.url.path == "/api/v1/history"
        return httpx.Response(
            200,
            json=[
                {"id": 1, "created_at": "2026-12-04T09:00:00", "total_score": 3.0},
                {"id": 2, "created_at": "2026-12-04T10:00:00", "total_score": 4.5},
            ],
        )

    client = ApiClient(
        base_url="http://127.0.0.1:8000/api/v1",
        transport=httpx.MockTransport(handler),
    )

    items = client.list_history()

    assert [item.id for item in items] == [1, 2]
    assert [item.total_score for item in items] == [3.0, 4.5]
    client.close()


def test_get_history_parses_full_record() -> None:
    """UI-11: a history record parses documents, matched questions, and results."""

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.url.path == "/api/v1/history/12"
        return httpx.Response(200, json=_history_record_payload(12))

    client = ApiClient(
        base_url="http://127.0.0.1:8000/api/v1",
        transport=httpx.MockTransport(handler),
    )

    record = client.get_history(12)

    assert record.id == 12
    assert record.response_document is not None
    assert record.response_document.files[0].original_filename == "resposta.png"
    assert record.answer_key_document is None
    assert record.questions[0].text == "Enunciado."
    assert record.results[0].score == 1.0
    client.close()


def test_get_history_404_raises_api_error_with_detail() -> None:
    """UI-11: an unknown record id surfaces the backend 404 ``detail``."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"detail": "Registro não encontrado."})

    client = ApiClient(
        base_url="http://127.0.0.1:8000/api/v1",
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(ApiError) as excinfo:
        client.get_history(999)

    assert excinfo.value.message == "Registro não encontrado."
    client.close()


def test_export_report_pdf_returns_bytes_media_type_and_filename() -> None:
    """UI-08: a PDF export returns content, ``application/pdf``, and a ``.pdf`` name."""

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.url.path == "/api/v1/history/42/export"
        assert request.url.params["format"] == "pdf"
        return httpx.Response(
            200,
            content=b"%PDF-1.4 relatorio",
            headers={
                "content-type": "application/pdf",
                "content-disposition": 'attachment; filename="relatorio-42.pdf"',
            },
        )

    client = ApiClient(
        base_url="http://127.0.0.1:8000/api/v1",
        transport=httpx.MockTransport(handler),
    )

    export = client.export_report(42, "pdf")

    assert export.content == b"%PDF-1.4 relatorio"
    assert export.media_type == "application/pdf"
    assert export.filename == "relatorio-42.pdf"
    client.close()


def test_export_report_markdown_uses_response_media_type_and_default_filename() -> None:
    """UI-08: a Markdown export without a disposition falls back to ``relatorio.md``."""

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["format"] == "md"
        return httpx.Response(
            200,
            content=b"# Relatorio",
            headers={"content-type": "text/markdown; charset=utf-8"},
        )

    client = ApiClient(
        base_url="http://127.0.0.1:8000/api/v1",
        transport=httpx.MockTransport(handler),
    )

    export = client.export_report(42, "md")

    assert export.content == b"# Relatorio"
    assert export.media_type == "text/markdown"
    assert export.filename == "relatorio.md"
    client.close()


def test_export_report_400_raises_api_error_with_detail() -> None:
    """UI-08: an invalid export format surfaces the backend 400 ``detail``."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, json={"detail": "Formato inválido. Use 'pdf' ou 'md'."})

    client = ApiClient(
        base_url="http://127.0.0.1:8000/api/v1",
        transport=httpx.MockTransport(handler),
    )

    with pytest.raises(ApiError) as excinfo:
        client.export_report(42, "docx")

    assert excinfo.value.message == "Formato inválido. Use 'pdf' ou 'md'."
    client.close()


def test_ui_log_path_matches_backend() -> None:
    """LOG-04: the UI resolves the same log path the backend writes."""
    assert get_log_path() == backend_log_path()


def test_get_log_path_points_at_logs_dir() -> None:
    """LOG-01/LOG-04: the path ends with ``logs/unesp-grader.log``."""
    assert get_log_path().name == "unesp-grader.log"
    assert get_log_path().parent.name == "logs"


def test_generic_error_message_includes_path() -> None:
    """LOG-04: the message includes the supplied log path."""
    path = Path("/tmp/logs/unesp-grader.log")

    message = generic_error_message(path)

    assert str(path) in message


def test_generic_error_message_without_path_is_constant() -> None:
    """LOG-04: no path falls back to the bare generic message."""
    assert generic_error_message() == GENERIC_ERROR_MESSAGE
    assert generic_error_message(None) == GENERIC_ERROR_MESSAGE


def test_generic_error_message_mentions_support() -> None:
    """LOG-04: the path-bearing message tells the user where details were saved."""
    message = generic_error_message(Path("/tmp/logs/unesp-grader.log"))

    assert "Ocorreu um erro inesperado" in message
    assert "Detalhes foram salvos" in message
    assert "para envio ao suporte" in message
