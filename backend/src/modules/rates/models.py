"""SQLAlchemy ORM model for daily exchange-rate snapshots (`negocio.cotizaciones`)."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from core.clock import now_art
from core.db import Base
from core.money import EXCHANGE_RATE_PRECISION, EXCHANGE_RATE_SCALE

CURRENCY_MAX_LENGTH = 3
RATE_TYPE_MAX_LENGTH = 20
SOURCE_MAX_LENGTH = 30

RateCurrency = Literal["USD"]
DollarRateType = Literal["mep", "oficial"]
RateSource = Literal["dolarapi", "cache", "db_fallback"]

DEFAULT_RATE_CURRENCY: RateCurrency = "USD"
VALID_DOLLAR_RATE_TYPES: tuple[DollarRateType, ...] = ("mep", "oficial")
DOLARAPI_PROVIDER_NAME = "dolarapi"


class ExchangeRate(Base):
    """Unique daily snapshot per `(fecha, moneda, tipo)` used as history and DolarAPI fallback."""

    __tablename__ = "cotizaciones"
    __table_args__ = (
        CheckConstraint("moneda IN ('USD')", name="valid_moneda"),
        CheckConstraint("tipo IN ('mep', 'oficial')", name="valid_tipo"),
        CheckConstraint("compra IS NULL OR compra > 0", name="compra_positive"),
        CheckConstraint("venta > 0", name="venta_positive"),
        CheckConstraint("btrim(fuente) <> ''", name="fuente_not_blank"),
        UniqueConstraint("fecha", "moneda", "tipo"),
        Index("ix_cotizaciones_moneda_tipo_fecha", "moneda", "tipo", "fecha"),
    )

    id_cotizacion: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    fecha: Mapped[date] = mapped_column(Date, nullable=False)
    moneda: Mapped[str] = mapped_column(String(CURRENCY_MAX_LENGTH), nullable=False)
    tipo: Mapped[str] = mapped_column(String(RATE_TYPE_MAX_LENGTH), nullable=False)
    compra: Mapped[Decimal | None] = mapped_column(
        Numeric(EXCHANGE_RATE_PRECISION, EXCHANGE_RATE_SCALE),
        nullable=True,
        default=None,
    )
    venta: Mapped[Decimal] = mapped_column(
        Numeric(EXCHANGE_RATE_PRECISION, EXCHANGE_RATE_SCALE),
        nullable=False,
    )
    fuente: Mapped[str] = mapped_column(
        String(SOURCE_MAX_LENGTH),
        nullable=False,
        default=DOLARAPI_PROVIDER_NAME,
        server_default=text(f"'{DOLARAPI_PROVIDER_NAME}'"),
    )
    actualizado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=now_art,
        server_default=func.now(),
    )
