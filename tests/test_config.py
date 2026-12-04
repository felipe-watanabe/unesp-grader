"""Unit tests for the configuration model and cached loader."""

from __future__ import annotations

import logging
from pathlib import Path

import pytest

from src.core import config
from src.core.config import Settings

CORE01_ENV_VARS = (
    "GATEWAY_PROVIDER",
    "GATEWAY_BASE_URL",
    "GATEWAY_API_KEY",
    "CF_ACCOUNT_ID",
    "CF_GATEWAY_ID",
    "OCR_MODEL",
    "ESSAY_GRADER_MODEL",
    "STEM_GRADER_MODEL",
    "OCR_MODEL_FALLBACKS",
    "LOG_LEVEL",
)


@pytest.fixture(autouse=True)
def isolated_environment(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Keep ambient variables and any real ``.env`` out of configuration tests."""
    for name in CORE01_ENV_VARS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)


def test_settings_exposes_core01_fields() -> None:
    """CORE-01: the eight configuration fields are exposed on the model."""
    expected_fields = {
        "gateway_provider",
        "gateway_base_url",
        "gateway_api_key",
        "cf_account_id",
        "cf_gateway_id",
        "ocr_model",
        "essay_grader_model",
        "stem_grader_model",
    }

    settings = Settings()

    assert expected_fields <= set(Settings.model_fields)
    for field_name in expected_fields:
        assert isinstance(getattr(settings, field_name), str)


def test_defaults_populate_when_only_gateway_provider_set(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """CORE-01: setting only the provider leaves the other fields at their defaults."""
    monkeypatch.setenv("GATEWAY_PROVIDER", "deepseek")

    settings = Settings()

    assert settings.gateway_provider == "deepseek"
    assert settings.gateway_base_url == ""
    assert settings.ocr_model == ""
    assert settings.essay_grader_model == ""
    assert settings.stem_grader_model == ""


def test_gateway_api_key_defaults_empty(monkeypatch: pytest.MonkeyPatch) -> None:
    """CORE-01/CORE-02: no secret is seeded when configuration is loaded."""
    monkeypatch.setenv("GATEWAY_PROVIDER", "deepseek")

    settings = Settings()

    assert settings.gateway_api_key == ""


def test_settings_loads_from_env_file(tmp_path: Path) -> None:
    """CORE-01: values are read from a ``.env`` file in the working directory."""
    (tmp_path / ".env").write_text(
        "GATEWAY_PROVIDER=openrouter\n"
        "OCR_MODEL=some-vision-model\n"
        "OCR_MODEL_FALLBACKS=backup-model\n",
        encoding="utf-8",
    )

    settings = Settings()

    assert settings.gateway_provider == "openrouter"
    assert settings.ocr_model == "some-vision-model"
    assert settings.ocr_model_fallback_list == ["backup-model"]


def test_get_settings_returns_cached_instance(monkeypatch: pytest.MonkeyPatch) -> None:
    """CORE-01: repeated calls share one settings instance."""
    monkeypatch.setattr(config, "_settings", None)

    first = config.get_settings()
    second = config.get_settings()

    assert first is second


def test_log_level_defaults_to_info() -> None:
    """LOG-09: the log level defaults to INFO when nothing is configured."""
    settings = Settings()

    assert settings.log_level == "INFO"


def test_log_level_reads_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """LOG-09: the LOG_LEVEL environment variable overrides the default."""
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")

    settings = Settings()

    assert settings.log_level == "DEBUG"


def test_log_level_reads_from_env_file(tmp_path: Path) -> None:
    """LOG-09: the level is read from a ``.env`` file in the working directory."""
    (tmp_path / ".env").write_text("LOG_LEVEL=WARNING\n", encoding="utf-8")

    settings = Settings()

    assert settings.log_level == "WARNING"


def test_ocr_model_fallbacks_parses_into_list() -> None:
    """CORE-01: the comma-separated fallback chain trims and drops empty entries."""
    settings = Settings(ocr_model_fallbacks=" deepseek-flash, ,openrouter-vision ,")
    empty = Settings(ocr_model_fallbacks="")

    assert settings.ocr_model_fallback_list == ["deepseek-flash", "openrouter-vision"]
    assert empty.ocr_model_fallback_list == []


def test_check_env_permissions_warns_when_looser_than_0600(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """CORE-05: group/other access bits to ``.env`` trigger a warning."""
    env_file = tmp_path / ".env"
    env_file.write_text("GATEWAY_PROVIDER=deepseek\n", encoding="utf-8")
    env_file.chmod(0o644)
    caplog.set_level(logging.WARNING, logger="src.core.config")

    config.check_env_permissions(env_file)

    warnings = [record for record in caplog.records if record.levelno == logging.WARNING]
    assert len(warnings) == 1
    message = warnings[0].getMessage()
    assert "permissões mais abertas que 0600" in message
    assert ".env" in message


@pytest.mark.parametrize("mode", [0o640, 0o604])
def test_check_env_permissions_warns_on_group_or_other_bits(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    mode: int,
) -> None:
    """CORE-05: group-only (0o640) or other-only (0o604) bits each trigger a warning."""
    env_file = tmp_path / ".env"
    env_file.write_text("GATEWAY_PROVIDER=deepseek\n", encoding="utf-8")
    env_file.chmod(mode)
    caplog.set_level(logging.WARNING, logger="src.core.config")

    config.check_env_permissions(env_file)

    warnings = [record for record in caplog.records if record.levelno == logging.WARNING]
    assert len(warnings) == 1
    assert "permissões mais abertas que 0600" in warnings[0].getMessage()


def test_check_env_permissions_silent_when_0600(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """CORE-05: an owner-only ``.env`` produces no warning."""
    env_file = tmp_path / ".env"
    env_file.write_text("GATEWAY_PROVIDER=deepseek\n", encoding="utf-8")
    env_file.chmod(0o600)
    caplog.set_level(logging.WARNING, logger="src.core.config")

    config.check_env_permissions(env_file)

    assert [record for record in caplog.records if record.levelno >= logging.WARNING] == []


def test_check_env_permissions_silent_when_env_missing(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """CORE-05: a missing ``.env`` is skipped instead of failing."""
    caplog.set_level(logging.WARNING, logger="src.core.config")

    config.check_env_permissions(tmp_path / ".env")

    assert [record for record in caplog.records if record.levelno >= logging.WARNING] == []


def test_check_env_permissions_noop_on_non_posix(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """CORE-05: the guard only applies to POSIX platforms."""
    env_file = tmp_path / ".env"
    env_file.write_text("GATEWAY_PROVIDER=deepseek\n", encoding="utf-8")
    env_file.chmod(0o644)
    monkeypatch.setattr(config.os, "name", "nt")
    caplog.set_level(logging.WARNING, logger="src.core.config")

    config.check_env_permissions(env_file)

    assert [record for record in caplog.records if record.levelno >= logging.WARNING] == []
