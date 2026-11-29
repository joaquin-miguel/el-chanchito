"""Repository for key/value user preferences in ``negocio.configuracion``."""

from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from repositories.models import Setting


def get_many(session: Session, keys: Sequence[str]) -> dict[str, str]:
    """Fetch existing ``(clave, valor)`` pairs for ``keys``."""
    statement = select(Setting.key, Setting.value).where(Setting.key.in_(keys))
    return dict(session.execute(statement).tuples().all())


def upsert_many(session: Session, entries: Sequence[tuple[str, str, str]]) -> None:
    """Idempotently insert or update ``(key, value, description)`` rows via PostgreSQL UPSERT."""
    if not entries:
        return
    rows = [
        {"clave": key, "valor": value, "descripcion": description}
        for key, value, description in entries
    ]
    statement = pg_insert(Setting).values(rows)
    statement = statement.on_conflict_do_update(
        index_elements=[Setting.key],
        set_={
            "valor": statement.excluded.valor,
            "descripcion": statement.excluded.descripcion,
            "actualizado_en": func.now(),
        },
    )
    session.execute(statement)
    session.flush()
