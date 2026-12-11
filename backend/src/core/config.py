"""Application configuration loaded from environment variables and the repository `.env` file."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_ENV_FILE = REPO_ROOT / ".env"

DEFAULT_APP_ENV: Literal["development", "staging", "production"] = "development"
DEFAULT_TIMEZONE = "America/Argentina/Buenos_Aires"
DEFAULT_CORS_ORIGINS = "http://localhost:5173"
DEFAULT_ACCESS_TOKEN_EXPIRE_MINUTES = 15
DEFAULT_REFRESH_TOKEN_EXPIRE_DAYS = 30
DEFAULT_DOLARAPI_BASE_URL = "https://dolarapi.com/v1"
DEFAULT_DOLARAPI_TIMEOUT_SECONDS = 5
DEFAULT_RATES_CACHE_TTL_SECONDS = 300
MIN_JWT_SECRET_LENGTH = 32
PLACEHOLDER_SECRET_PREFIX = "change_me"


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
    jwt_secret_key: str
    access_token_expire_minutes: int = DEFAULT_ACCESS_TOKEN_EXPIRE_MINUTES
    refresh_token_expire_days: int = DEFAULT_REFRESH_TOKEN_EXPIRE_DAYS
    cookie_secure: bool = False
    dolarapi_base_url: str = DEFAULT_DOLARAPI_BASE_URL
    dolarapi_timeout_seconds: int = DEFAULT_DOLARAPI_TIMEOUT_SECONDS
    rates_cache_ttl_seconds: int = DEFAULT_RATES_CACHE_TTL_SECONDS

    @field_validator("database_url", "migrations_database_url")
    @classmethod
    def validate_non_empty_url(cls, value: str) -> str:
        """Reject empty connection strings early at startup instead of failing mid-request."""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Database URL must not be empty.")
        return cleaned

    @field_validator("jwt_secret_key")
    @classmethod
    def validate_jwt_secret_key(cls, value: str) -> str:
        """Enforce a minimum HMAC key length to avoid weak HS256 signing secrets."""
        cleaned = value.strip()
        if len(cleaned) < MIN_JWT_SECRET_LENGTH:
            raise ValueError(
                f"JWT_SECRET_KEY must be at least {MIN_JWT_SECRET_LENGTH} characters long."
            )
        return cleaned

    @field_validator("access_token_expire_minutes", "refresh_token_expire_days")
    @classmethod
    def validate_positive_lifetime(cls, value: int) -> int:
        """Ensure token expiration settings are strictly positive integers."""
        if value <= 0:
            raise ValueError("Token expiration values must be positive.")
        return value

    @field_validator("dolarapi_base_url")
    @classmethod
    def validate_dolarapi_base_url(cls, value: str) -> str:
        """Require an HTTP(S) base URL and strip trailing slashes (blocks `file://` in urllib)."""
        cleaned = value.strip().rstrip("/")
        if not cleaned.startswith(("http://", "https://")):
            raise ValueError("DOLARAPI_BASE_URL must start with http:// or https://.")
        return cleaned

    @field_validator("dolarapi_timeout_seconds")
    @classmethod
    def validate_dolarapi_timeout(cls, value: int) -> int:
        """Ensure outbound HTTP timeout is strictly positive."""
        if value <= 0:
            raise ValueError("DOLARAPI_TIMEOUT_SECONDS must be positive.")
        return value

    @field_validator("rates_cache_ttl_seconds")
    @classmethod
    def validate_rates_cache_ttl(cls, value: int) -> int:
        """Allow zero (disabled) or positive TTL seconds for in-memory rate caching."""
        if value < 0:
            raise ValueError("RATES_CACHE_TTL_SECONDS cannot be negative.")
        return value

    @model_validator(mode="after")
    def validate_production_secrets(self) -> Settings:
        """Reject placeholder JWT secrets and non-HTTPS DolarAPI URLs in production."""
        if self.app_env == "production" and self.jwt_secret_key.lower().startswith(
            PLACEHOLDER_SECRET_PREFIX
        ):
            raise ValueError(
                "JWT_SECRET_KEY must be replaced with a real random secret in production."
            )
        if self.app_env == "production" and not self.dolarapi_base_url.startswith("https://"):
            raise ValueError("DOLARAPI_BASE_URL must use https:// in production.")
        return self

    @property
    def cors_origins_list(self) -> list[str]:
        """Parse comma-separated CORS origins into a clean list."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached Settings instance (clearable via `get_settings.cache_clear()` in tests)."""
    return Settings()
