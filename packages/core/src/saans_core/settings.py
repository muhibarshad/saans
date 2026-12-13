"""Application settings loaded from environment variables and the `.env` file."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_OPTIONAL_FIELDS = (
    "openaq_api_key",
    "firms_map_key",
    "llm_api_key",
    "llm_model",
    "resend_api_key",
    "alert_from_email",
    "vapid_public_key",
    "vapid_private_key",
)


class Settings(BaseSettings):
    """All runtime configuration. Field names map to upper-case env vars."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "postgresql+psycopg://saans:saans@localhost:5432/saans"
    openaq_api_key: SecretStr | None = None
    firms_map_key: SecretStr | None = None
    llm_provider: Literal["anthropic", "openai", "gemini"] = "anthropic"
    llm_api_key: SecretStr | None = None
    llm_model: str | None = None
    resend_api_key: SecretStr | None = None
    alert_from_email: str | None = None
    vapid_public_key: str | None = None
    vapid_private_key: SecretStr | None = None
    log_level: str = "INFO"
    http_timeout_s: float = 60.0

    @field_validator(*_OPTIONAL_FIELDS, mode="before")
    @classmethod
    def _blank_to_none(cls, value: object) -> object:
        """Treat `KEY=` (empty) in .env as "not set"."""
        raw = value.get_secret_value() if isinstance(value, SecretStr) else value
        if isinstance(raw, str) and not raw.strip():
            return None
        return value

    @field_validator("database_url", mode="after")
    @classmethod
    def _use_psycopg_driver(cls, value: str) -> str:
        """Accept plain `postgresql://` URLs (e.g. from Neon) and force the psycopg 3 driver."""
        for prefix in ("postgres://", "postgresql://"):
            if value.startswith(prefix):
                return "postgresql+psycopg://" + value[len(prefix) :]
        return value


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the cached process-wide settings."""
    return Settings()
