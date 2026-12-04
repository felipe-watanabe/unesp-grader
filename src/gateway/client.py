"""AsyncOpenAI factory wired to the configured managed gateway."""

from __future__ import annotations

from openai import AsyncOpenAI

from src.core.config import Settings, get_settings
from src.core.secrets import resolve_secret
from src.gateway.providers import (
    GatewayProvider,
    resolve_base_url,
    resolve_default_headers,
)

GATEWAY_API_KEY_NAME = "gateway_api_key"


def build_client(settings: Settings | None = None) -> AsyncOpenAI:
    """Build the provider-specific ``AsyncOpenAI`` client.

    ``GatewayConfigError`` and ``SecretNotFoundError`` propagate unchanged so
    construction fails fast when configuration or credentials are missing.
    """
    resolved = settings if settings is not None else get_settings()
    provider = GatewayProvider.parse(resolved.gateway_provider)
    base_url = resolve_base_url(provider, resolved)
    api_key = resolve_secret(GATEWAY_API_KEY_NAME)
    cf_aig_token = api_key if provider is GatewayProvider.CLOUDFLARE else ""
    default_headers = resolve_default_headers(provider, cf_aig_token=cf_aig_token)
    return AsyncOpenAI(
        base_url=base_url,
        api_key=api_key,
        default_headers=default_headers,
        max_retries=0,
    )
