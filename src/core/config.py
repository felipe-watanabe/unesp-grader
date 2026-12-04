"""Application configuration loaded from environment variables and ``.env``."""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration sourced from environment variables and ``.env``.

    Every field defaults to an empty string: model slugs, provider endpoints,
    and credentials are configuration-driven, never hardcoded.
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

    @property
    def ocr_model_fallback_list(self) -> list[str]:
        """Return the comma-separated fallback chain as trimmed model names."""
        return [name.strip() for name in self.ocr_model_fallbacks.split(",") if name.strip()]


_settings: Settings | None = None


def get_settings() -> Settings:
    """Return the process-wide settings singleton, loading it on first use."""
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings
