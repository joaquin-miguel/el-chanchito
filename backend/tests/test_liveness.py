"""Seed AAA test confirming `/live` answers GET/HEAD without touching PostgreSQL."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import main as main_module
from core import db as core_db
from core.config import get_settings

SYNTHETIC_DB_URL = "postgresql+psycopg://chanchito_app:synthetic@127.0.0.1:1/unreachable"
SYNTHETIC_JWT_SECRET = "synthetic-liveness-test-jwt-secret-key-at-least-32-chars"


def test_live_endpoint_returns_ok_for_get_and_head_without_touching_database(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange: configure isolated settings and forbid any DB helper call to guarantee zero Neon I/O.
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("DATABASE_URL", SYNTHETIC_DB_URL)
    monkeypatch.setenv("JWT_SECRET_KEY", SYNTHETIC_JWT_SECRET)
    monkeypatch.setenv("COOKIE_SECURE", "true")

    def _forbid_db(*_args: object, **_kwargs: object) -> object:
        raise AssertionError("/live must never invoke PostgreSQL connectivity helpers.")

    monkeypatch.setattr(main_module, "check_db_connection", _forbid_db)
    monkeypatch.setattr(core_db, "get_engine", _forbid_db)

    try:
        get_settings.cache_clear()
        with TestClient(main_module.create_app()) as client:
            # Act: issue both GET and HEAD requests (covering cron-job.org and UptimeRobot).
            get_resp = client.get("/live")
            head_resp = client.head("/live")
    finally:
        get_settings.cache_clear()

    # Assert: both respond 200 with `Cache-Control: no-store` and never touch the database.
    assert get_resp.status_code == 200
    assert get_resp.headers["cache-control"] == "no-store"
    assert get_resp.json() == {"status": "ok"}

    assert head_resp.status_code == 200
    assert head_resp.headers["cache-control"] == "no-store"
