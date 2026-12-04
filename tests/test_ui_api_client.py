"""Unit tests for the UI HTTP client wrapper."""

from __future__ import annotations

import httpx
import pytest

from src.ui.api_client import (
    DEFAULT_API_BASE_URL,
    GENERIC_ERROR_MESSAGE,
    UNREACHABLE_MESSAGE,
    ApiClient,
    ApiError,
    filter_empty_lines,
)
from src.ui.models import Line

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
