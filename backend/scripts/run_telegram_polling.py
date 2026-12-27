"""Local long-polling runner for the Telegram bot (no public HTTPS webhook required).

Usage (from `backend/`):
    uv run python scripts/run_telegram_polling.py
    uv run python scripts/run_telegram_polling.py --drop-pending
"""

from __future__ import annotations

import argparse
import sys
import time
from collections.abc import Sequence
from pathlib import Path

BACKEND_SRC = Path(__file__).resolve().parents[1] / "src"
if str(BACKEND_SRC) not in sys.path:
    sys.path.insert(0, str(BACKEND_SRC))

from pydantic import ValidationError  # noqa: E402
from sqlalchemy.exc import SQLAlchemyError  # noqa: E402

from core.config import get_settings  # noqa: E402
from core.db import get_session_factory  # noqa: E402
from modules.telegram.client import TelegramApiError, TelegramBotClient  # noqa: E402
from modules.telegram.schemas import TelegramUpdate  # noqa: E402
from modules.telegram.service import process_update  # noqa: E402

DEFAULT_POLL_TIMEOUT_SECONDS = 25
RETRY_BACKOFF_SECONDS = 3


def build_parser() -> argparse.ArgumentParser:
    """Build CLI options for local Telegram long-polling."""
    parser = argparse.ArgumentParser(
        prog="run_telegram_polling.py",
        description="Run the el-chanchito Telegram bot locally via getUpdates long-polling.",
    )
    parser.add_argument(
        "--poll-timeout",
        type=int,
        default=DEFAULT_POLL_TIMEOUT_SECONDS,
        help=f"Long-polling timeout in seconds (default: {DEFAULT_POLL_TIMEOUT_SECONDS}).",
    )
    parser.add_argument(
        "--drop-pending",
        action="store_true",
        help="Discard queued Telegram updates accumulated while the bot was offline.",
    )
    return parser


def run_polling(argv: Sequence[str] | None = None) -> int:
    """Connect to Telegram Bot API via `getUpdates` and dispatch updates through `service.py`."""
    args = build_parser().parse_args(argv)
    if args.poll_timeout <= 0:
        print("[FAIL] --poll-timeout must be strictly positive.", file=sys.stderr)
        return 1

    settings = get_settings()
    if settings.telegram_bot_token is None or settings.telegram_allowed_chat_id is None:
        print(
            "[FAIL] Configure TELEGRAM_BOT_TOKEN and TELEGRAM_ALLOWED_CHAT_ID in .env "
            "(see .env.example and docs/implementacion-y-uso.md).",
            file=sys.stderr,
        )
        return 1

    client = TelegramBotClient(
        bot_token=settings.telegram_bot_token,
        base_url=settings.telegram_api_base_url,
        timeout_seconds=settings.telegram_timeout_seconds,
    )
    allowed_chat_id = settings.telegram_allowed_chat_id
    session_factory = get_session_factory()

    # Telegram rejects `getUpdates` with HTTP 409 if a webhook is still registered.
    client.delete_webhook(drop_pending_updates=args.drop_pending)
    print(
        f"[OK] Telegram long-polling started (allowed_chat_id={allowed_chat_id}, "
        f"poll_timeout={args.poll_timeout}s). Press Ctrl+C to stop."
    )

    next_offset: int | None = None
    while True:
        try:
            raw_updates = client.get_updates(offset=next_offset, timeout=args.poll_timeout)
        except TelegramApiError as exc:
            print(f"[WARN] {exc} Retrying in {RETRY_BACKOFF_SECONDS}s...", file=sys.stderr)
            time.sleep(RETRY_BACKOFF_SECONDS)
            continue

        for raw_update in raw_updates:
            try:
                update = TelegramUpdate.model_validate(raw_update)
            except ValidationError as exc:
                raw_id = raw_update.get("update_id")
                if isinstance(raw_id, int) and not isinstance(raw_id, bool):
                    # Advance offset past malformed updates so Telegram cannot loop them forever.
                    next_offset = max(next_offset or 0, raw_id + 1)
                print(f"[WARN] Skipping malformed update: {exc}", file=sys.stderr)
                continue

            try:
                with session_factory() as session:
                    action = process_update(
                        session,
                        update=update,
                        allowed_chat_id=allowed_chat_id,
                        client=client,
                    )
            except SQLAlchemyError as exc:
                # Keep `next_offset` unadvanced and break batch so transient DB outages retry.
                print(
                    f"[WARN] Database error on update_id={update.update_id}: {exc} "
                    f"Retrying in {RETRY_BACKOFF_SECONDS}s...",
                    file=sys.stderr,
                )
                time.sleep(RETRY_BACKOFF_SECONDS)
                break

            next_offset = update.update_id + 1
            print(f"[OK] update_id={update.update_id} action={action}")


def main(argv: Sequence[str] | None = None) -> int:
    """Entrypoint handling graceful Ctrl+C shutdown and configuration errors."""
    try:
        return run_polling(argv)
    except (TelegramApiError, ValueError) as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nStopped Telegram polling.")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
