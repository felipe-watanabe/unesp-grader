"""Unit tests for gateway exception types."""

from __future__ import annotations

from src.gateway.errors import GatewayConfigError, GatewayError, GatewayTransientError


def test_transient_error_exposes_last_status_code() -> None:
    """GWAY-05: the transient error carries the last HTTP status."""
    error = GatewayTransientError(503)

    assert error.status_code == 503


def test_config_error_message_names_offending_field() -> None:
    """GWAY-01: the config error message identifies the offending field."""
    error = GatewayConfigError("Configuration field 'gateway_base_url' is empty")

    assert "gateway_base_url" in str(error)


def test_gateway_errors_share_the_base_class() -> None:
    """GWAY-01/GWAY-05: both concrete errors subclass the gateway base error."""
    assert issubclass(GatewayConfigError, GatewayError)
    assert issubclass(GatewayTransientError, GatewayError)
