"""SQLAlchemy ORM model for investment operations (`negocio.inversiones`)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Literal

from sqlalchemy import CheckConstraint, Date, Index, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from core.db import Base
from core.money import (
    EXCHANGE_RATE_PRECISION,
    EXCHANGE_RATE_SCALE,
    MONEY_PRECISION,
    MONEY_SCALE,
)

INVESTMENT_TYPE_MAX_LENGTH = 16

InvestmentType = Literal["compra_usd", "venta_usd", "otro"]
VALID_INVESTMENT_TYPES: tuple[InvestmentType, ...] = ("compra_usd", "venta_usd", "otro")


class Investment(Base):
    """Investment operation (`negocio.inversiones`) recording ARS, USD, and applied rate."""

    __tablename__ = "inversiones"
    __table_args__ = (
        CheckConstraint("tipo IN ('compra_usd', 'venta_usd', 'otro')", name="valid_tipo"),
        CheckConstraint("monto_ars > 0", name="monto_ars_positive"),
        CheckConstraint("monto_usd > 0", name="monto_usd_positive"),
        CheckConstraint("cotizacion > 0", name="cotizacion_positive"),
        Index("ix_inversiones_fecha", "fecha"),
    )

    id_inversion: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    fecha: Mapped[date] = mapped_column(Date, nullable=False)
    tipo: Mapped[str] = mapped_column(String(INVESTMENT_TYPE_MAX_LENGTH), nullable=False)
    monto_ars: Mapped[Decimal] = mapped_column(
        Numeric(MONEY_PRECISION, MONEY_SCALE),
        nullable=False,
    )
    monto_usd: Mapped[Decimal] = mapped_column(
        Numeric(MONEY_PRECISION, MONEY_SCALE),
        nullable=False,
    )
    cotizacion: Mapped[Decimal] = mapped_column(
        Numeric(EXCHANGE_RATE_PRECISION, EXCHANGE_RATE_SCALE),
        nullable=False,
    )
