"""Operational alerting helper via Telegram HTTPS API.

Reuses ``TelegramClient`` with zero extra dependencies. Never raises on missing
Telegram configuration or transient delivery errors so alerting cannot crash the
underlying job, and never exposes ``TELEGRAM_BOT_TOKEN`` in logs.
"""

import logging
from enum import StrEnum

from bot.telegram_client import TelegramClient, TelegramClientError
from core.clock import now
from core.config import Settings, get_settings

logger = logging.getLogger(__name__)


class AlertLevel(StrEnum):
    """Severity prefix attached to operational alerts."""

    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"


def format_alert_message(
    title: str,
    detail: str,
    *,
    level: AlertLevel = AlertLevel.ERROR,
) -> str:
    """Build a concise, timestamped Spanish alert message (Buenos Aires timezone)."""
    stamp = now().strftime("%d/%m/%Y %H:%M")
    return f"[{level.value}] el-chanchito · {title}\n{detail}\n({stamp})"


def send_telegram_alert(
    title: str,
    detail: str,
    *,
    level: AlertLevel = AlertLevel.ERROR,
    settings: Settings | None = None,
    client: TelegramClient | None = None,
) -> bool:
    """Deliver an operational alert to the configured Telegram chat.

    Returns ``True`` when Telegram accepted the message, ``False`` when Telegram is
    not configured or delivery failed.
    """
    cfg = settings or get_settings()
    chat_id = cfg.telegram_allowed_chat_id
    bot_token = cfg.telegram_bot_token

    if chat_id is None:
        logger.info("Telegram alert skipped (TELEGRAM_ALLOWED_CHAT_ID unset).")
        return False

    tg = client
    if tg is None:
        if bot_token is None:
            logger.info("Telegram alert skipped (TELEGRAM_BOT_TOKEN unset).")
            return False
        tg = TelegramClient(
            bot_token=bot_token.get_secret_value(),
            base_url=cfg.telegram_api_base_url,
        )
    message = format_alert_message(title, detail, level=level)
    try:
        tg.send_message(chat_id, message)
    except TelegramClientError as error:
        logger.warning("Failed to deliver Telegram alert (%s): %s", title, error)
        return False
    return True
