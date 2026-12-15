"""CI helper for PostgreSQL bootstrap and post-migration least-privilege smoke checks.

Subcommands (run from `backend/`):
- `bootstrap` (owner role via `MIGRATIONS_DATABASE_URL`):
  Configures the database default timezone and executes `scripts/bootstrap_pg.sql`
  using `chanchito.app_user` / `chanchito.app_password` session settings.
- `smoke-check` (app role via `DATABASE_URL`, with `MIGRATIONS_DATABASE_URL` unset):
  Verifies `GET /health` responds `200 {"status": "ok", "database": "ok"}` and confirms
  `chanchito_app` can query the migrated `negocio.categorias` seed and the
  `security_invoker` analytics view `negocio.v_cuotas_mensuales`.
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Sequence
from pathlib import Path

import psycopg
from psycopg import sql
from sqlalchemy.exc import SQLAlchemyError

BACKEND_DIR = Path(__file__).resolve().parents[1]
BACKEND_SRC = BACKEND_DIR / "src"
BOOTSTRAP_SQL_PATH = Path(__file__).resolve().parent / "bootstrap_pg.sql"

SQLALCHEMY_PSYCOPG_PREFIX = "postgresql+psycopg://"
LIBPQ_PREFIX = "postgresql://"
DEFAULT_TIMEZONE = "America/Argentina/Buenos_Aires"
EXPECTED_INITIAL_CATEGORIES = 10


class CiDatabaseError(RuntimeError):
    """Raised when a CI PostgreSQL bootstrap or post-migration invariant fails."""


def _require_env(name: str) -> str:
    """Read a non-empty required environment variable."""
    value = os.environ.get(name, "").strip()
    if not value:
        raise CiDatabaseError(f"Missing required environment variable '{name}'.")
    return value


def _to_psycopg_dsn(database_url: str) -> str:
    """Convert a SQLAlchemy psycopg URL into a libpq DSN for `psycopg.connect()`."""
    if database_url.startswith(SQLALCHEMY_PSYCOPG_PREFIX):
        return LIBPQ_PREFIX + database_url.removeprefix(SQLALCHEMY_PSYCOPG_PREFIX)
    return database_url


def run_bootstrap() -> None:
    """Initialize timezone, extension, `negocio` schema, and least-privilege grants."""
    owner_dsn = _to_psycopg_dsn(_require_env("MIGRATIONS_DATABASE_URL"))
    app_user = _require_env("APP_DB_USER")
    app_password = _require_env("APP_DB_PASSWORD")
    timezone_name = os.environ.get("TZ", DEFAULT_TIMEZONE).strip() or DEFAULT_TIMEZONE
    bootstrap_sql = BOOTSTRAP_SQL_PATH.read_text(encoding="utf-8")

    # `autocommit=True` allows ALTER DATABASE; `set_config(..., false)` persists across the
    # session, and `prepare=False` sends the multi-statement SQL via simple query protocol.
    with psycopg.connect(owner_dsn, autocommit=True) as conn:
        db_row = conn.execute("SELECT current_database()").fetchone()
        if db_row is None:
            raise CiDatabaseError("Unable to determine current PostgreSQL database name.")
        db_name = str(db_row[0])

        conn.execute(
            sql.SQL("ALTER DATABASE {} SET timezone TO {}").format(
                sql.Identifier(db_name),
                sql.Literal(timezone_name),
            )
        )
        conn.execute("SELECT set_config('chanchito.app_user', %s, false)", (app_user,))
        conn.execute("SELECT set_config('chanchito.app_password', %s, false)", (app_password,))
        conn.execute(bootstrap_sql, prepare=False)

    print(
        f"[OK] Bootstrapped database '{db_name}' "
        f"(timezone='{timezone_name}', app_user='{app_user}')"
    )


def run_smoke_check() -> None:
    """Verify migrated tables, `security_invoker` views, and `/health` using only the app role."""
    if str(BACKEND_SRC) not in sys.path:
        sys.path.insert(0, str(BACKEND_SRC))

    from fastapi.testclient import TestClient
    from sqlalchemy import text

    from core.config import get_settings
    from core.db import get_engine, get_session_factory
    from main import create_app

    get_settings.cache_clear()
    settings = get_settings()
    if settings.migrations_database_url is not None:
        raise CiDatabaseError(
            "smoke-check must run without MIGRATIONS_DATABASE_URL to enforce least privilege."
        )

    try:
        with TestClient(create_app()) as client:
            response = client.get("/health")
        if response.status_code != 200 or response.json() != {"status": "ok", "database": "ok"}:
            raise CiDatabaseError(
                f"Unexpected /health response: {response.status_code} {response.text}"
            )
        print(
            "[OK] GET /health returned 200 {'status': 'ok', 'database': 'ok'} "
            "as least-privilege role"
        )

        session_factory = get_session_factory()
        with session_factory() as session:
            categories_count = int(
                session.execute(text("SELECT COUNT(*) FROM negocio.categorias")).scalar_one()
            )
            installments_view_count = int(
                session.execute(
                    text("SELECT COUNT(*) FROM negocio.v_cuotas_mensuales")
                ).scalar_one()
            )
    finally:
        get_engine().dispose()

    if categories_count != EXPECTED_INITIAL_CATEGORIES:
        raise CiDatabaseError(
            f"Expected {EXPECTED_INITIAL_CATEGORIES} seeded categories, found {categories_count}."
        )
    print(f"[OK] App role read {categories_count} seeded rows from negocio.categorias")
    print(
        f"[OK] App role queried negocio.v_cuotas_mensuales ({installments_view_count} rows, "
        "security_invoker=true)"
    )


def build_parser() -> argparse.ArgumentParser:
    """Build the CLI parser for CI PostgreSQL subcommands."""
    parser = argparse.ArgumentParser(
        prog="ci_db.py",
        description="CI PostgreSQL bootstrap and post-migration least-privilege smoke checks.",
    )
    parser.add_argument(
        "command",
        choices=("bootstrap", "smoke-check"),
        help="Action to execute against the CI PostgreSQL service.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint returning process exit status."""
    args = build_parser().parse_args(argv)
    try:
        if args.command == "bootstrap":
            run_bootstrap()
        else:
            run_smoke_check()
    except (CiDatabaseError, psycopg.Error, SQLAlchemyError) as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
