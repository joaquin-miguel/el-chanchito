"""SQLAlchemy data-access queries for `negocio.configuracion`."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from modules.settings.models import Setting


def get_settings_by_keys(session: Session, *, claves: Sequence[str]) -> dict[str, Setting]:
    """Fetch multiple preference rows in one query, keyed by `clave`."""
    if not claves:
        return {}
    rows = session.scalars(select(Setting).where(Setting.clave.in_(claves))).all()
    return {row.clave: row for row in rows}


def upsert_setting(session: Session, *, clave: str, valor: str, updated_at: datetime) -> Setting:
    """Atomically insert or update a preference key in `negocio.configuracion`."""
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
