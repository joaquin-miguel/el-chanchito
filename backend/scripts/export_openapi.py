"""Export the FastAPI OpenAPI schema JSON without starting Uvicorn or PostgreSQL.

Usage (from `backend/`):
    uv run python scripts/export_openapi.py --output /tmp/openapi.json
    uv run python scripts/export_openapi.py  # writes JSON to stdout
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

BACKEND_SRC = Path(__file__).resolve().parents[1] / "src"

# Synthetic overrides isolate OpenAPI export from any local `.env` or shell credentials;
# no database connection or external HTTP call is ever made.
OFFLINE_ENV_OVERRIDES: dict[str, str] = {
    "APP_ENV": "development",
    "DATABASE_URL": "postgresql+psycopg://openapi:openapi@127.0.0.1:5432/openapi",
    "JWT_SECRET_KEY": "openapi-export-synthetic-secret-key-min-32-chars",
    "COOKIE_SECURE": "false",
    "DEMO_LOGIN_BANNER_ENABLED": "false",
    "DEMO_LOGIN_USERNAME": "",
    "DEMO_LOGIN_PASSWORD": "",
    "TELEGRAM_ALERTS_ENABLED": "false",
    "TELEGRAM_BOT_TOKEN": "",
    "TELEGRAM_WEBHOOK_SECRET": "",
    "TELEGRAM_ALLOWED_CHAT_ID": "",
    "DOLARAPI_BASE_URL": "https://dolarapi.com/v1",
    "TELEGRAM_API_BASE_URL": "https://api.telegram.org",
}


def _apply_offline_env() -> None:
    """Force synthetic env vars so Settings validation never reads real local credentials."""
    for key, value in OFFLINE_ENV_OVERRIDES.items():
        os.environ[key] = value


def build_openapi_schema() -> dict[str, Any]:
    """Instantiate the FastAPI app in memory and return its OpenAPI 3.1 schema dict."""
    _apply_offline_env()
    if str(BACKEND_SRC) not in sys.path:
        sys.path.insert(0, str(BACKEND_SRC))

    from core.config import get_settings

    get_settings.cache_clear()
    from main import app

    return app.openapi()


def _parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Export FastAPI OpenAPI JSON without running a server or database."
    )
    parser.add_argument(
        "--output",
        "-o",
        type=Path,
        default=None,
        help="Destination JSON file path. Writes to stdout when omitted.",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(argv)
    schema = build_openapi_schema()
    serialized = json.dumps(schema, indent=2, ensure_ascii=False) + "\n"

    output_path: Path | None = args.output
    if output_path is not None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(serialized, encoding="utf-8")
        print(f"[OK] Exported OpenAPI schema to {output_path}")
    else:
        sys.stdout.write(serialized)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
