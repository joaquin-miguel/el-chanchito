"""Tests for operational Telegram alerts (HTTPS mocked, zero network required)."""

import json
import logging
from typing import Any

import httpx2
import pytest
from pydantic import SecretStr

from bot.telegram_client import TelegramClient
from core.alerts import AlertLevel, format_alert_message, send_telegram_alert
from core.config import Settings

DUMMY_DB = SecretStr("postgresql+psycopg://app:pass@localhost:5432/chanchito")
DUMMY_API_TOKEN = SecretStr("test-api-token")
DUMMY_BOT_TOKEN = "999999:SUPER_SECRET_ALERT_TOKEN"  # noqa: S105


def _make_settings(*, token: str | None = DUMMY_BOT_TOKEN, chat_id: int | None = 12345) -> Settings:
    return Settings(
        _env_file=None,
        database_url=DUMMY_DB,
        api_token=DUMMY_API_TOKEN,
        telegram_bot_token=SecretStr(token) if token is not None else None,
        telegram_allowed_chat_id=chat_id,
    )


class TestTelegramAlerts:
    def test_sends_formatted_alert_and_returns_true(self) -> None:
        captured: list[dict[str, Any]] = []

        def _ok_handler(request: httpx2.Request) -> httpx2.Response:
            captured.append(json.loads(request.content.decode()))
            return httpx2.Response(200, json={"ok": True, "result": {"message_id": 1}})

        client = TelegramClient(DUMMY_BOT_TOKEN, transport=httpx2.MockTransport(_ok_handler))
        sent = send_telegram_alert(
            "Backup fallido",
            "pg_dump devolvió código 1",
            level=AlertLevel.ERROR,
            settings=_make_settings(),
            client=client,
        )

        assert sent is True
        assert len(captured) == 1
        assert captured[0]["chat_id"] == 12345
        assert "[ERROR] el-chanchito · Backup fallido" in captured[0]["text"]
        assert "pg_dump devolvió código 1" in captured[0]["text"]

    def test_skips_cleanly_when_telegram_is_not_configured(self) -> None:
        assert (
            send_telegram_alert(
                "Prueba",
                "Sin token",
                settings=_make_settings(token=None, chat_id=12345),
            )
            is False
        )
        assert (
            send_telegram_alert(
                "Prueba",
                "Sin chat_id",
                settings=_make_settings(token=DUMMY_BOT_TOKEN, chat_id=None),
            )
            is False
        )

    def test_handles_delivery_error_without_raising_or_leaking_token(
        self, caplog: pytest.LogCaptureFixture
    ) -> None:
        def _fail_handler(request: httpx2.Request) -> httpx2.Response:
            raise httpx2.ConnectError("network down", request=request)

        client = TelegramClient(DUMMY_BOT_TOKEN, transport=httpx2.MockTransport(_fail_handler))
        with caplog.at_level(logging.WARNING):
            sent = send_telegram_alert(
                "Falla simulada",
                "Sin conectividad",
                settings=_make_settings(),
                client=client,
            )

        assert sent is False
        assert DUMMY_BOT_TOKEN not in caplog.text

    def test_format_alert_message_includes_level_and_details(self) -> None:
        text = format_alert_message("Disco lleno", "Quedan 200 MB", level=AlertLevel.WARNING)
        assert text.startswith("[WARNING] el-chanchito · Disco lleno\nQuedan 200 MB\n(")
