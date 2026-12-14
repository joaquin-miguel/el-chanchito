"""FastAPI webhook adapter for Telegram Bot API (`POST /api/v1/telegram/webhook`)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Header
from sqlalchemy.orm import Session

from core.config import get_settings
from core.db import get_db
from core.errors import ServiceUnavailableError
from modules.telegram import service
from modules.telegram.client import TelegramBotClient
from modules.telegram.schemas import TelegramUpdate, TelegramWebhookResponse

TELEGRAM_SECRET_HEADER = "X-Telegram-Bot-Api-Secret-Token"

telegram_router = APIRouter(prefix="/telegram", tags=["telegram"])


@telegram_router.post(
    "/webhook",
    response_model=TelegramWebhookResponse,
)
def telegram_webhook(
    update: TelegramUpdate,
    session: Annotated[Session, Depends(get_db)],
    secret_token: Annotated[str | None, Header(alias=TELEGRAM_SECRET_HEADER)] = None,
) -> TelegramWebhookResponse:
    """Receive a Telegram webhook update authenticated via `X-Telegram-Bot-Api-Secret-Token`."""
    settings = get_settings()
    service.verify_webhook_secret(
        provided_secret=secret_token,
        expected_secret=settings.telegram_webhook_secret,
    )
    if settings.telegram_bot_token is None or settings.telegram_allowed_chat_id is None:
        raise ServiceUnavailableError(
            "Telegram bot token and allowed chat ID must be configured.",
            code="telegram_not_configured",
        )

    client = TelegramBotClient(
        bot_token=settings.telegram_bot_token,
        base_url=settings.telegram_api_base_url,
        timeout_seconds=settings.telegram_timeout_seconds,
    )
    action = service.process_update(
        session,
        update=update,
        allowed_chat_id=settings.telegram_allowed_chat_id,
        client=client,
    )
    return TelegramWebhookResponse(ok=True, action=action)
