"""Minimal Pydantic schemas for Telegram Bot API webhook updates and responses."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class TelegramChat(BaseModel):
    """Subset of Telegram's `Chat` object needed for `chat_id` authorization and replies."""

    model_config = ConfigDict(extra="ignore")

    id: int


class TelegramMessage(BaseModel):
    """Subset of Telegram's `Message` object carrying text or inline-keyboard context."""

    model_config = ConfigDict(extra="ignore")

    message_id: int
    chat: TelegramChat
    text: str | None = None


class TelegramCallbackQuery(BaseModel):
    """Subset of Telegram's `CallbackQuery` fired when the user taps an inline category button."""

    model_config = ConfigDict(extra="ignore")

    id: str
    data: str | None = None
    message: TelegramMessage | None = None


class TelegramUpdate(BaseModel):
    """Minimal Telegram `Update` envelope accepted by both webhook and long-polling."""

    model_config = ConfigDict(extra="ignore")

    update_id: int
    message: TelegramMessage | None = None
    callback_query: TelegramCallbackQuery | None = None


class TelegramWebhookResponse(BaseModel):
    """Acknowledgement returned to Telegram's webhook delivery endpoint."""

    ok: bool = True
    action: str
