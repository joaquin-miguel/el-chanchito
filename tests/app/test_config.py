"""Unit tests for frontend-only Streamlit runtime settings (no DB URL required)."""

import pytest
from pydantic import ValidationError

from app.config import load_frontend_settings

FAKE_TOKEN = "demo-unit-token"  # noqa: S105 - dummy value for tests


class TestFrontendSettings:
    def test_loads_from_secrets_mapping_without_database_url(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.delenv("DATABASE_URL", raising=False)
        monkeypatch.delenv("API_TOKEN", raising=False)
        monkeypatch.delenv("API_BASE_URL", raising=False)

        settings = load_frontend_settings(
            {
                "API_BASE_URL": "https://el-chanchito-api.onrender.com/",
                "API_TOKEN": FAKE_TOKEN,
                "API_TIMEOUT_SECONDS": 60,
                "DEMO_MODE": True,
                "IGNORED_EXTRA_KEY": "ignored",
            },
            env_file=None,
        )

        assert settings.api_base_url == "https://el-chanchito-api.onrender.com"
        assert settings.api_token.get_secret_value() == FAKE_TOKEN
        assert settings.api_timeout_seconds == 60
        assert settings.demo_mode is True

    def test_rejects_non_positive_timeout(self) -> None:
        with pytest.raises(ValidationError):
            load_frontend_settings(
                {"API_TOKEN": FAKE_TOKEN, "API_TIMEOUT_SECONDS": 0},
                env_file=None,
            )
