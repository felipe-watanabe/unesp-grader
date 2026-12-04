"""Public API for the managed AI gateway client."""

from __future__ import annotations

from src.gateway.client import GatewayClient, build_client
from src.gateway.errors import GatewayConfigError, GatewayError, GatewayTransientError
from src.gateway.providers import GatewayProvider

__all__ = [
    "GatewayClient",
    "GatewayConfigError",
    "GatewayError",
    "GatewayProvider",
    "GatewayTransientError",
    "build_client",
]
