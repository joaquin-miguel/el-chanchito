"""Application configuration loaded from environment variables and the repository `.env` file."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_ENV_FILE = REPO_ROOT / ".env"

DEFAULT_APP_ENV: Literal["development", "staging", "production"] = "development"
DEFAULT_TIMEZONE = "America/Argentina/Buenos_Aires"
DEFAULT_CORS_ORIGINS = "http://localhost:5173"


class Settings(BaseSettings):
    """Typed runtime settings shared across the backend and Alembic migrations."""

    # Ignore unrelated keys in `.env` (e.g. Docker Compose POSTGRES_* or future module settings).
    model_config = SettingsConfigDict(
        env_file=DEFAULT_ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: Literal["development", "staging", "production"] = DEFAULT_APP_ENV
    tz: str = DEFAULT_TIMEZONE
    database_url: str
    migrations_database_url: str
    cors_origins: str = DEFAULT_CORS_ORIGINS

    @field_validator("database_url", "migrations_database_url")
    @classmethod
    def validate_non_empty_url(cls, value: str) -> str:
        """Reject empty connection strings early at startup instead of failing mid-request."""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Database URL must not be empty.")
        return cleaned

    @property
    def cors_origins_list(self) -> list[str]:
        """Parse comma-separated CORS origins into a clean list."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached Settings instance (clearable via `get_settings.cache_clear()` in tests)."""
    return Settings()
