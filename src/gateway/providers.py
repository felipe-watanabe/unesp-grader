"""Provider-specific gateway resolution: provider enum and base URLs."""

from __future__ import annotations

from enum import Enum
from urllib.parse import urlparse

from src.core.config import Settings
from src.gateway.errors import GatewayConfigError

OPENROUTER_DEFAULT_BASE_URL = "https://openrouter.ai/api/v1"
DEEPSEEK_BASE_URL = "https://api.deepseek.com"
CLOUDFLARE_COMPAT_URL_TEMPLATE = (
    "https://gateway.ai.cloudflare.com/v1/{account_id}/{gateway_id}/compat"
)
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost"})
OPENROUTER_REFERER = "http://localhost:8501"
OPENROUTER_TITLE = "unesp-grader"


class GatewayProvider(str, Enum):  # noqa: UP042 - explicit str+Enum base per spec
    """The four supported managed-gateway kinds."""

    OPENROUTER = "openrouter"
    CLOUDFLARE = "cloudflare"
    DEEPSEEK = "deepseek"
    GENERIC = "generic"

    @classmethod
    def parse(cls, value: str) -> GatewayProvider:
        """Return the provider named by ``value`` or fail fast on unknown input."""
        normalized = value.strip()
        if not normalized:
            raise GatewayConfigError("Configuration field 'gateway_provider' is required")
        try:
            return cls(normalized)
        except ValueError as exc:
            raise GatewayConfigError(
                f"Configuration field 'gateway_provider' has unsupported value {value!r}"
            ) from exc


def resolve_base_url(provider: GatewayProvider, settings: Settings) -> str:
    """Return the provider-specific ``AsyncOpenAI`` base URL.

    Raises ``GatewayConfigError`` naming the offending field when the
    configuration is missing or malformed.
    """
    if provider is GatewayProvider.OPENROUTER:
        return settings.gateway_base_url or OPENROUTER_DEFAULT_BASE_URL
    if provider is GatewayProvider.CLOUDFLARE:
        account_id = settings.cf_account_id.strip()
        gateway_id = settings.cf_gateway_id.strip()
        if not account_id:
            raise GatewayConfigError(
                "Configuration field 'cf_account_id' is required for the cloudflare provider"
            )
        if not gateway_id:
            raise GatewayConfigError(
                "Configuration field 'cf_gateway_id' is required for the cloudflare provider"
            )
        return CLOUDFLARE_COMPAT_URL_TEMPLATE.format(
            account_id=account_id,
            gateway_id=gateway_id,
        )
    if provider is GatewayProvider.DEEPSEEK:
        return DEEPSEEK_BASE_URL
    return _validated_generic_base_url(settings.gateway_base_url)


def resolve_default_headers(
    provider: GatewayProvider,
    *,
    cf_aig_token: str = "",
) -> dict[str, str]:
    """Return the provider-specific default headers for the SDK client."""
    if provider is GatewayProvider.OPENROUTER:
        return {"HTTP-Referer": OPENROUTER_REFERER, "X-Title": OPENROUTER_TITLE}
    if provider is GatewayProvider.CLOUDFLARE and cf_aig_token:
        return {"cf-aig-authorization": f"Bearer {cf_aig_token}"}
    return {}


def _validated_generic_base_url(base_url: str) -> str:
    """Validate the generic provider's custom base URL."""
    if not base_url or not base_url.strip():
        raise GatewayConfigError(
            "Configuration field 'gateway_base_url' is required for the generic provider"
        )
    parsed = urlparse(base_url)
    if not parsed.scheme or not parsed.netloc or parsed.hostname is None:
        raise GatewayConfigError(
            f"Configuration field 'gateway_base_url' is malformed: {base_url!r}"
        )
    if parsed.scheme == "https":
        return base_url
    if parsed.scheme == "http" and parsed.hostname in LOOPBACK_HOSTS:
        return base_url
    raise GatewayConfigError(
        "Configuration field 'gateway_base_url' must use https:// "
        f"(plain http:// is allowed only for loopback), got {base_url!r}"
    )
