"""Long-polling runner for the el-chanchito Telegram bot (``uv run python -m bot.main``)."""

import logging
import sys
import time
from typing import Final
from urllib.parse import urlparse

from app.api_client import ChanchitoApiClient
from bot.handlers import BotHandler
from bot.telegram_client import TelegramClient, TelegramClientError
from core.config import get_settings

logger = logging.getLogger(__name__)

_LOCAL_HOSTS: Final[frozenset[str]] = frozenset({"localhost", "127.0.0.1", "api"})
_ERROR_BACKOFF_SECONDS: Final = 5


def _warn_if_insecure_remote_api(api_base_url: str) -> None:
    parsed = urlparse(api_base_url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" and host not in _LOCAL_HOSTS:
        logger.warning(
            "API_BASE_URL (%s) usa HTTP fuera de localhost/red local: "
            "en producción configurá HTTPS obligatorio para proteger API_TOKEN.",
            api_base_url,
        )


def run_bot() -> int:
    """Start the single-user long-polling Telegram bot loop."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    settings = get_settings()

    if settings.telegram_bot_token is None or settings.telegram_allowed_chat_id is None:
        logger.error(
            "Falta configurar TELEGRAM_BOT_TOKEN y/o TELEGRAM_ALLOWED_CHAT_ID en tu .env. "
            "Revisá docs/estructura/fase_2_bot_telegram.md para el paso a paso."
        )
        return 1

    _warn_if_insecure_remote_api(settings.api_base_url)

    api_client = ChanchitoApiClient(
        base_url=settings.api_base_url,
        api_token=settings.api_token.get_secret_value(),
    )
    telegram = TelegramClient(
        bot_token=settings.telegram_bot_token.get_secret_value(),
        base_url=settings.telegram_api_base_url,
    )
    handler = BotHandler(
        allowed_chat_id=settings.telegram_allowed_chat_id,
        api_client=api_client,
        telegram=telegram,
    )

    logger.info(
        "Bot de el-chanchito iniciado (chat_id=%s, api=%s). Ctrl+C para detener.",
        settings.telegram_allowed_chat_id,
        settings.api_base_url,
    )

    offset: int | None = None
    try:
        while True:
            try:
                updates = telegram.get_updates(offset=offset)
            except TelegramClientError as error:
                logger.warning("Error consultando Telegram: %s (reintentando en %ss)", error, 5)
                time.sleep(_ERROR_BACKOFF_SECONDS)
                continue

            for update in updates:
                update_id = update.get("update_id")
                if isinstance(update_id, int):
                    offset = update_id + 1
                try:
                    handler.handle_update(update)
                except Exception:
                    logger.exception("Error inesperado procesando update_id=%s", update_id)
    except KeyboardInterrupt:
        logger.info("Bot detenido por el usuario.")
        return 0


if __name__ == "__main__":
    sys.exit(run_bot())
