"""Smoke check: connect as the application role and verify least privilege.

Usage:
    uv run python scripts/check_db.py

Exit code 0 when every check passes, 1 otherwise.
"""

import sys

from psycopg.errors import InsufficientPrivilege
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ProgrammingError

from core.clock import TIMEZONE_NAME
from core.config import get_settings
from core.db import OPERATIONAL_SCHEMA, create_db_engine

ROLE_QUERY = text(
    """
    SELECT current_user                    AS user_name,
           r.rolsuper                      AS is_superuser,
           r.rolcreatedb                   AS can_create_db,
           r.rolcreaterole                 AS can_create_role,
           current_setting('server_version') AS server_version,
           current_setting('TimeZone')     AS session_timezone
    FROM pg_roles AS r
    WHERE r.rolname = current_user
    """
)
# Probe DDL inside a transaction that is always rolled back: nothing is left behind.
DDL_PROBE = text(f"CREATE TABLE {OPERATIONAL_SCHEMA}.ddl_probe (id integer)")


def _report(ok: bool, message: str) -> bool:
    print(f"  {message}")
    return ok


def main() -> int:
    """Run every check and return the process exit code."""
    url = get_settings().database_url.get_secret_value()
    print(f"Conectando a {make_url(url).render_as_string(hide_password=True)}")

    engine = create_db_engine(url)
    results: list[bool] = []
    with engine.connect() as connection:
        row = connection.execute(ROLE_QUERY).one()
        print(f"  PostgreSQL {row.server_version}")
        results += [
            _report(row.user_name != "postgres", f"usuario conectado: {row.user_name}"),
            _report(not row.is_superuser, "no es superusuario"),
            _report(not row.can_create_db, "no puede crear bases"),
            _report(not row.can_create_role, "no puede crear roles"),
            _report(
                row.session_timezone == TIMEZONE_NAME, f"zona horaria: {row.session_timezone}"
            ),
        ]
        try:
            connection.execute(DDL_PROBE)
            results.append(_report(False, "PUDO crear una tabla (no debería)"))
        except ProgrammingError as error:
            if not isinstance(error.orig, InsufficientPrivilege):
                raise
            results.append(_report(True, "crear tablas: permiso denegado (correcto)"))
        finally:
            connection.rollback()
    engine.dispose()

    passed = all(results)
    print("Resultado:", "OK" if passed else "FALLÓ")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())

