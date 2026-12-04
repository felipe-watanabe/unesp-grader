"""Exception types raised by the managed AI gateway client."""

from __future__ import annotations


class GatewayError(Exception):
    """Base class for every gateway failure."""


class GatewayConfigError(GatewayError):
    """Raised when gateway configuration is missing or malformed.

    The message names the offending configuration field so the failure is
    actionable at construction time.
    """


class GatewayTransientError(GatewayError):
    """Raised when transient gateway failures exhaust all retries.

    ``status_code`` carries the last HTTP status observed before giving up.
    """

    def __init__(self, status_code: int, message: str | None = None) -> None:
        self.status_code = status_code
        super().__init__(message or f"Gateway request failed with status {status_code}")
