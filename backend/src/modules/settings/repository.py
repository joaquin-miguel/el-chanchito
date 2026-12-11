"""SQLAlchemy data-access queries for `negocio.configuracion`."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from modules.settings.models import Setting


def get_setting_by_key(session: Session, *, clave: str) -> Setting | None:
    """Return the preference row for `clave`, or None if absent."""
    stmt = select(Setting).where(Setting.clave == clave)
    return session.scalar(stmt)


def upsert_setting(
    session: Session,
    *,
    clave: str,
    valor: str,
    updated_at: datetime,
) -> Setting:
    """Atomically insert or update a single preference key in `negocio.configuracion`."""
    stmt = (
        pg_insert(Setting)
        .values(clave=clave, valor=valor, updated_at=updated_at)
        .on_conflict_do_update(
            index_elements=[Setting.clave],
            set_={"valor": valor, "updated_at": updated_at},
        )
        .returning(Setting)
    )
    row = session.scalars(stmt, execution_options={"populate_existing": True}).one()
    session.flush()
    return row
