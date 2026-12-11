"""SQLAlchemy data-access queries for `negocio.cotizaciones`."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from modules.rates.models import DollarRateType, ExchangeRate, RateCurrency


def upsert_daily_rate(
    session: Session,
    *,
    fecha: date,
    moneda: RateCurrency,
    tipo: DollarRateType,
    compra: Decimal | None,
    venta: Decimal,
    fuente: str,
    actualizado_en: datetime,
) -> ExchangeRate:
    """Atomically insert or refresh the unique daily snapshot for `(fecha, moneda, tipo)`."""
    stmt = (
        pg_insert(ExchangeRate)
        .values(
            fecha=fecha,
            moneda=moneda,
            tipo=tipo,
            compra=compra,
            venta=venta,
            fuente=fuente,
            actualizado_en=actualizado_en,
        )
        .on_conflict_do_update(
            index_elements=[ExchangeRate.fecha, ExchangeRate.moneda, ExchangeRate.tipo],
            set_={
                "compra": compra,
                "venta": venta,
                "fuente": fuente,
                "actualizado_en": actualizado_en,
            },
        )
        .returning(ExchangeRate)
    )
    row = session.scalars(stmt, execution_options={"populate_existing": True}).one()
    session.flush()
    return row


def get_latest_rate(
    session: Session,
    *,
    moneda: RateCurrency,
    tipo: DollarRateType,
) -> ExchangeRate | None:
    """Return the most recent saved snapshot for `(moneda, tipo)` to serve as DB fallback."""
    stmt = (
        select(ExchangeRate)
        .where(ExchangeRate.moneda == moneda, ExchangeRate.tipo == tipo)
        .order_by(ExchangeRate.fecha.desc(), ExchangeRate.id_cotizacion.desc())
        .limit(1)
    )
    return session.scalar(stmt)
