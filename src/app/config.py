"""Frontend-only runtime configuration for the Streamlit UI.

Streamlit never talks to PostgreSQL directly, so it intentionally does not require
``DATABASE_URL``. Values are loaded from ``st.secrets`` (Streamlit Community Cloud)
when present, falling back to environment variables and the local ``.env`` file.
"""

from collections.abc import Mapping
from functools import lru_cache
from typing import Any, Final

import streamlit as st
from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_SECRET_KEYS: Final[frozenset[str]] = frozenset(
    {"api_base_url", "api_token", "api_timeout_seconds", "demo_mode"}
)


class FrontendSettings(BaseSettings):
    """Runtime settings for the Streamlit multipage UI."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        frozen=True,
    )

    api_base_url: str = "http://127.0.0.1:8000"
    """Base URL of the FastAPI service (``https://...`` in cloud deployments)."""

    api_token: SecretStr
    """Bearer token sent in ``Authorization`` headers to FastAPI."""

    api_timeout_seconds: int = 10
    """HTTP timeout in seconds (increase to ~60 in free-tier demos to absorb cold starts)."""

    demo_mode: bool = False
    """When true, displays a subtle banner clarifying that the app runs on synthetic demo data."""

    @field_validator("api_base_url")
    @classmethod
    def _normalize_http_url(cls, value: str) -> str:
        cleaned = value.strip().rstrip("/")
        if not cleaned.startswith(("http://", "https://")):
            raise ValueError("API_BASE_URL must start with 'http://' or 'https://'.")
        return cleaned

    @field_validator("api_token")
    @classmethod
    def _require_non_blank_token(cls, value: SecretStr) -> SecretStr:
        if not value.get_secret_value().strip():
            raise ValueError("API_TOKEN must not be empty.")
        return value

    @field_validator("api_timeout_seconds")
    @classmethod
    def _require_positive_timeout(cls, value: int) -> int:
        if value < 1:
            raise ValueError("API_TIMEOUT_SECONDS must be >= 1.")
        return value


def _read_streamlit_secrets() -> dict[str, Any]:
    """Read recognized keys from ``st.secrets`` if a ``secrets.toml`` file exists."""
    try:
        if not st.secrets.load_if_toml_exists():
            return {}
        raw: Mapping[str, Any] = dict(st.secrets)
    except Exception:
        return {}
    return {k.lower(): v for k, v in raw.items() if k.lower() in _SECRET_KEYS}


def load_frontend_settings(
    secrets: Mapping[str, Any] | None = None,
    *,
    env_file: str | None = ".env",
) -> FrontendSettings:
    """Build ``FrontendSettings`` merging optional ``secrets`` over env vars / ``.env``."""
    overrides: dict[str, Any] = {}
    if secrets is not None:
        overrides = {k.lower(): v for k, v in secrets.items() if k.lower() in _SECRET_KEYS}
    return FrontendSettings(_env_file=env_file, **overrides)


@lru_cache(maxsize=1)
def get_frontend_settings() -> FrontendSettings:
    """Return the cached frontend settings instance."""
    return load_frontend_settings(_read_streamlit_secrets())
