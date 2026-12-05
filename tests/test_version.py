"""Unit tests for the runtime version identifier."""

from __future__ import annotations

import subprocess
from importlib.metadata import PackageNotFoundError
from unittest.mock import Mock

import pytest

from src.core.version import get_version


def _clear_cache() -> None:
    get_version.cache_clear()


def test_get_version_is_non_empty() -> None:
    """VER-01: the identifier is a non-empty string."""
    assert isinstance(get_version(), str)
    assert get_version().strip() != ""


def test_get_version_prefers_git_revision(monkeypatch: pytest.MonkeyPatch) -> None:
    """VER-01: a successful ``git describe`` yields the short revision."""
    _clear_cache()
    stub = Mock()
    stub.run.return_value = subprocess.CompletedProcess([], 0, stdout="abc1234\n", stderr="")
    monkeypatch.setattr("src.core.version.subprocess", stub)
    try:
        assert get_version() == "abc1234"
    finally:
        _clear_cache()


def test_get_version_falls_back_to_package_version(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """VER-01: when git is unavailable, the package version is returned."""
    _clear_cache()
    stub = Mock()
    stub.run.side_effect = OSError("no git")
    monkeypatch.setattr("src.core.version.subprocess", stub)
    monkeypatch.setattr("src.core.version.package_version", lambda _name: "0.1.0")
    try:
        assert get_version() == "0.1.0"
    finally:
        _clear_cache()


def test_get_version_unknown_when_package_metadata_is_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """VER-01: with neither git nor package metadata, the fallback is ``unknown``."""
    _clear_cache()
    stub = Mock()
    stub.run.side_effect = OSError("no git")
    monkeypatch.setattr("src.core.version.subprocess", stub)

    def _missing(_name: str) -> str:
        raise PackageNotFoundError()

    monkeypatch.setattr("src.core.version.package_version", _missing)
    try:
        assert get_version() == "unknown"
    finally:
        _clear_cache()
