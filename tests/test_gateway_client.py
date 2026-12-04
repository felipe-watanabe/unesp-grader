"""Unit tests for the AsyncOpenAI client factory."""

from __future__ import annotations

from unittest.mock import Mock

import pytest

from src.core.config import Settings
from src.core.secrets import SecretNotFoundError
from src.gateway import client
from src.gateway.errors import GatewayConfigError
from src.gateway.providers import OPENROUTER_REFERER, OPENROUTER_TITLE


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
