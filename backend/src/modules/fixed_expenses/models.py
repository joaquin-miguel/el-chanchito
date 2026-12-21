"""SQLAlchemy ORM model for recurring fixed expenses (`negocio.gastos_fijos`) with SCD2 ranges."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    literal_column,
)
from sqlalchemy.dialects.postgresql import ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column

from core.db import BUSINESS_SCHEMA, Base
from core.money import MONEY_PRECISION, MONEY_SCALE, CurrencyCode

CONCEPT_MAX_LENGTH = 120
CURRENCY_MAX_LENGTH = 3
OVERLAP_CONSTRAINT_NAME = "ex_gastos_fijos_no_overlap"

FixedExpenseCurrency = CurrencyCode


class FixedExpense(Base):
    """Recurring fixed expense version (`negocio.gastos_fijos`) with non-overlapping SCD2 ranges.

    Each price change closes the previous version (`vigente_hasta = new_vigente_desde - 1 day`)
    and opens a new row atomically. PostgreSQL enforces non-overlapping inclusive date ranges per
    case-insensitive concept via `EXCLUDE USING gist` (`btree_gist` extension).
    """

    __tablename__ = "gastos_fijos"
    __table_args__ = (
        CheckConstraint("btrim(concepto) <> ''", name="concepto_not_blank"),
        CheckConstraint("monto > 0", name="monto_positive"),
        CheckConstraint("moneda IN ('ARS', 'USD')", name="valid_moneda"),
        CheckConstraint(
            "vigente_hasta IS NULL OR vigente_hasta >= vigente_desde",
            name="valid_vigencia",
        ),
        ExcludeConstraint(
            (literal_column("lower(concepto)"), "="),
            (literal_column("daterange(vigente_desde, vigente_hasta, '[]')"), "&&"),
            using="gist",
            name=OVERLAP_CONSTRAINT_NAME,
        ),
        Index("ix_gastos_fijos_categoria_id", "categoria_id"),
        Index("ix_gastos_fijos_medio_pago_id", "medio_pago_id"),
        Index("ix_gastos_fijos_vigencia", "vigente_desde", "vigente_hasta"),
    )

    id_gasto_fijo: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    concepto: Mapped[str] = mapped_column(String(CONCEPT_MAX_LENGTH), nullable=False)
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
    moneda: Mapped[str] = mapped_column(String(CURRENCY_MAX_LENGTH), nullable=False)
    vigente_desde: Mapped[date] = mapped_column(Date, nullable=False)
    vigente_hasta: Mapped[date | None] = mapped_column(Date, nullable=True, default=None)
