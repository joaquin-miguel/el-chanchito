"""SQLAlchemy ORM models for personal incomes (`ingresos`) and variable expenses."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Literal

from sqlalchemy import CheckConstraint, Date, ForeignKey, Index, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from core.db import BUSINESS_SCHEMA, Base

CONCEPT_MAX_LENGTH = 120
INCOME_TYPE_MAX_LENGTH = 16
CURRENCY_MAX_LENGTH = 3
MONEY_PRECISION = 14
MONEY_SCALE = 2
MAX_MONEY_AMOUNT = Decimal("999999999999.99")
MIN_MOVEMENT_YEAR = 1900
MAX_MOVEMENT_YEAR = 2100

IncomeType = Literal["sueldo", "bono", "otro"]
MovementCurrency = Literal["ARS", "USD"]

VALID_INCOME_TYPES: tuple[IncomeType, ...] = ("sueldo", "bono", "otro")
VALID_CURRENCIES: tuple[MovementCurrency, ...] = ("ARS", "USD")


class Income(Base):
    """Personal income movement (`negocio.ingresos`) denominated in ARS or USD."""

    __tablename__ = "ingresos"
    __table_args__ = (
        CheckConstraint("btrim(concepto) <> ''", name="concepto_not_blank"),
        CheckConstraint("tipo IN ('sueldo', 'bono', 'otro')", name="valid_tipo"),
        CheckConstraint("monto > 0", name="monto_positive"),
        CheckConstraint("moneda IN ('ARS', 'USD')", name="valid_moneda"),
        Index("ix_ingresos_fecha", "fecha"),
    )

    id_ingreso: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    fecha: Mapped[date] = mapped_column(Date, nullable=False)
    concepto: Mapped[str] = mapped_column(String(CONCEPT_MAX_LENGTH), nullable=False)
    tipo: Mapped[str] = mapped_column(String(INCOME_TYPE_MAX_LENGTH), nullable=False)
    monto: Mapped[Decimal] = mapped_column(
        Numeric(MONEY_PRECISION, MONEY_SCALE),
        nullable=False,
    )
    moneda: Mapped[str] = mapped_column(String(CURRENCY_MAX_LENGTH), nullable=False)


class VariableExpense(Base):
    """Daily variable expense (`negocio.gastos_variables`); minimal entry is amount + category."""

    __tablename__ = "gastos_variables"
    __table_args__ = (
        CheckConstraint("concepto IS NULL OR btrim(concepto) <> ''", name="concepto_not_blank"),
        CheckConstraint("monto > 0", name="monto_positive"),
        Index("ix_gastos_variables_fecha", "fecha"),
        Index("ix_gastos_variables_categoria_id", "categoria_id"),
        Index("ix_gastos_variables_medio_pago_id", "medio_pago_id"),
    )

    id_gasto_variable: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    fecha: Mapped[date] = mapped_column(Date, nullable=False)
    concepto: Mapped[str | None] = mapped_column(
        String(CONCEPT_MAX_LENGTH),
        nullable=True,
        default=None,
    )
    categoria_id: Mapped[int] = mapped_column(
        Integer,
        # String FK target avoids importing `modules.categories.models` (strict modularity).
        ForeignKey(f"{BUSINESS_SCHEMA}.categorias.id_categoria", ondelete="RESTRICT"),
        nullable=False,
    )
    medio_pago_id: Mapped[int | None] = mapped_column(
        Integer,
        # String FK target avoids importing `modules.payment_methods.models` (strict modularity).
        ForeignKey(f"{BUSINESS_SCHEMA}.medios_pago.id_medio_pago", ondelete="RESTRICT"),
        nullable=True,
        default=None,
    )
    monto: Mapped[Decimal] = mapped_column(
        Numeric(MONEY_PRECISION, MONEY_SCALE),
        nullable=False,
    )
