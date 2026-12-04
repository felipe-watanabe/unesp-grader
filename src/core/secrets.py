"""Cascading secret resolution: OS keyring first, ``.env`` fallback."""

from __future__ import annotations

import keyring

from src.core.config import get_settings

SECRET_SERVICE = "unesp-grader"


class SecretNotFoundError(RuntimeError):
    """Raised when a secret is absent from both the OS keyring and ``.env``."""


def resolve_secret(name: str) -> str:
    """Return the named secret from the OS keyring or, failing that, ``.env``."""
    try:
        value = keyring.get_password(SECRET_SERVICE, name)
    except keyring.errors.NoKeyringError:
        value = None
    if value:
        return value

    fallback = getattr(get_settings(), name, "")
    if isinstance(fallback, str) and fallback:
        return fallback

    raise SecretNotFoundError(
        f"Credencial '{name}' não encontrada no cofre do sistema nem no arquivo .env; "
        f"configure a variável de ambiente {name}."
    )


def keyring_backend_status() -> str:
    """Report the active secret backend without reading any secret value."""
    try:
        keyring.get_keyring()
    except keyring.errors.KeyringError:
        return "env"
    return "keyring"
