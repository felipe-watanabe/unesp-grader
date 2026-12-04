"""Unit tests for cascading secret resolution."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import Mock

import keyring
import pytest

from src.core import secrets
from src.core.secrets import SecretNotFoundError, keyring_backend_status, resolve_secret

SECRET_NAME = "gateway_api_key"


def stub_settings(value: str) -> SimpleNamespace:
    """Return a settings stand-in exposing the resolved secret name."""
    return SimpleNamespace(gateway_api_key=value)


def test_keyring_value_wins_over_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """CORE-03: a value stored in the OS keyring takes precedence over ``.env``."""
    calls: list[tuple[str, str]] = []

    def fake_get_password(service: str, name: str) -> str:
        calls.append((service, name))
        return "keyring-key"

    monkeypatch.setattr(secrets.keyring, "get_password", fake_get_password)
    monkeypatch.setattr(secrets, "get_settings", lambda: stub_settings("env-key"))

    assert resolve_secret(SECRET_NAME) == "keyring-key"
    assert calls == [(secrets.SECRET_SERVICE, SECRET_NAME)]
    assert secrets.SECRET_SERVICE == "unesp-grader"


def test_no_keyring_error_falls_back_to_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """CORE-04: ``NoKeyringError`` falls back to ``.env`` without crashing."""

    def failing_get_password(service: str, name: str) -> str | None:
        raise keyring.errors.NoKeyringError("no backend available")

    monkeypatch.setattr(secrets.keyring, "get_password", failing_get_password)
    monkeypatch.setattr(secrets, "get_settings", lambda: stub_settings("env-key"))

    assert resolve_secret(SECRET_NAME) == "env-key"


def test_unrelated_keyring_error_propagates(monkeypatch: pytest.MonkeyPatch) -> None:
    """CORE-04: only ``NoKeyringError`` is caught; other keyring errors propagate."""

    def failing_get_password(service: str, name: str) -> str | None:
        raise keyring.errors.KeyringError("backend failure")

    monkeypatch.setattr(secrets.keyring, "get_password", failing_get_password)
    monkeypatch.setattr(secrets, "get_settings", lambda: stub_settings("env-key"))

    with pytest.raises(keyring.errors.KeyringError):
        resolve_secret(SECRET_NAME)


def test_missing_keyring_entry_falls_back_to_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Edge case: a keyring without the entry falls back to ``.env`` for that entry."""
    monkeypatch.setattr(secrets.keyring, "get_password", lambda service, name: None)
    monkeypatch.setattr(secrets, "get_settings", lambda: stub_settings("env-key"))

    assert resolve_secret(SECRET_NAME) == "env-key"


def test_secret_missing_everywhere_raises_named_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Edge case: absence from both sources raises an error naming the variable."""
    monkeypatch.setattr(secrets.keyring, "get_password", lambda service, name: None)
    monkeypatch.setattr(secrets, "get_settings", lambda: stub_settings(""))

    with pytest.raises(SecretNotFoundError) as excinfo:
        resolve_secret(SECRET_NAME)

    message = str(excinfo.value)
    assert SECRET_NAME in message
    assert "não encontrada" in message


def test_empty_keyring_value_is_treated_as_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Edge case: an empty keyring value counts as missing and falls back to ``.env``."""
    monkeypatch.setattr(secrets.keyring, "get_password", lambda service, name: "")
    monkeypatch.setattr(secrets, "get_settings", lambda: stub_settings("env-key"))

    assert resolve_secret(SECRET_NAME) == "env-key"


def test_keyring_backend_status_reports_active_backend(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """CORE-03: the health probe reports ``keyring`` or ``env`` without reading secrets."""
    monkeypatch.setattr(secrets.keyring, "get_password", Mock(side_effect=AssertionError))
    monkeypatch.setattr(secrets.keyring, "get_keyring", lambda: object())
    assert keyring_backend_status() == "keyring"

    def failing_get_keyring() -> object:
        raise keyring.errors.KeyringError("keyring unavailable")

    monkeypatch.setattr(secrets.keyring, "get_keyring", failing_get_keyring)
    assert keyring_backend_status() == "env"
