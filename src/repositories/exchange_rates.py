"""Repository for daily exchange-rate snapshots in ``negocio.cotizaciones``."""

from collections.abc import Sequence
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from repositories.models import ExchangeRate


def upsert_daily_snapshots(
    session: Session,
    entries: Sequence[tuple[date, str, str, Decimal | None, Decimal, str, datetime]],
) -> None:
    """Idempotently store one snapshot per ``(fecha, moneda, tipo)`` via PostgreSQL UPSERT."""
    if not entries:
        return
    rows = [
        {
            "fecha": quoted_on,
            "moneda": currency,
            "tipo": kind,
            "compra": buy,
            "venta": sell,
            "fuente": source,
            "actualizado_en": updated_at,
        }
        for quoted_on, currency, kind, buy, sell, source, updated_at in entries
    ]
    statement = pg_insert(ExchangeRate).values(rows)
    statement = statement.on_conflict_do_update(
        constraint="uq_cotizaciones_fecha_moneda_tipo",
        set_={
            "compra": statement.excluded.compra,
            "venta": statement.excluded.venta,
            "fuente": statement.excluded.fuente,
            "actualizado_en": func.now(),
        },
    )
    session.execute(statement)
    session.flush()


def list_latest(session: Session) -> list[ExchangeRate]:
    """Return the most recent saved quote for every ``(moneda, tipo)`` pair."""
    statement = (
        select(ExchangeRate)
        .distinct(ExchangeRate.currency, ExchangeRate.kind)
        .order_by(
            ExchangeRate.currency,
            ExchangeRate.kind,
            ExchangeRate.quoted_on.desc(),
            ExchangeRate.updated_at.desc(),
        )
    )
    return list(session.scalars(statement))
