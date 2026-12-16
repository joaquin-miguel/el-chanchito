"""Seed AAA tests for T5.3a operational alerts, 500 error handling, and 7-backup retention."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from core.alerts import TelegramAlertService
from core.errors import register_error_handlers
from scripts.backup_db import prune_old_backups


def test_alert_service_deduplicates_within_cooldown_and_resends_after_expiry() -> None:
    # Arrange: configure alert service with a deterministic manual clock and in-memory sink.
    current_time = [100.0]
    sent_messages: list[str] = []
    service = TelegramAlertService(
        enabled=True,
        bot_token=None,
        chat_id=None,
        app_env="production",
        cooldown_seconds=300,
        clock=lambda: current_time[0],
        sender=sent_messages.append,
    )

    # Act: trigger the same 5xx signature immediately, inside cooldown, and after cooldown expiry.
    first = service.notify_unhandled_5xx(
        method="GET",
        path="/api/v1/analytics/summary",
        exception_type="OperationalError",
    )
    current_time[0] = 250.0
    duplicate = service.notify_unhandled_5xx(
        method="GET",
        path="/api/v1/analytics/summary",
        exception_type="OperationalError",
    )
    current_time[0] = 405.0
    after_cooldown = service.notify_unhandled_5xx(
        method="GET",
        path="/api/v1/analytics/summary",
        exception_type="OperationalError",
    )

    # Assert: duplicates inside the 300s window are suppressed, then delivery resumes cleanly.
    assert first is True
    assert duplicate is False
    assert after_cooldown is True
    assert len(sent_messages) == 2
    assert "GET /api/v1/analytics/summary" in sent_messages[0]
    assert "OperationalError" in sent_messages[0]
    assert "ART" in sent_messages[0]


def test_unhandled_500_returns_safe_json_and_sends_sanitized_telegram_alert() -> None:
    # Arrange: wire a minimal FastAPI app whose route raises an exception containing secrets.
    sent_messages: list[str] = []
    alert_service = TelegramAlertService(
        enabled=True,
        bot_token="123456:SYNTHETIC_BOT_SECRET",
        chat_id=999_001,
        app_env="production",
        cooldown_seconds=300,
        sender=sent_messages.append,
    )
    app = FastAPI()
    register_error_handlers(app, alert_service=alert_service)

    @app.get("/api/v1/boom")
    def boom_route() -> dict[str, str]:
        raise RuntimeError("postgresql+psycopg://owner:supersecret@db:5432/prod connection lost")

    # Act: call the failing endpoint with a sensitive query param and let FastAPI handle the 500.
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/api/v1/boom?token=sensitive-query-value")

    # Assert: response hides internal details and the Telegram alert carries zero secrets/queries.
    assert response.status_code == 500
    assert response.json() == {
        "detail": "Internal server error.",
        "code": "internal_server_error",
    }
    assert len(sent_messages) == 1
    alert_text = sent_messages[0]
    assert "GET /api/v1/boom" in alert_text
    assert "RuntimeError" in alert_text
    assert "supersecret" not in alert_text
    assert "sensitive-query-value" not in alert_text
    assert "SYNTHETIC_BOT_SECRET" not in alert_text


def test_prune_old_backups_keeps_latest_seven_and_preserves_unrelated_files(tmp_path: Path) -> None:
    # Arrange: create 9 timestamped backups plus 2 unrelated files in an isolated temp directory.
    dump_names = [f"el_chanchito_202612{day:02d}_030000_ART.dump" for day in range(1, 10)]
    for name in dump_names:
        (tmp_path / name).write_bytes(b"PGDMP-synthetic")

    unrelated_note = tmp_path / "notes.txt"
    unrelated_note.write_text("keep me", encoding="utf-8")
    in_progress_tmp = tmp_path / ".el_chanchito_20261210_030000_ART.dump.tmp"
    in_progress_tmp.write_bytes(b"partial")

    # Act: apply the default 7-backup retention policy.
    deleted = prune_old_backups(tmp_path, keep=7)

    # Assert: only the 2 oldest dumps are removed; newest 7 dumps and unrelated files survive.
    deleted_names = sorted(path.name for path in deleted)
    remaining_dumps = sorted(
        path.name for path in tmp_path.glob("el_chanchito_*_ART.dump") if path.is_file()
    )
    assert deleted_names == dump_names[:2]
    assert remaining_dumps == dump_names[2:]
    assert unrelated_note.exists()
    assert in_progress_tmp.exists()
