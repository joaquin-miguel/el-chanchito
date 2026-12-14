"""Minimal synchronous Telegram Bot API HTTP client built on stdlib `urllib`."""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from core.config import DEFAULT_TELEGRAM_API_BASE_URL, DEFAULT_TELEGRAM_TIMEOUT_SECONDS

MAX_TELEGRAM_RESPONSE_BYTES = 1_048_576
MAX_TELEGRAM_ERROR_BODY_BYTES = 4_096


class TelegramApiError(RuntimeError):
    """Raised when the Telegram Bot API cannot be reached or returns an error response."""


@dataclass(frozen=True, slots=True)
class InlineKeyboardButton:
    """Single Telegram inline keyboard button with callback payload (max 64 UTF-8 bytes)."""

    text: str
    callback_data: str


class TelegramBotProtocol(Protocol):
    """Minimal outbound Telegram interface consumed by `telegram.service`."""

    def send_message(
        self,
        *,
        chat_id: int,
        text: str,
        inline_keyboard: Sequence[Sequence[InlineKeyboardButton]] | None = None,
    ) -> None: ...

    def answer_callback_query(
        self,
        *,
        callback_query_id: str,
        text: str | None = None,
    ) -> None: ...

    def edit_message_text(
        self,
        *,
        chat_id: int,
        message_id: int,
        text: str,
    ) -> None: ...


class TelegramBotClient:
    """Synchronous stdlib `urllib` client for Telegram Bot API (no extra dependencies)."""

    def __init__(
        self,
        *,
        bot_token: str,
        base_url: str = DEFAULT_TELEGRAM_API_BASE_URL,
        timeout_seconds: int = DEFAULT_TELEGRAM_TIMEOUT_SECONDS,
    ) -> None:
        cleaned_token = bot_token.strip()
        if not cleaned_token:
            raise ValueError("Telegram bot token must not be empty.")

        normalized_url = base_url.strip().rstrip("/")
        if not normalized_url.startswith(("http://", "https://")):
            raise ValueError("Telegram API base URL must use http:// or https://.")
        if timeout_seconds <= 0:
            raise ValueError("Telegram timeout must be strictly positive.")

        self._bot_token = cleaned_token
        self._base_url = normalized_url
        self._timeout_seconds = timeout_seconds

    def _extract_safe_http_error_description(self, exc: HTTPError) -> str | None:
        """Read Telegram's JSON error description while guaranteeing `bot_token` is never echoed."""
        try:
            raw = exc.read(MAX_TELEGRAM_ERROR_BODY_BYTES)
            payload: object = json.loads(raw.decode("utf-8"), parse_float=str)
        except OSError, UnicodeDecodeError, json.JSONDecodeError:
            return None
        if not isinstance(payload, dict):
            return None
        description = payload.get("description")
        if not isinstance(description, str):
            return None
        cleaned = description.strip()
        if not cleaned or self._bot_token in cleaned:
            return None
        return cleaned

    def _post_json(
        self,
        method: str,
        payload: dict[str, object],
        *,
        timeout_seconds: int | None = None,
    ) -> object:
        """Execute a Telegram Bot API POST request without leaking `bot_token` in errors."""
        url = f"{self._base_url}/bot{self._bot_token}/{method}"
        body = json.dumps(payload).encode("utf-8")
        request = Request(
            url,
            data=body,
            headers={
                "Accept": "application/json",
                "Content-Type": "application/json",
                "User-Agent": "el-chanchito/2.0",
            },
            method="POST",
        )
        effective_timeout = (
            timeout_seconds if timeout_seconds is not None else self._timeout_seconds
        )
        try:
            with urlopen(request, timeout=effective_timeout) as response:  # noqa: S310
                raw_bytes = response.read(MAX_TELEGRAM_RESPONSE_BYTES + 1)
                if len(raw_bytes) > MAX_TELEGRAM_RESPONSE_BYTES:
                    raise TelegramApiError(
                        f"Telegram API '{method}' response exceeded maximum allowed size."
                    )
                # Avoid IEEE-754 floats while keeping JSON integer IDs intact.
                parsed: object = json.loads(raw_bytes.decode("utf-8"), parse_float=str)
        except HTTPError as exc:
            # Never include the full request URL/exception text because it contains the bot token.
            description = self._extract_safe_http_error_description(exc)
            suffix = f": {description}" if description else "."
            raise TelegramApiError(
                f"Telegram API '{method}' returned HTTP {exc.code}{suffix}"
            ) from None
        except URLError, TimeoutError, OSError, UnicodeDecodeError, json.JSONDecodeError:
            raise TelegramApiError(
                f"Telegram API '{method}' request failed due to a network or payload error."
            ) from None

        if not isinstance(parsed, dict) or parsed.get("ok") is not True:
            description = (
                parsed.get("description")
                if isinstance(parsed, dict) and isinstance(parsed.get("description"), str)
                else "unexpected response"
            )
            raise TelegramApiError(f"Telegram API '{method}' rejected request: {description}")

        return parsed.get("result")

    def send_message(
        self,
        *,
        chat_id: int,
        text: str,
        inline_keyboard: Sequence[Sequence[InlineKeyboardButton]] | None = None,
    ) -> None:
        """Send a plain-text message with an optional inline keyboard to `chat_id`."""
        payload: dict[str, object] = {
            "chat_id": chat_id,
            "text": text,
        }
        if inline_keyboard is not None:
            payload["reply_markup"] = {
                "inline_keyboard": [
                    [{"text": button.text, "callback_data": button.callback_data} for button in row]
                    for row in inline_keyboard
                ]
            }
        self._post_json("sendMessage", payload)

    def answer_callback_query(
        self,
        *,
        callback_query_id: str,
        text: str | None = None,
    ) -> None:
        """Acknowledge an inline button tap so Telegram clears the loading spinner."""
        payload: dict[str, object] = {"callback_query_id": callback_query_id}
        if text is not None:
            payload["text"] = text
        self._post_json("answerCallbackQuery", payload)

    def edit_message_text(
        self,
        *,
        chat_id: int,
        message_id: int,
        text: str,
    ) -> None:
        """Replace a previously sent prompt (clearing its inline keyboard to avoid double-taps)."""
        self._post_json(
            "editMessageText",
            {
                "chat_id": chat_id,
                "message_id": message_id,
                "text": text,
            },
        )

    def get_updates(
        self,
        *,
        offset: int | None = None,
        timeout: int = 25,
    ) -> list[dict[str, object]]:
        """Long-poll pending updates for local development without exposing a public webhook."""
        if timeout < 0:
            raise ValueError("Telegram poll timeout cannot be negative.")
        payload: dict[str, object] = {
            "timeout": timeout,
            "allowed_updates": ["message", "callback_query"],
        }
        if offset is not None:
            payload["offset"] = offset

        result = self._post_json(
            "getUpdates",
            payload,
            timeout_seconds=timeout + self._timeout_seconds,
        )
        if not isinstance(result, list):
            raise TelegramApiError("Telegram API 'getUpdates' returned a non-list result.")
        return [item for item in result if isinstance(item, dict)]

    def delete_webhook(self, *, drop_pending_updates: bool = False) -> None:
        """Clear any active webhook before starting local long-polling (`getUpdates`)."""
        self._post_json(
            "deleteWebhook",
            {"drop_pending_updates": drop_pending_updates},
        )
