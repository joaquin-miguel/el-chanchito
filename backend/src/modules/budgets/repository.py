"""SQLAlchemy data-access queries for `negocio.presupuestos`."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from core.money import CurrencyCode
from modules.budgets.models import CATEGORY_BUDGET_SCOPE, GLOBAL_BUDGET_SCOPE, Budget


def list_budgets(session: Session) -> list[Budget]:
    """Fetch all configured budgets ordered deterministically (global first, then category ID)."""
    stmt = select(Budget).order_by(Budget.categoria_id.asc().nulls_first(), Budget.id_presupuesto)
    return list(session.scalars(stmt).all())


def get_global_budget(session: Session) -> Budget | None:
    """Fetch the single global spending cap row if configured."""
    stmt = select(Budget).where(Budget.alcance == GLOBAL_BUDGET_SCOPE)
    return session.scalar(stmt)


def get_category_budget(session: Session, *, categoria_id: int) -> Budget | None:
    """Fetch the spending cap row for one category if configured."""
    stmt = select(Budget).where(
        Budget.alcance == CATEGORY_BUDGET_SCOPE,
        Budget.categoria_id == categoria_id,
    )
    return session.scalar(stmt)


def upsert_global_budget(
    session: Session,
    *,
    monto: Decimal,
    moneda: CurrencyCode,
    updated_at: datetime,
) -> Budget:
    """Atomically create or update the unique global monthly spending cap."""
    stmt = (
        pg_insert(Budget)
        .values(
            alcance=GLOBAL_BUDGET_SCOPE,
            categoria_id=None,
            monto=monto,
            moneda=moneda,
            updated_at=updated_at,
        )
        .on_conflict_do_update(
            index_elements=[Budget.alcance],
            index_where=text("categoria_id IS NULL"),
            set_={"monto": monto, "moneda": moneda, "updated_at": updated_at},
        )
        .returning(Budget)
    )
    row = session.scalars(stmt, execution_options={"populate_existing": True}).one()
    session.flush()
    return row


def upsert_category_budget(
    session: Session,
    *,
    categoria_id: int,
    monto: Decimal,
    moneda: CurrencyCode,
    updated_at: datetime,
) -> Budget:
    """Atomically create or update the monthly spending cap for a specific category."""
    stmt = (
        pg_insert(Budget)
        .values(
            alcance=CATEGORY_BUDGET_SCOPE,
            categoria_id=categoria_id,
            monto=monto,
            moneda=moneda,
            updated_at=updated_at,
        )
        .on_conflict_do_update(
            index_elements=[Budget.categoria_id],
            index_where=text("categoria_id IS NOT NULL"),
            set_={"monto": monto, "moneda": moneda, "updated_at": updated_at},
        )
        .returning(Budget)
    )
    row = session.scalars(stmt, execution_options={"populate_existing": True}).one()
    session.flush()
    return row


def delete_budget(session: Session, *, budget: Budget) -> None:
    """Delete a persisted budget row."""
    session.delete(budget)
    session.flush()
