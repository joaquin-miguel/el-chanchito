"""Verify PostgreSQL bootstrap and least-privilege role separation for el-chanchito.

Checks performed:
1. Owner connection (`MIGRATIONS_DATABASE_URL`):
   - Reports PostgreSQL version and active session timezone.
   - Confirms `btree_gist` extension and `negocio` schema exist.
   - Creates an ephemeral probe table in `negocio` (and always drops it in `finally`).
2. App connection (`DATABASE_URL`, least-privilege role):
   - Confirms DML works on newly created tables (`INSERT`, `SELECT`, `UPDATE`, `DELETE`),
     proving `ALTER DEFAULT PRIVILEGES` and sequence `USAGE` work for future Alembic tables.
   - Confirms DDL (`CREATE TABLE`) is rejected with `InsufficientPrivilege` in both `negocio`
     and `public`.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from psycopg import errors, sql
from psycopg.rows import TupleRow

REPO_ROOT = Path(__file__).resolve().parents[2]
ENV_FILE = REPO_ROOT / ".env"

EXPECTED_SCHEMA = "negocio"
REQUIRED_EXTENSION = "btree_gist"
EXPECTED_TIMEZONE = "America/Argentina/Buenos_Aires"
PROBE_TABLE = (EXPECTED_SCHEMA, "_check_db_probe")
FORBIDDEN_TABLES: tuple[tuple[str, str], ...] = (
    (EXPECTED_SCHEMA, "_check_db_forbidden"),
    ("public", "_check_db_forbidden"),
)

SQLALCHEMY_PSYCOPG_PREFIX = "postgresql+psycopg://"
LIBPQ_PREFIX = "postgresql://"


class DatabaseCheckError(RuntimeError):
    """Raised when a required PostgreSQL security or bootstrap invariant fails."""


def load_env_url(env_var: str) -> str:
    """Read a required database URL from the environment."""
    value = os.environ.get(env_var, "").strip()
    if not value:
        raise DatabaseCheckError(
            f"Missing environment variable '{env_var}'. Copy .env.example to .env and configure it."
        )
    return value


def to_psycopg_dsn(database_url: str) -> str:
    """Convert a SQLAlchemy psycopg URL into a standard libpq DSN for psycopg.connect()."""
    if database_url.startswith(SQLALCHEMY_PSYCOPG_PREFIX):
        return LIBPQ_PREFIX + database_url.removeprefix(SQLALCHEMY_PSYCOPG_PREFIX)
    return database_url


def verify_server_baseline(owner_conn: psycopg.Connection[TupleRow]) -> None:
    """Validate PostgreSQL metadata, required extension, and business schema."""
    row = owner_conn.execute(
        "SELECT current_setting('server_version'), current_setting('TimeZone'), current_user"
    ).fetchone()
    if row is None:
        raise DatabaseCheckError("Unable to read PostgreSQL server metadata.")

    server_version, session_tz, owner_user = str(row[0]), str(row[1]), str(row[2])
    print(f"[OK] Connected as owner '{owner_user}' to PostgreSQL {server_version}")

    if session_tz == EXPECTED_TIMEZONE:
        print(f"[OK] Server session timezone is '{session_tz}'")
    else:
        # Cloud hosts (e.g. Neon) often default to UTC; T0.3 enforces ART explicitly in the app.
        print(
            f"[WARN] Server session timezone is '{session_tz}' "
            f"(expected '{EXPECTED_TIMEZONE}' on local Docker; app layer enforces ART explicitly)"
        )

    ext_exists = owner_conn.execute(
        "SELECT 1 FROM pg_extension WHERE extname = %s",
        (REQUIRED_EXTENSION,),
    ).fetchone()
    if ext_exists is None:
        raise DatabaseCheckError(
            f"Extension '{REQUIRED_EXTENSION}' is missing. Run backend/scripts/bootstrap_pg.sql."
        )
    print(f"[OK] Extension '{REQUIRED_EXTENSION}' is installed")

    schema_exists = owner_conn.execute(
        "SELECT 1 FROM information_schema.schemata WHERE schema_name = %s",
        (EXPECTED_SCHEMA,),
    ).fetchone()
    if schema_exists is None:
        raise DatabaseCheckError(
            f"Schema '{EXPECTED_SCHEMA}' does not exist. Run backend/scripts/bootstrap_pg.sql."
        )
    print(f"[OK] Schema '{EXPECTED_SCHEMA}' exists")


def verify_app_dml(app_conn: psycopg.Connection[TupleRow]) -> None:
    """Confirm the app role can perform full DML (INSERT/SELECT/UPDATE/DELETE) on `negocio`."""
    probe_id = sql.Identifier(*PROBE_TABLE)

    inserted = app_conn.execute(
        sql.SQL("INSERT INTO {} (label) VALUES (%s) RETURNING id").format(probe_id),
        ("probe-insert",),
    ).fetchone()
    if inserted is None:
        raise DatabaseCheckError("App role INSERT did not return a row ID.")
    row_id = int(inserted[0])

    fetched = app_conn.execute(
        sql.SQL("SELECT label FROM {} WHERE id = %s").format(probe_id),
        (row_id,),
    ).fetchone()
    if fetched is None or str(fetched[0]) != "probe-insert":
        raise DatabaseCheckError("App role SELECT failed to read back inserted probe row.")

    app_conn.execute(
        sql.SQL("UPDATE {} SET label = %s WHERE id = %s").format(probe_id),
        ("probe-updated", row_id),
    )
    app_conn.execute(
        sql.SQL("DELETE FROM {} WHERE id = %s").format(probe_id),
        (row_id,),
    )
    app_conn.commit()
    print("[OK] App role can INSERT, SELECT, UPDATE, and DELETE on new tables in 'negocio'")


def verify_app_ddl_rejected(app_conn: psycopg.Connection[TupleRow]) -> None:
    """Confirm the app role cannot execute DDL (`CREATE TABLE`) in `negocio` or `public`."""
    for schema_name, table_name in FORBIDDEN_TABLES:
        target = sql.Identifier(schema_name, table_name)
        try:
            app_conn.execute(sql.SQL("CREATE TABLE {} (id INT)").format(target))
        except errors.InsufficientPrivilege:
            # Failed statements abort the active transaction; roll back before the next check.
            app_conn.rollback()
            print(
                f"[OK] App role rejected on CREATE TABLE in '{schema_name}' (InsufficientPrivilege)"
            )
            continue

        # Clean up if the security check unexpectedly succeeded so we leave no stray table behind.
        app_conn.rollback()
        raise DatabaseCheckError(
            f"SECURITY FAILURE: app role was able to CREATE TABLE in '{schema_name}'."
        )


def run_checks() -> None:
    """Orchestrate owner baseline checks, least-privilege verification, and cleanup."""
    load_dotenv(ENV_FILE, override=False)

    owner_dsn = to_psycopg_dsn(load_env_url("MIGRATIONS_DATABASE_URL"))
    app_dsn = to_psycopg_dsn(load_env_url("DATABASE_URL"))
    probe_id = sql.Identifier(*PROBE_TABLE)

    with psycopg.connect(owner_dsn) as owner_conn:
        verify_server_baseline(owner_conn)

        # Using SERIAL intentionally tests sequence USAGE grants alongside table DML grants.
        owner_conn.execute(
            sql.SQL(
                "CREATE TABLE IF NOT EXISTS {} (id SERIAL PRIMARY KEY, label TEXT NOT NULL)"
            ).format(probe_id)
        )
        owner_conn.commit()

        try:
            with psycopg.connect(app_dsn) as app_conn:
                app_user_row = app_conn.execute("SELECT current_user").fetchone()
                app_user = str(app_user_row[0]) if app_user_row else "unknown"
                print(f"[OK] Connected as app role '{app_user}'")

                verify_app_dml(app_conn)
                verify_app_ddl_rejected(app_conn)
        finally:
            owner_conn.execute(sql.SQL("DROP TABLE IF EXISTS {}").format(probe_id))
            owner_conn.commit()


def main() -> int:
    """CLI entrypoint returning process exit status."""
    try:
        run_checks()
    except (DatabaseCheckError, psycopg.Error) as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return 1

    print("\nAll PostgreSQL bootstrap and least-privilege checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
