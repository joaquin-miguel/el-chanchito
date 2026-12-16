"""Minimal, secret-safe Telegram operational alerting for 5xx errors and failed backups.

Kept inside `core/` using stdlib `urllib` so infrastructure (`core/errors.py` and CLI scripts)
never imports from `modules/telegram/` (preserving strict modular boundaries).
"""

from __future__ import annotations

import json
import logging
import os
import re
from collections.abc import Callable
from contextlib import suppress
from threading import Lock
from time import monotonic
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from core.clock import now_art
from core.config import (
    DEFAULT_TELEGRAM_ALERT_COOLDOWN_SECONDS,
    DEFAULT_TELEGRAM_API_BASE_URL,
    DEFAULT_TELEGRAM_TIMEOUT_SECONDS,
    Settings,
    get_settings,
)

logger = logging.getLogger(__name__)

DEFAULT_MAX_ALERT_SIGNATURES = 128
MAX_ALERT_HTTP_TIMEOUT_SECONDS = 5
MAX_ALERT_TEXT_LENGTH = 3_500
MAX_REASON_LENGTH = 300

_CREDENTIAL_URL_RE = re.compile(r"([a-zA-Z][a-zA-Z0-9+.-]*://)([^\s/@]+)@")
_TRUTHY_ENV_VALUES = frozenset({"1", "true", "yes", "on"})


def sanitize_alert_detail(detail: str, *, secrets_to_scrub: tuple[str, ...] = ()) -> str:
    """Strip credentials, collapse whitespace, and cap length before sending an alert message."""
    cleaned = _CREDENTIAL_URL_RE.sub(r"\1[REDACTED]@", detail)
    for secret in secrets_to_scrub:
        if secret:
            cleaned = cleaned.replace(secret, "[REDACTED]")
    cleaned = " ".join(cleaned.split())
    if len(cleaned) > MAX_REASON_LENGTH:
        return f"{cleaned[: MAX_REASON_LENGTH - 3]}..."
    return cleaned or "sin detalle adicional"


def _post_telegram_message(
    *,
    bot_token: str,
    chat_id: int,
    text: str,
    base_url: str,
    timeout_seconds: int,
) -> None:
    """Send a plain text alert to Telegram Bot API without ever logging the bot token."""
    normalized_url = base_url.strip().rstrip("/")
    if not normalized_url.startswith(("http://", "https://")):
        raise ValueError("Telegram API base URL must use http:// or https://.")

    payload = json.dumps(
        {
            "chat_id": chat_id,
            "text": text[:MAX_ALERT_TEXT_LENGTH],
            "disable_web_page_preview": True,
        },
        ensure_ascii=False,
    ).encode("utf-8")
    request = Request(
        url=f"{normalized_url}/bot{bot_token}/sendMessage",
        data=payload,
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    timeout = min(max(timeout_seconds, 1), MAX_ALERT_HTTP_TIMEOUT_SECONDS)
    with urlopen(request, timeout=timeout) as response:
        if response.status >= 400:
            raise RuntimeError(f"Telegram API returned HTTP {response.status}.")


class TelegramAlertService:
    """Bounded, cooldown-deduplicated Telegram notifier for operational incidents."""

    def __init__(
        self,
        *,
        enabled: bool,
        bot_token: str | None,
        chat_id: int | None,
        app_env: str = "development",
        base_url: str = DEFAULT_TELEGRAM_API_BASE_URL,
        timeout_seconds: int = DEFAULT_TELEGRAM_TIMEOUT_SECONDS,
        cooldown_seconds: int = DEFAULT_TELEGRAM_ALERT_COOLDOWN_SECONDS,
        max_keys: int = DEFAULT_MAX_ALERT_SIGNATURES,
        clock: Callable[[], float] = monotonic,
        sender: Callable[[str], None] | None = None,
    ) -> None:
        if cooldown_seconds < 0:
            raise ValueError("cooldown_seconds cannot be negative.")
        if max_keys <= 0:
            raise ValueError("max_keys must be positive.")

        self._enabled = enabled
        self._bot_token = bot_token.strip() if bot_token else None
        self._chat_id = chat_id
        self._app_env = app_env
        self._base_url = base_url
        self._timeout_seconds = timeout_seconds
        self._cooldown_seconds = float(cooldown_seconds)
        self._max_keys = max_keys
        self._clock = clock
        self._sender = sender
        self._lock = Lock()
        self._last_sent_at: dict[str, float] = {}

    @classmethod
    def from_settings(cls, settings: Settings) -> TelegramAlertService:
        """Build an alert service from validated application `Settings`."""
        return cls(
            enabled=settings.telegram_alerts_enabled,
            bot_token=settings.telegram_bot_token,
            chat_id=settings.telegram_allowed_chat_id,
            app_env=settings.app_env,
            base_url=settings.telegram_api_base_url,
            timeout_seconds=settings.telegram_timeout_seconds,
            cooldown_seconds=settings.telegram_alert_cooldown_seconds,
        )

    @classmethod
    def from_env(cls, *, cooldown_seconds: int = 0) -> TelegramAlertService:
        """Build an alert service directly from env for standalone CLI scripts (no JWT needed)."""
        enabled = (
            os.environ.get("TELEGRAM_ALERTS_ENABLED", "").strip().lower() in _TRUTHY_ENV_VALUES
        )
        chat_id: int | None = None
        with suppress(ValueError):
            parsed = int(os.environ.get("TELEGRAM_ALLOWED_CHAT_ID", "").strip())
            chat_id = parsed if parsed != 0 else None

        timeout_seconds = DEFAULT_TELEGRAM_TIMEOUT_SECONDS
        with suppress(ValueError):
            parsed_timeout = int(os.environ.get("TELEGRAM_TIMEOUT_SECONDS", "").strip())
            if parsed_timeout > 0:
                timeout_seconds = parsed_timeout

        return cls(
            enabled=enabled,
            bot_token=os.environ.get("TELEGRAM_BOT_TOKEN"),
            chat_id=chat_id,
            app_env=os.environ.get("APP_ENV", "development").strip() or "development",
            base_url=os.environ.get("TELEGRAM_API_BASE_URL", DEFAULT_TELEGRAM_API_BASE_URL).strip()
            or DEFAULT_TELEGRAM_API_BASE_URL,
            timeout_seconds=timeout_seconds,
            cooldown_seconds=cooldown_seconds,
        )

    @property
    def is_configured(self) -> bool:
        """Return True when alerting is enabled and a delivery target is available."""
        return self._enabled and (
            self._sender is not None or (bool(self._bot_token) and self._chat_id is not None)
        )

    def _reserve_slot(self, signature: str) -> bool:
        """Return True and record timestamp when `signature` is outside its cooldown window."""
        if self._cooldown_seconds == 0.0:
            return True

        now = self._clock()
        with self._lock:
            expired = [
                key
                for key, sent_at in self._last_sent_at.items()
                if now - sent_at >= self._cooldown_seconds
            ]
            for key in expired:
                del self._last_sent_at[key]
            if signature in self._last_sent_at:
                return False
            if len(self._last_sent_at) >= self._max_keys:
                del self._last_sent_at[min(self._last_sent_at, key=self._last_sent_at.__getitem__)]
            self._last_sent_at[signature] = now
            return True

    def notify(self, *, signature: str, text: str) -> bool:
        """Send an alert if configured and outside cooldown; never raises to callers."""
        if not self.is_configured or not self._reserve_slot(signature):
            return False

        safe_text = text[:MAX_ALERT_TEXT_LENGTH]
        if self._bot_token:
            safe_text = safe_text.replace(self._bot_token, "[REDACTED]")

        try:
            if self._sender is not None:
                self._sender(safe_text)
            elif self._bot_token is not None and self._chat_id is not None:
                _post_telegram_message(
                    bot_token=self._bot_token,
                    chat_id=self._chat_id,
                    text=safe_text,
                    base_url=self._base_url,
                    timeout_seconds=self._timeout_seconds,
                )
            else:
                return False
        except HTTPError as exc:
            logger.warning("Failed to deliver Telegram alert (HTTP %s).", exc.code)
            return False
        except (URLError, OSError, ValueError, RuntimeError) as exc:
            logger.warning("Failed to deliver Telegram alert (%s).", type(exc).__name__)
            return False
        return True

    def notify_unhandled_5xx(self, *, method: str, path: str, exception_type: str) -> bool:
        """Send a secret-free alert for an unhandled API 500 error."""
        clean_method = method.upper().strip() or "UNKNOWN"
        clean_path = path.split("?", 1)[0].strip() or "/"
        clean_exc = exception_type.strip() or "Exception"
        timestamp_art = now_art().strftime("%Y-%m-%d %H:%M:%S ART")
        return self.notify(
            signature=f"http_5xx:{clean_method}:{clean_path}:{clean_exc}",
            text=(
                f"[el-chanchito · {self._app_env}] Error 500 en la API\n"
                f"Ruta: {clean_method} {clean_path}\n"
                f"Excepción: {clean_exc}\n"
                f"Hora: {timestamp_art}"
            ),
        )

    def notify_backup_failure(
        self,
        *,
        stage: str,
        reason: str,
        target_label: str | None = None,
    ) -> bool:
        """Send a sanitized alert when a PostgreSQL backup fails."""
        secrets = (self._bot_token,) if self._bot_token else ()
        safe_reason = sanitize_alert_detail(reason, secrets_to_scrub=secrets)
        safe_target = (
            sanitize_alert_detail(target_label, secrets_to_scrub=secrets)
            if target_label
            else "no determinado"
        )
        timestamp_art = now_art().strftime("%Y-%m-%d %H:%M:%S ART")
        return self.notify(
            signature=f"backup_failure:{stage}",
            text=(
                f"[el-chanchito · {self._app_env}] Backup fallido\n"
                f"Etapa: {stage}\n"
                f"Destino: {safe_target}\n"
                f"Detalle: {safe_reason}\n"
                f"Hora: {timestamp_art}"
            ),
        )


# Tie cached notifier to the current `Settings` object so `get_settings.cache_clear()` resets it.
_cached_alert_service: tuple[Settings, TelegramAlertService] | None = None
_cache_lock = Lock()


def get_alert_service() -> TelegramAlertService:
    """Return the singleton `TelegramAlertService` synchronized with `get_settings()`."""
    global _cached_alert_service
    settings = get_settings()
    with _cache_lock:
        if _cached_alert_service is None or _cached_alert_service[0] is not settings:
            _cached_alert_service = (settings, TelegramAlertService.from_settings(settings))
        return _cached_alert_service[1]
