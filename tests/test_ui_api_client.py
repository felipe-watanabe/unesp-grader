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
