"""Application settings loaded from environment variables (and the local ``.env``)."""

from functools import lru_cache
from typing import Final

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REQUIRED_DB_SCHEME: Final = "postgresql+psycopg://"


class Settings(BaseSettings):
    """Runtime configuration. Secrets are wrapped in ``SecretStr`` to keep them out of logs."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        frozen=True,
    )

    database_url: SecretStr
    """Connection used by the application (least-privilege ``chanchito_app`` role)."""

    migrations_database_url: SecretStr | None = None
    """Connection used by Alembic (schema owner role). Falls back to ``database_url``."""

    api_token: SecretStr
    """Bearer token required by ``/api/v1`` endpoints (single-user API key)."""

    api_base_url: str = "http://127.0.0.1:8000"
    """Base URL used by HTTP clients (Streamlit, future Telegram bot) to reach the API."""

    dolarapi_base_url: str = "https://dolarapi.com"
    """Base URL for DolarAPI exchange rate lookups."""

    rates_cache_ttl_seconds: int = 300
    """In-memory cache TTL in seconds for exchange rates (default 5 minutes)."""

    telegram_bot_token: SecretStr | None = None
    """Optional Telegram Bot API token from @BotFather (required only to run ``bot.main``)."""

    telegram_allowed_chat_id: int | None = None
    """Single authorized Telegram chat ID; messages from any other chat are ignored."""

    telegram_api_base_url: str = "https://api.telegram.org"
    """Telegram Bot API base URL (HTTPS)."""

    cors_origins: tuple[str, ...] = (
        "http://localhost:8501",
        "http://127.0.0.1:8501",
    )
    """Allowed CORS origins (closed to local Streamlit by default; override in ``.env``)."""

    @field_validator("database_url", "migrations_database_url")
    @classmethod
    def _require_psycopg_driver(cls, value: SecretStr | None) -> SecretStr | None:
        if value is not None and not value.get_secret_value().startswith(REQUIRED_DB_SCHEME):
            raise ValueError(f"Database URLs must use the '{REQUIRED_DB_SCHEME}' scheme.")
        return value

    @field_validator("api_token")
    @classmethod
    def _require_non_blank_token(cls, value: SecretStr) -> SecretStr:
        if not value.get_secret_value().strip():
            raise ValueError("API_TOKEN must not be empty.")
        return value

    @field_validator("api_base_url", "dolarapi_base_url", "telegram_api_base_url")
    @classmethod
    def _normalize_http_url(cls, value: str) -> str:
        cleaned = value.strip().rstrip("/")
        if not cleaned.startswith(("http://", "https://")):
            raise ValueError("HTTP URLs must start with 'http://' or 'https://'.")
        return cleaned

    @field_validator("telegram_bot_token", mode="before")
    @classmethod
    def _blank_token_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("telegram_allowed_chat_id", mode="before")
    @classmethod
    def _blank_chat_id_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("rates_cache_ttl_seconds")
    @classmethod
    def _require_non_negative_ttl(cls, value: int) -> int:
        if value < 0:
            raise ValueError("RATES_CACHE_TTL_SECONDS must be >= 0.")
        return value

    @property
    def effective_migrations_url(self) -> str:
        """URL Alembic should connect with."""
        url = self.migrations_database_url or self.database_url
        return url.get_secret_value()


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the process-wide settings instance."""
    return Settings()
