"""Unit tests for the AsyncOpenAI client factory."""

from __future__ import annotations

from unittest.mock import AsyncMock, Mock

import httpx2
import pytest
from openai import APIStatusError
from tenacity import RetryError

from src.core.config import Settings
from src.core.secrets import SecretNotFoundError
from src.gateway import client
from src.gateway.errors import GatewayConfigError
from src.gateway.providers import OPENROUTER_REFERER, OPENROUTER_TITLE

TRANSIENT_STATUSES = (429, 502, 503, 504)
NON_TRANSIENT_STATUSES = (400, 500)


def _status_error(status_code: int) -> APIStatusError:
    """Build an ``APIStatusError`` carrying the given HTTP status."""
    request = httpx2.Request("POST", "https://gateway.test/v1/chat/completions")
    response = httpx2.Response(status_code, request=request)
    return APIStatusError("gateway failed", response=response, body=None)


def test_build_client_passes_resolved_configuration(monkeypatch: pytest.MonkeyPatch) -> None:
    """GWAY-01: base URL, key, headers, and disabled SDK retries are forwarded."""
    mocked_client = Mock(name="AsyncOpenAI")
    factory = Mock(return_value=mocked_client)
    monkeypatch.setattr(client, "AsyncOpenAI", factory)
    monkeypatch.setattr(client, "resolve_secret", Mock(return_value="sk-test"))
    settings = Settings(
        gateway_provider="openrouter",
        gateway_base_url="https://proxy.example.com/v1",
    )

    result = client.build_client(settings)

    assert result is mocked_client
    factory.assert_called_once_with(
        base_url="https://proxy.example.com/v1",
        api_key="sk-test",
        default_headers={
            "HTTP-Referer": OPENROUTER_REFERER,
            "X-Title": OPENROUTER_TITLE,
        },
        max_retries=0,
    )


def test_build_client_uses_get_settings_and_resolves_gateway_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """GWAY-01: no settings argument falls back to ``get_settings()`` for the key."""
    settings = Settings(gateway_provider="deepseek")
    monkeypatch.setattr(client, "get_settings", lambda: settings)
    monkeypatch.setattr(client, "AsyncOpenAI", Mock(name="AsyncOpenAI"))
    resolve = Mock(return_value="sk-test")
    monkeypatch.setattr(client, "resolve_secret", resolve)

    client.build_client()

    resolve.assert_called_once_with("gateway_api_key")


def test_build_client_propagates_config_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """Edge case: an empty generic base URL fails fast with a config error."""
    factory = Mock(name="AsyncOpenAI")
    monkeypatch.setattr(client, "AsyncOpenAI", factory)
    settings = Settings(gateway_provider="generic", gateway_base_url="")

    with pytest.raises(GatewayConfigError):
        client.build_client(settings)

    factory.assert_not_called()


def test_build_client_propagates_missing_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    """Edge case: an absent gateway key propagates ``SecretNotFoundError``."""
    monkeypatch.setattr(client, "AsyncOpenAI", Mock(name="AsyncOpenAI"))
    monkeypatch.setattr(
        client,
        "resolve_secret",
        Mock(side_effect=SecretNotFoundError("gateway_api_key missing")),
    )
    settings = Settings(gateway_provider="deepseek")

    with pytest.raises(SecretNotFoundError):
        client.build_client(settings)


def test_is_retryable_accepts_transient_statuses() -> None:
    """GWAY-05: 429, 502, 503, and 504 are all retryable."""
    for status_code in TRANSIENT_STATUSES:
        assert client.is_retryable(_status_error(status_code)) is True


def test_is_retryable_rejects_non_transient_statuses() -> None:
    """GWAY-05: 400 and 500 are not retried."""
    for status_code in NON_TRANSIENT_STATUSES:
        assert client.is_retryable(_status_error(status_code)) is False


async def test_retry_async_retries_then_returns_success() -> None:
    """GWAY-05: a transient failure is retried and the success returned."""
    call = AsyncMock(side_effect=[_status_error(503), "success"])

    result = await client.retry_async(
        call,
        max_retries=3,
        retry_min_wait=0.0,
        retry_max_wait=0.0,
    )

    assert result == "success"
    assert call.await_count == 2


async def test_retry_async_exhausts_and_surfaces_last_error() -> None:
    """GWAY-05: exhausted retries surface the last transient status."""
    call = AsyncMock(side_effect=_status_error(503))

    with pytest.raises(RetryError) as exc_info:
        await client.retry_async(
            call,
            max_retries=2,
            retry_min_wait=0.0,
            retry_max_wait=0.0,
        )

    last_error = exc_info.value.last_attempt.exception()
    assert isinstance(last_error, APIStatusError)
    assert last_error.status_code == 503
    assert call.await_count == 3


async def test_retry_async_does_not_retry_non_retryable_error() -> None:
    """GWAY-05: a non-transient status raises immediately on the first call."""
    call = AsyncMock(side_effect=_status_error(400))

    with pytest.raises(APIStatusError) as exc_info:
        await client.retry_async(
            call,
            max_retries=3,
            retry_min_wait=0.0,
            retry_max_wait=0.0,
        )

    assert exc_info.value.status_code == 400
    assert call.await_count == 1
