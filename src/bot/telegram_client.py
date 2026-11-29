"""Minimal HTTPS client for the Telegram Bot API built on ``httpx2``.

Never interpolates the bot token into exception messages or logs.
"""

from dataclasses import dataclass
from typing import Any, Final

import httpx2

from core.exceptions import ElChanchitoError

DEFAULT_TELEGRAM_API_URL: Final = "https://api.telegram.org"
DEFAULT_HTTP_TIMEOUT_SECONDS: Final = 35


class TelegramClientError(ElChanchitoError):
    """Raised when the Telegram Bot API cannot be reached or returns ``ok=false``."""


@dataclass(frozen=True)
class InlineButton:
    """One inline keyboard button attached to a Telegram message."""

    text: str
    callback_data: str


class TelegramClient:
    """Synchronous Telegram Bot API client using long-polling (``getUpdates``)."""

    def __init__(
        self,
        bot_token: str,
        *,
        base_url: str = DEFAULT_TELEGRAM_API_URL,
        timeout: int = DEFAULT_HTTP_TIMEOUT_SECONDS,
        transport: httpx2.BaseTransport | None = None,
    ) -> None:
        token = bot_token.strip()
        if not token:
            raise ValueError("Telegram bot token must not be empty.")
        self._api_prefix = f"{base_url.rstrip('/')}/bot{token}"
        self._timeout = timeout
        self._transport = transport

    def _call(self, method: str, payload: dict[str, Any]) -> Any:
        url = f"{self._api_prefix}/{method}"
        try:
            with httpx2.Client(timeout=self._timeout, transport=self._transport) as http:
                response = http.post(url, json=payload)
        except httpx2.RequestError as error:
            raise TelegramClientError(
                f"No se pudo conectar con Telegram Bot API ({method})."
            ) from error

        if not response.is_success:
            raise TelegramClientError(
                f"Telegram Bot API respondió HTTP {response.status_code} en {method}."
            )

        try:
            body = response.json()
        except ValueError as error:
            raise TelegramClientError(
                f"Respuesta JSON inválida desde Telegram Bot API ({method})."
            ) from error

        if not isinstance(body, dict) or not body.get("ok"):
            desc = body.get("description") if isinstance(body, dict) else None
            detail = f": {desc}" if isinstance(desc, str) else ""
            raise TelegramClientError(f"Telegram rechazó {method}{detail}.")

        return body.get("result")

    def get_updates(
        self,
        *,
        offset: int | None = None,
        timeout_seconds: int = 25,
    ) -> list[dict[str, Any]]:
        """Long-poll pending updates from Telegram."""
        payload: dict[str, Any] = {
            "timeout": timeout_seconds,
            "allowed_updates": ["message", "callback_query"],
        }
        if offset is not None:
            payload["offset"] = offset
        result = self._call("getUpdates", payload)
        if not isinstance(result, list):
            return []
        return [item for item in result if isinstance(item, dict)]

    def send_message(
        self,
        chat_id: int,
        text: str,
        *,
        inline_keyboard: list[list[InlineButton]] | None = None,
    ) -> None:
        """Send a plain text message, optionally with an inline button keyboard."""
        payload: dict[str, Any] = {"chat_id": chat_id, "text": text}
        if inline_keyboard:
            payload["reply_markup"] = {
                "inline_keyboard": [
                    [{"text": btn.text, "callback_data": btn.callback_data} for btn in row]
                    for row in inline_keyboard
                ]
            }
        self._call("sendMessage", payload)

    def answer_callback_query(
        self,
        callback_query_id: str,
        *,
        text: str | None = None,
    ) -> None:
        """Acknowledge an inline button tap so Telegram clears the loading indicator."""
        payload: dict[str, Any] = {"callback_query_id": callback_query_id}
        if text:
            payload["text"] = text
        self._call("answerCallbackQuery", payload)

    def edit_message_text(self, chat_id: int, message_id: int, text: str) -> None:
        """Replace a prompt message's text (and remove its inline keyboard)."""
        self._call(
            "editMessageText",
            {"chat_id": chat_id, "message_id": message_id, "text": text},
        )
