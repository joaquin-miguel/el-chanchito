"""SQLAlchemy ORM model for monthly budgets (`negocio.presupuestos`)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from core.clock import now_art
from core.db import BUSINESS_SCHEMA, Base
from core.money import MONEY_PRECISION, MONEY_SCALE, CurrencyCode

BudgetScope = Literal["global", "categoria"]

GLOBAL_BUDGET_SCOPE: BudgetScope = "global"
CATEGORY_BUDGET_SCOPE: BudgetScope = "categoria"
VALID_BUDGET_SCOPES: tuple[BudgetScope, ...] = (GLOBAL_BUDGET_SCOPE, CATEGORY_BUDGET_SCOPE)

DEFAULT_BUDGET_CURRENCY: CurrencyCode = "ARS"
SCOPE_MAX_LENGTH = 16
CURRENCY_MAX_LENGTH = 3


class Budget(Base):
    """Current active spending cap: either one global cap or one cap per category.

    `alcance` and `categoria_id` are paired by a strict CHECK constraint so PostgreSQL guarantees
    at most one global cap (`alcance = 'global'`, `categoria_id IS NULL`) and at most one cap per
    expense category (`alcance = 'categoria'`, `categoria_id IS NOT NULL`) via partial unique
    indexes that also support atomic `ON CONFLICT` upserts.
    """

    __tablename__ = "presupuestos"
    __table_args__ = (
        CheckConstraint("alcance IN ('global', 'categoria')", name="valid_alcance"),
        CheckConstraint(
            "(alcance = 'global' AND categoria_id IS NULL) "
            "OR (alcance = 'categoria' AND categoria_id IS NOT NULL)",
            name="scope_categoria_consistency",
        ),
        CheckConstraint("monto > 0", name="monto_positive"),
        CheckConstraint("moneda IN ('ARS', 'USD')", name="valid_moneda"),
        Index(
            "uq_presupuestos_global",
            "alcance",
            unique=True,
            postgresql_where=text("categoria_id IS NULL"),
        ),
        Index(
            "uq_presupuestos_categoria_id",
            "categoria_id",
            unique=True,
            postgresql_where=text("categoria_id IS NOT NULL"),
        ),
    )

    id_presupuesto: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    alcance: Mapped[str] = mapped_column(String(SCOPE_MAX_LENGTH), nullable=False)
    categoria_id: Mapped[int | None] = mapped_column(
        Integer,
        # String FK target avoids importing `modules.categories.models` (strict modularity).
        ForeignKey(f"{BUSINESS_SCHEMA}.categorias.id_categoria", ondelete="RESTRICT"),
        nullable=True,
    )
    monto: Mapped[Decimal] = mapped_column(
        Numeric(MONEY_PRECISION, MONEY_SCALE),
        nullable=False,
    )
    moneda: Mapped[str] = mapped_column(
        String(CURRENCY_MAX_LENGTH),
        nullable=False,
        default=DEFAULT_BUDGET_CURRENCY,
        server_default=text(f"'{DEFAULT_BUDGET_CURRENCY}'"),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=now_art,
        onupdate=now_art,
        server_default=func.now(),
    )
