"""Unit tests for provider enum and base-URL resolution."""

from __future__ import annotations

import pytest

from src.core.config import Settings
from src.gateway.errors import GatewayConfigError
from src.gateway.providers import (
    DEEPSEEK_BASE_URL,
    OPENROUTER_DEFAULT_BASE_URL,
    OPENROUTER_REFERER,
    OPENROUTER_TITLE,
    GatewayProvider,
    resolve_base_url,
    resolve_default_headers,
)


def test_generic_base_url_is_returned() -> None:
    """GWAY-01: the generic provider forwards its configured base URL."""
    provider = GatewayProvider.parse("generic")
    settings = Settings(
        gateway_provider="generic",
        gateway_base_url="https://api.example.com/v1",
    )

    assert provider is GatewayProvider.GENERIC
    assert resolve_base_url(provider, settings) == "https://api.example.com/v1"


def test_generic_empty_base_url_raises() -> None:
    """Edge case: an empty generic base URL fails fast on the offending field."""
    with pytest.raises(GatewayConfigError) as empty_provider:
        GatewayProvider.parse("")
    assert "gateway_provider" in str(empty_provider.value)

    settings = Settings(gateway_provider="generic", gateway_base_url="")
    with pytest.raises(GatewayConfigError) as excinfo:
        resolve_base_url(GatewayProvider.GENERIC, settings)
    assert "gateway_base_url" in str(excinfo.value)


def test_generic_malformed_base_url_raises() -> None:
    """Edge case: a malformed generic base URL and an unknown provider both fail."""
    with pytest.raises(GatewayConfigError) as unknown_provider:
        GatewayProvider.parse("not-a-provider")
    assert "gateway_provider" in str(unknown_provider.value)

    settings = Settings(gateway_provider="generic", gateway_base_url="not a url")
    with pytest.raises(GatewayConfigError) as excinfo:
        resolve_base_url(GatewayProvider.GENERIC, settings)
    assert "gateway_base_url" in str(excinfo.value)


def test_generic_plain_http_non_loopback_raises() -> None:
    """Edge case: plain http:// is rejected unless the host is loopback."""
    settings = Settings(
        gateway_provider="generic",
        gateway_base_url="http://api.example.com/v1",
    )

    with pytest.raises(GatewayConfigError) as excinfo:
        resolve_base_url(GatewayProvider.GENERIC, settings)

    assert "gateway_base_url" in str(excinfo.value)


@pytest.mark.parametrize(
    "base_url",
    ["http://127.0.0.1:8000/v1", "http://localhost:8000/v1"],
)
def test_generic_plain_http_loopback_is_accepted(base_url: str) -> None:
    """Edge case: plain http:// is allowed for loopback hosts only."""
    settings = Settings(gateway_provider="generic", gateway_base_url=base_url)

    assert resolve_base_url(GatewayProvider.GENERIC, settings) == base_url


def test_openrouter_defaults_to_hosted_base_url() -> None:
    """GWAY-01: OpenRouter uses its hosted base URL when none is configured."""
    provider = GatewayProvider.parse("openrouter")
    settings = Settings(gateway_provider="openrouter", gateway_base_url="")

    assert provider is GatewayProvider.OPENROUTER
    assert resolve_base_url(provider, settings) == OPENROUTER_DEFAULT_BASE_URL


def test_openrouter_honors_base_url_override() -> None:
    """GWAY-01: a configured base URL overrides the OpenRouter default."""
    settings = Settings(
        gateway_provider="openrouter",
        gateway_base_url="https://proxy.example.com/v1",
    )

    assert resolve_base_url(GatewayProvider.OPENROUTER, settings) == "https://proxy.example.com/v1"


def test_cloudflare_builds_compat_url() -> None:
    """GWAY-03: Cloudflare's /compat URL is built from both configured IDs."""
    provider = GatewayProvider.parse("cloudflare")
    settings = Settings(
        gateway_provider="cloudflare",
        cf_account_id="account-123",
        cf_gateway_id="gateway-456",
    )

    assert provider is GatewayProvider.CLOUDFLARE
    assert (
        resolve_base_url(provider, settings)
        == "https://gateway.ai.cloudflare.com/v1/account-123/gateway-456/compat"
    )


def test_cloudflare_missing_account_id_raises() -> None:
    """Edge case: a missing Cloudflare account ID fails fast on that field."""
    settings = Settings(
        gateway_provider="cloudflare",
        cf_account_id="",
        cf_gateway_id="gateway-456",
    )

    with pytest.raises(GatewayConfigError) as excinfo:
        resolve_base_url(GatewayProvider.CLOUDFLARE, settings)

    assert "cf_account_id" in str(excinfo.value)


def test_cloudflare_missing_gateway_id_raises() -> None:
    """Edge case: a missing Cloudflare gateway ID fails fast on that field."""
    settings = Settings(
        gateway_provider="cloudflare",
        cf_account_id="account-123",
        cf_gateway_id="",
    )

    with pytest.raises(GatewayConfigError) as excinfo:
        resolve_base_url(GatewayProvider.CLOUDFLARE, settings)

    assert "cf_gateway_id" in str(excinfo.value)


def test_deepseek_uses_official_base_url() -> None:
    """GWAY-04: DeepSeek always uses its official base URL."""
    provider = GatewayProvider.parse("deepseek")
    settings = Settings(
        gateway_provider="deepseek",
        gateway_base_url="https://ignored.example.com/v1",
    )

    assert provider is GatewayProvider.DEEPSEEK
    assert resolve_base_url(provider, settings) == DEEPSEEK_BASE_URL


def test_openrouter_default_headers_carry_attribution() -> None:
    """GWAY-02: OpenRouter requests include the attribution headers."""
    headers = resolve_default_headers(GatewayProvider.OPENROUTER)

    assert headers == {
        "HTTP-Referer": OPENROUTER_REFERER,
        "X-Title": OPENROUTER_TITLE,
    }
    assert headers["HTTP-Referer"] == "http://localhost:8501"
    assert headers["X-Title"] == "unesp-grader"


def test_cloudflare_header_includes_bearer_token() -> None:
    """GWAY-03: a configured Cloudflare token becomes a Bearer authorization header."""
    headers = resolve_default_headers(GatewayProvider.CLOUDFLARE, cf_aig_token="cf-token")

    assert headers == {"cf-aig-authorization": "Bearer cf-token"}


def test_cloudflare_header_omitted_without_token() -> None:
    """GWAY-03: Cloudflare adds no authorization header when no token is configured."""
    assert resolve_default_headers(GatewayProvider.CLOUDFLARE) == {}


def test_deepseek_adds_no_default_headers() -> None:
    """GWAY-04: DeepSeek requests carry no provider-specific headers."""
    assert resolve_default_headers(GatewayProvider.DEEPSEEK) == {}


def test_generic_adds_no_default_headers() -> None:
    """GWAY-01: the generic provider adds no provider-specific headers."""
    assert resolve_default_headers(GatewayProvider.GENERIC) == {}
