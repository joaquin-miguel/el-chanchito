"""SQLAlchemy data-access queries for `negocio.gastos_fijos`."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from modules.fixed_expenses.models import FixedExpense, FixedExpenseCurrency


def list_effective_fixed_expenses_for_month(
    session: Session,
    *,
    month_start: date,
    next_month_start: date,
    categoria_id: int | None = None,
    medio_pago_id: int | None = None,
    sin_medio_pago: bool = False,
) -> list[FixedExpense]:
    """Return one effective version per concept active in `[month_start, next_month_start)`.

    Uses PostgreSQL `DISTINCT ON (lower(concepto))` ordered by newest `vigente_desde` first so an
    intra-month price change never double-counts the same fixed expense within a calendar month.
    """
    effective_ids_subquery = (
        select(FixedExpense.id_gasto_fijo)
        .distinct(func.lower(FixedExpense.concepto))
        .where(
            FixedExpense.vigente_desde < next_month_start,
            or_(
                FixedExpense.vigente_hasta.is_(None),
                FixedExpense.vigente_hasta >= month_start,
            ),
        )
        .order_by(
            func.lower(FixedExpense.concepto),
            FixedExpense.vigente_desde.desc(),
            FixedExpense.id_gasto_fijo.desc(),
        )
        .subquery()
    )

    stmt = select(FixedExpense).where(
        FixedExpense.id_gasto_fijo.in_(select(effective_ids_subquery.c.id_gasto_fijo))
    )
    if categoria_id is not None:
        stmt = stmt.where(FixedExpense.categoria_id == categoria_id)
    if sin_medio_pago:
        stmt = stmt.where(FixedExpense.medio_pago_id.is_(None))
    elif medio_pago_id is not None:
        stmt = stmt.where(FixedExpense.medio_pago_id == medio_pago_id)
    stmt = stmt.order_by(func.lower(FixedExpense.concepto), FixedExpense.id_gasto_fijo.asc())
    return list(session.scalars(stmt).all())


def list_all_fixed_expenses(
    session: Session,
    *,
    categoria_id: int | None = None,
    medio_pago_id: int | None = None,
    sin_medio_pago: bool = False,
) -> list[FixedExpense]:
    """Return all fixed expense versions grouped by concept, newest version first."""
    stmt = select(FixedExpense)
    if categoria_id is not None:
        stmt = stmt.where(FixedExpense.categoria_id == categoria_id)
    if sin_medio_pago:
        stmt = stmt.where(FixedExpense.medio_pago_id.is_(None))
    elif medio_pago_id is not None:
        stmt = stmt.where(FixedExpense.medio_pago_id == medio_pago_id)
    stmt = stmt.order_by(
        func.lower(FixedExpense.concepto).asc(),
        FixedExpense.vigente_desde.desc(),
        FixedExpense.id_gasto_fijo.desc(),
    )
    return list(session.scalars(stmt).all())


def list_fixed_expenses_by_concept(
    session: Session,
    *,
    concepto: str,
    for_update: bool = False,
) -> list[FixedExpense]:
    """Return all versions belonging to a case-insensitive concept, optionally locked in order."""
    stmt = (
        select(FixedExpense)
        .where(func.lower(FixedExpense.concepto) == concepto.lower())
        .order_by(FixedExpense.vigente_desde.asc(), FixedExpense.id_gasto_fijo.asc())
    )
    if for_update:
        stmt = stmt.with_for_update()
    return list(session.scalars(stmt).all())


def get_fixed_expense_by_id(
    session: Session,
    *,
    fixed_expense_id: int,
    for_update: bool = False,
) -> FixedExpense | None:
    """Return a fixed expense row by primary key, optionally acquiring a row-level `FOR UPDATE`."""
    stmt = select(FixedExpense).where(FixedExpense.id_gasto_fijo == fixed_expense_id)
    if for_update:
        stmt = stmt.with_for_update()
    return session.scalar(stmt)


def has_overlapping_fixed_expense(
    session: Session,
    *,
    concepto: str,
    vigente_desde: date,
    vigente_hasta: date | None,
    exclude_id: int | None = None,
) -> bool:
    """Return True if another row for `lower(concepto)` overlaps inclusive `[desde, hasta]`."""
    stmt = select(FixedExpense.id_gasto_fijo).where(
        func.lower(FixedExpense.concepto) == concepto.lower(),
        or_(
            FixedExpense.vigente_hasta.is_(None),
            FixedExpense.vigente_hasta >= vigente_desde,
        ),
    )
    if vigente_hasta is not None:
        stmt = stmt.where(FixedExpense.vigente_desde <= vigente_hasta)
    if exclude_id is not None:
        stmt = stmt.where(FixedExpense.id_gasto_fijo != exclude_id)

    return session.scalar(stmt.limit(1)) is not None


def create_fixed_expense(
    session: Session,
    *,
    concepto: str,
    categoria_id: int,
    monto: Decimal,
    moneda: FixedExpenseCurrency,
    vigente_desde: date,
    vigente_hasta: date | None,
    medio_pago_id: int | None = None,
) -> FixedExpense:
    """Stage a new fixed expense version and flush so PK, FK, and GiST exclusion checks run."""
    fixed_expense = FixedExpense(
        concepto=concepto,
        categoria_id=categoria_id,
        medio_pago_id=medio_pago_id,
        monto=monto,
        moneda=moneda,
        vigente_desde=vigente_desde,
        vigente_hasta=vigente_hasta,
    )
    session.add(fixed_expense)
    session.flush()
    return fixed_expense


def save_fixed_expense(
    session: Session,
    *,
    fixed_expense: FixedExpense,
) -> FixedExpense:
    """Flush pending in-place updates on an existing fixed expense row (and any locked siblings)."""
    session.flush()
    return fixed_expense


def delete_fixed_expense(session: Session, *, fixed_expense: FixedExpense) -> None:
    """Stage deletion of a fixed expense row and flush."""
    session.delete(fixed_expense)
    session.flush()
