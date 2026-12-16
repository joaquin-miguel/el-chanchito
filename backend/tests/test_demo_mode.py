"""Seed AAA tests for T5.3b Demo login hint endpoint, weak demo password guard, and cron reset."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from core.config import get_settings
from core.errors import ValidationDomainError
from main import create_app
from modules.auth.service import validate_password_policy
from scripts.seed_demo import NON_INTERACTIVE_RESET_ENV_VAR, SeedDemoError, run_cli

SYNTHETIC_DB_URL = "postgresql+psycopg://chanchito_app:synthetic@127.0.0.1:5432/demo"
SYNTHETIC_JWT_SECRET = "synthetic-demo-test-jwt-secret-key-at-least-32-chars"


def test_demo_hint_disabled_by_default_and_exposes_credentials_only_when_opted_in(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange: isolate settings mirroring Personal prod (banner off) vs Demo prod (banner on).
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("DATABASE_URL", SYNTHETIC_DB_URL)
    monkeypatch.setenv("JWT_SECRET_KEY", SYNTHETIC_JWT_SECRET)
    monkeypatch.setenv("COOKIE_SECURE", "true")
    monkeypatch.setenv("DEMO_LOGIN_BANNER_ENABLED", "false")
    monkeypatch.delenv("DEMO_LOGIN_USERNAME", raising=False)
    monkeypatch.delenv("DEMO_LOGIN_PASSWORD", raising=False)

    try:
        # Act: query `/api/v1/auth/demo-hint` with banner off, then opt in with `demo`/`demo`.
        get_settings.cache_clear()
        with TestClient(create_app()) as client:
            personal_resp = client.get("/api/v1/auth/demo-hint")

        monkeypatch.setenv("DEMO_LOGIN_BANNER_ENABLED", "true")
        monkeypatch.setenv("DEMO_LOGIN_USERNAME", "demo")
        monkeypatch.setenv("DEMO_LOGIN_PASSWORD", "demo")
        get_settings.cache_clear()

        with TestClient(create_app()) as client:
            demo_resp = client.get("/api/v1/auth/demo-hint")
    finally:
        get_settings.cache_clear()

    # Assert: Personal never emits credentials; Demo returns them with `Cache-Control: no-store`.
    assert personal_resp.status_code == 200
    assert personal_resp.headers["cache-control"] == "no-store"
    assert personal_resp.json() == {"enabled": False, "username": None, "password": None}

    assert demo_resp.status_code == 200
    assert demo_resp.headers["cache-control"] == "no-store"
    assert demo_resp.json() == {"enabled": True, "username": "demo", "password": "demo"}


def test_non_interactive_demo_reset_and_weak_demo_password_enforce_safety_guards(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange: remove non-interactive reset env lock and start in `development` mode.
    monkeypatch.delenv(NON_INTERACTIVE_RESET_ENV_VAR, raising=False)
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("DATABASE_URL", SYNTHETIC_DB_URL)
    monkeypatch.setenv("JWT_SECRET_KEY", SYNTHETIC_JWT_SECRET)
    monkeypatch.setenv("COOKIE_SECURE", "false")

    try:
        get_settings.cache_clear()

        # Act & Assert: non-interactive reset fails without explicit env lock; `demo` password is
        # allowed ONLY when opted in under non-production and remains rejected by default or prod.
        with pytest.raises(SeedDemoError, match=NON_INTERACTIVE_RESET_ENV_VAR):
            run_cli(["--apply", "--reset", "--confirm-reset-demo", "--non-interactive"])

        validate_password_policy("demo", allow_weak_demo_password=True)

        with pytest.raises(ValidationDomainError) as default_exc:
            validate_password_policy("demo")
        assert default_exc.value.code == "weak_password"

        monkeypatch.setenv("APP_ENV", "production")
        monkeypatch.setenv("COOKIE_SECURE", "true")
        get_settings.cache_clear()
        with pytest.raises(ValidationDomainError) as prod_exc:
            validate_password_policy("demo", allow_weak_demo_password=True)
        assert prod_exc.value.code == "demo_password_forbidden_in_production"
    finally:
        get_settings.cache_clear()
