"""Application configuration loaded from environment variables and the repository `.env` file."""

from __future__ import annotations

import re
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
DEFAULT_TELEGRAM_API_BASE_URL = "https://api.telegram.org"
DEFAULT_TELEGRAM_TIMEOUT_SECONDS = 10
DEFAULT_TELEGRAM_ALERT_COOLDOWN_SECONDS = 300
MIN_JWT_SECRET_LENGTH = 32
MIN_TELEGRAM_WEBHOOK_SECRET_LENGTH = 16
MAX_TELEGRAM_WEBHOOK_SECRET_LENGTH = 256
TELEGRAM_WEBHOOK_SECRET_RE = re.compile(r"^[A-Za-z0-9_-]+$")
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
    migrations_database_url: str | None = None
    cors_origins: str = DEFAULT_CORS_ORIGINS
    jwt_secret_key: str
    access_token_expire_minutes: int = DEFAULT_ACCESS_TOKEN_EXPIRE_MINUTES
    refresh_token_expire_days: int = DEFAULT_REFRESH_TOKEN_EXPIRE_DAYS
    cookie_secure: bool = False
    dolarapi_base_url: str = DEFAULT_DOLARAPI_BASE_URL
    dolarapi_timeout_seconds: int = DEFAULT_DOLARAPI_TIMEOUT_SECONDS
    rates_cache_ttl_seconds: int = DEFAULT_RATES_CACHE_TTL_SECONDS
    telegram_bot_token: str | None = None
    telegram_webhook_secret: str | None = None
    telegram_allowed_chat_id: int | None = None
    telegram_api_base_url: str = DEFAULT_TELEGRAM_API_BASE_URL
    telegram_timeout_seconds: int = DEFAULT_TELEGRAM_TIMEOUT_SECONDS
    telegram_alerts_enabled: bool = False
    telegram_alert_cooldown_seconds: int = DEFAULT_TELEGRAM_ALERT_COOLDOWN_SECONDS
    demo_login_banner_enabled: bool = False
    demo_login_username: str | None = None
    demo_login_password: str | None = None

    @field_validator("database_url")
    @classmethod
    def validate_non_empty_url(cls, value: str) -> str:
        """Reject empty connection strings early at startup instead of failing mid-request."""
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Database URL must not be empty.")
        return cleaned

    @field_validator("migrations_database_url", mode="before")
    @classmethod
    def normalize_optional_migrations_url(cls, value: object) -> object:
        """Allow omitting `MIGRATIONS_DATABASE_URL` in runtime API containers (least privilege)."""
        if isinstance(value, str):
            cleaned = value.strip()
            return cleaned or None
        return value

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

    @field_validator(
        "telegram_bot_token",
        "telegram_webhook_secret",
        "demo_login_username",
        "demo_login_password",
        mode="before",
    )
    @classmethod
    def normalize_optional_telegram_secret(cls, value: object) -> object:
        """Treat blank `.env` values as `None` so optional credentials stay cleanly unset."""
        if isinstance(value, str):
            cleaned = value.strip()
            return cleaned or None
        return value

    @field_validator("telegram_webhook_secret")
    @classmethod
    def validate_telegram_webhook_secret(cls, value: str | None) -> str | None:
        """Enforce Telegram `secret_token` charset (`[A-Za-z0-9_-]`) and minimum entropy length."""
        if value is None:
            return None
        if (
            len(value) < MIN_TELEGRAM_WEBHOOK_SECRET_LENGTH
            or len(value) > MAX_TELEGRAM_WEBHOOK_SECRET_LENGTH
        ):
            raise ValueError(
                f"TELEGRAM_WEBHOOK_SECRET must be between {MIN_TELEGRAM_WEBHOOK_SECRET_LENGTH} "
                f"and {MAX_TELEGRAM_WEBHOOK_SECRET_LENGTH} characters long."
            )
        if not TELEGRAM_WEBHOOK_SECRET_RE.fullmatch(value):
            raise ValueError(
                "TELEGRAM_WEBHOOK_SECRET may only contain letters, digits, '_' and '-'."
            )
        return value

    @field_validator("telegram_allowed_chat_id", mode="before")
    @classmethod
    def normalize_optional_telegram_chat_id(cls, value: object) -> object:
        """Normalize blank `.env` chat IDs to `None` while rejecting booleans."""
        if isinstance(value, bool):
            raise ValueError("TELEGRAM_ALLOWED_CHAT_ID must be an integer chat ID.")
        if isinstance(value, str):
            cleaned = value.strip()
            return cleaned or None
        return value

    @field_validator("telegram_allowed_chat_id")
    @classmethod
    def validate_telegram_chat_id(cls, value: int | None) -> int | None:
        """Reject zero as an invalid Telegram chat ID."""
        if value is not None and value == 0:
            raise ValueError("TELEGRAM_ALLOWED_CHAT_ID cannot be zero.")
        return value

    @field_validator("telegram_api_base_url")
    @classmethod
    def validate_telegram_api_base_url(cls, value: str) -> str:
        """Require an HTTP(S) Telegram Bot API base URL and strip trailing slashes."""
        cleaned = value.strip().rstrip("/")
        if not cleaned.startswith(("http://", "https://")):
            raise ValueError("TELEGRAM_API_BASE_URL must start with http:// or https://.")
        return cleaned

    @field_validator("telegram_timeout_seconds")
    @classmethod
    def validate_telegram_timeout(cls, value: int) -> int:
        """Ensure outbound Telegram HTTP timeout is strictly positive."""
        if value <= 0:
            raise ValueError("TELEGRAM_TIMEOUT_SECONDS must be positive.")
        return value

    @field_validator("telegram_alert_cooldown_seconds")
    @classmethod
    def validate_telegram_alert_cooldown(cls, value: int) -> int:
        """Allow zero (disabled) or positive cooldown seconds between identical alerts."""
        if value < 0:
            raise ValueError("TELEGRAM_ALERT_COOLDOWN_SECONDS cannot be negative.")
        return value

    @model_validator(mode="after")
    def validate_demo_login_banner(self) -> Settings:
        """Require both demo credentials whenever the public Demo login banner is opted in."""
        if self.demo_login_banner_enabled and (
            self.demo_login_username is None or self.demo_login_password is None
        ):
            raise ValueError(
                "DEMO_LOGIN_USERNAME and DEMO_LOGIN_PASSWORD must be set when "
                "DEMO_LOGIN_BANNER_ENABLED=true."
            )
        return self

    @model_validator(mode="after")
    def validate_production_secrets(self) -> Settings:
        """Reject insecure cookies, placeholder secrets, and non-HTTPS upstream URLs in prod."""
        if self.app_env == "production" and not self.cookie_secure:
            raise ValueError(
                "COOKIE_SECURE must be true in production to protect refresh cookies over HTTPS."
            )
        if self.app_env == "production" and self.jwt_secret_key.lower().startswith(
            PLACEHOLDER_SECRET_PREFIX
        ):
            raise ValueError(
                "JWT_SECRET_KEY must be replaced with a real random secret in production."
            )
        if self.app_env == "production" and not self.dolarapi_base_url.startswith("https://"):
            raise ValueError("DOLARAPI_BASE_URL must use https:// in production.")
        if self.app_env == "production" and not self.telegram_api_base_url.startswith("https://"):
            raise ValueError("TELEGRAM_API_BASE_URL must use https:// in production.")
        if (
            self.app_env == "production"
            and self.telegram_webhook_secret is not None
            and self.telegram_webhook_secret.lower().startswith(PLACEHOLDER_SECRET_PREFIX)
        ):
            raise ValueError(
                "TELEGRAM_WEBHOOK_SECRET must be replaced with a real secret in production."
            )
        return self

    @property
    def cors_origins_list(self) -> list[str]:
        """Parse comma-separated CORS origins into a clean list."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return a cached Settings instance (clearable via `get_settings.cache_clear()` in tests)."""
    return Settings()
