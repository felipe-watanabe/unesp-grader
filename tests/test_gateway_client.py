"""Unit tests for the AsyncOpenAI client factory."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import httpx2
import pytest
from openai import APIStatusError
from pydantic import BaseModel, ValidationError
from tenacity import RetryError

from src.core.config import Settings
from src.core.secrets import SecretNotFoundError
from src.gateway import GatewayClient, GatewayTransientError, client
from src.gateway.errors import GatewayConfigError
from src.gateway.providers import OPENROUTER_REFERER, OPENROUTER_TITLE

TRANSIENT_STATUSES = (429, 502, 503, 504)
NON_TRANSIENT_STATUSES = (400, 500)


class StructuredAnswer(BaseModel):
    """Minimal structured payload used by the gateway tests."""

    score: int
    feedback: str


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


def test_build_client_cloudflare_reuses_key_as_cf_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """AD-005 / GWAY-03: provider=cloudflare reuses the gateway key as the CF token."""
    factory = Mock(return_value=Mock(name="AsyncOpenAI"))
    monkeypatch.setattr(client, "AsyncOpenAI", factory)
    monkeypatch.setattr(client, "resolve_secret", Mock(return_value="sk-cf"))
    settings = Settings(
        gateway_provider="cloudflare",
        cf_account_id="account-123",
        cf_gateway_id="gateway-456",
    )

    client.build_client(settings)

    kwargs = factory.call_args.kwargs
    assert kwargs["api_key"] == "sk-cf"
    assert kwargs["default_headers"] == {"cf-aig-authorization": "Bearer sk-cf"}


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


def test_build_response_format_json_schema_shape() -> None:
    """GWAY-06: a capable endpoint gets a strict json_schema response format."""
    result = client.build_response_format(True, StructuredAnswer)

    assert result == {
        "type": "json_schema",
        "json_schema": {
            "name": "StructuredAnswer",
            "schema": StructuredAnswer.model_json_schema(),
            "strict": True,
        },
    }


def test_build_response_format_json_object_shape() -> None:
    """GWAY-07: a non-capable endpoint falls back to JSON mode."""
    result = client.build_response_format(False, StructuredAnswer)

    assert result == {"type": "json_object"}


def test_parse_structured_returns_validated_model() -> None:
    """GWAY-07: valid JSON content becomes a typed Pydantic model."""
    parsed = client.parse_structured(
        '{"score": 2, "feedback": "correct"}',
        StructuredAnswer,
    )

    assert isinstance(parsed, StructuredAnswer)
    assert parsed.score == 2
    assert parsed.feedback == "correct"


def test_parse_structured_rejects_invalid_json() -> None:
    """GWAY-07: malformed JSON fails local Pydantic validation."""
    with pytest.raises(ValidationError):
        client.parse_structured("not json", StructuredAnswer)


def test_parse_structured_rejects_missing_field() -> None:
    """GWAY-07: a missing required field fails local Pydantic validation."""
    with pytest.raises(ValidationError):
        client.parse_structured('{"score": 2}', StructuredAnswer)


def test_build_response_format_schema_name_is_model_class_name() -> None:
    """GWAY-06: the json_schema name is the model class name."""
    result = client.build_response_format(True, StructuredAnswer)

    assert result["json_schema"]["name"] == "StructuredAnswer"


def _completion(content: str) -> SimpleNamespace:
    """Build a minimal chat-completion response carrying ``content``."""
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])


def _gateway_client(
    monkeypatch: pytest.MonkeyPatch,
    *,
    max_retries: int = 3,
) -> tuple[GatewayClient, AsyncMock]:
    """Build a ``GatewayClient`` over a mocked ``AsyncOpenAI`` instance."""
    inner = AsyncMock(name="AsyncOpenAI")
    monkeypatch.setattr(client, "build_client", lambda settings=None: inner)
    gateway = GatewayClient(
        settings=Settings(gateway_provider="deepseek"),
        max_retries=max_retries,
        retry_min_wait=0.0,
        retry_max_wait=0.0,
    )
    return gateway, inner


async def test_complete_returns_text_content(monkeypatch: pytest.MonkeyPatch) -> None:
    """GWAY-05: without a response model the raw content string is returned."""
    gateway, inner = _gateway_client(monkeypatch)
    inner.chat.completions.create.return_value = _completion("raw answer")

    result = await gateway.complete(
        [{"role": "user", "content": "hi"}],
        model="deepseek-flash",
    )

    assert result == "raw answer"


async def test_complete_uses_json_schema_when_supported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """GWAY-06: a capable endpoint receives json_schema and a validated model."""
    gateway, inner = _gateway_client(monkeypatch)
    inner.chat.completions.create.return_value = _completion('{"score": 2, "feedback": "correct"}')

    result = await gateway.complete(
        [{"role": "user", "content": "grade"}],
        model="deepseek-flash",
        response_model=StructuredAnswer,
        supports_structured_outputs=True,
    )

    assert isinstance(result, StructuredAnswer)
    assert result == StructuredAnswer(score=2, feedback="correct")
    assert inner.chat.completions.create.await_args.kwargs["response_format"] == {
        "type": "json_schema",
        "json_schema": {
            "name": "StructuredAnswer",
            "schema": StructuredAnswer.model_json_schema(),
            "strict": True,
        },
    }


async def test_complete_falls_back_to_json_object(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """GWAY-07: a non-capable endpoint receives json_object and a validated model."""
    gateway, inner = _gateway_client(monkeypatch)
    inner.chat.completions.create.return_value = _completion('{"score": 1, "feedback": "partial"}')

    result = await gateway.complete(
        [{"role": "user", "content": "grade"}],
        model="deepseek-flash",
        response_model=StructuredAnswer,
        supports_structured_outputs=False,
    )

    assert result == StructuredAnswer(score=1, feedback="partial")
    assert inner.chat.completions.create.await_args.kwargs["response_format"] == {
        "type": "json_object"
    }


async def test_complete_raises_transient_error_when_retries_exhausted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """GWAY-05: exhausted retries surface the last status as a transient error."""
    gateway, inner = _gateway_client(monkeypatch, max_retries=2)
    inner.chat.completions.create.side_effect = _status_error(503)

    with pytest.raises(GatewayTransientError) as exc_info:
        await gateway.complete(
            [{"role": "user", "content": "hi"}],
            model="deepseek-flash",
        )

    assert exc_info.value.status_code == 503
    assert inner.chat.completions.create.await_count == 3


async def test_complete_forwards_model_and_messages(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """GWAY-01: the caller's model slug and messages reach the SDK call."""
    gateway, inner = _gateway_client(monkeypatch)
    inner.chat.completions.create.return_value = _completion("ok")
    messages = [{"role": "user", "content": "hello"}]

    await gateway.complete(messages, model="deepseek-flash")

    inner.chat.completions.create.assert_awaited_once_with(
        model="deepseek-flash",
        messages=messages,
    )
