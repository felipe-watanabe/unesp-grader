"""Application configuration loaded from environment variables and ``.env``."""

from __future__ import annotations

import logging
import os
import stat
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)


class Settings(BaseSettings):
    """Runtime configuration sourced from environment variables and ``.env``.

    Model slugs, provider endpoints, and credentials are configuration-driven and
    default to empty strings; ``log_level`` defaults to ``"INFO"``.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    gateway_provider: str = ""
    gateway_base_url: str = ""
    gateway_api_key: str = ""
    cf_account_id: str = ""
    cf_gateway_id: str = ""
    ocr_model: str = ""
    essay_grader_model: str = ""
    stem_grader_model: str = ""
    ocr_model_fallbacks: str = ""
    log_level: str = "INFO"

    @property
    def ocr_model_fallback_list(self) -> list[str]:
        """Return the comma-separated fallback chain as trimmed model names."""
        return [name.strip() for name in self.ocr_model_fallbacks.split(",") if name.strip()]


def check_env_permissions(env_path: Path = Path(".env")) -> None:
    """Warn when ``.env`` is accessible by group or others on POSIX.

    The check never raises: an unreadable or missing file is simply skipped.
    """
    if os.name != "posix":
        return
    try:
        mode = stat.S_IMODE(os.stat(env_path).st_mode)
    except OSError:
        return
    if mode & 0o077:
        logger.warning(
            "O arquivo %s tem permissões mais abertas que 0600; "
            "restrinja com `chmod 600 %s` para proteger as credenciais.",
            env_path,
            env_path,
        )


_settings: Settings | None = None


def get_settings() -> Settings:
    """Return the process-wide settings singleton, loading it on first use."""
    global _settings
    if _settings is None:
        _settings = Settings()
        check_env_permissions()
    return _settings
