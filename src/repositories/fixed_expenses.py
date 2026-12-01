"""Repository for ``negocio.gastos_fijos`` (validity-ranged recurring expenses)."""

from datetime import date
from decimal import Decimal

from sqlalchemy import exists, or_, select
from sqlalchemy.orm import Session

from repositories.models import Category, FixedExpense


def list_active(session: Session, *, as_of: date) -> list[tuple[FixedExpense, str]]:
    """Return fixed expenses still in force on or after ``as_of``, with category name."""
    statement = (
        select(FixedExpense, Category.name)
        .join(Category, FixedExpense.category_id == Category.id)
        .where(or_(FixedExpense.valid_to.is_(None), FixedExpense.valid_to >= as_of))
        .order_by(FixedExpense.concept, FixedExpense.valid_from.desc())
    )
    return [(row, category_name) for row, category_name in session.execute(statement).all()]


def get_by_id_with_category(
    session: Session,
    fixed_expense_id: int,
) -> tuple[FixedExpense, str] | None:
    """Fetch a single fixed expense row and its category name by primary key."""
    statement = (
        select(FixedExpense, Category.name)
        .join(Category, FixedExpense.category_id == Category.id)
        .where(FixedExpense.id == fixed_expense_id)
    )
    result = session.execute(statement).one_or_none()
    if result is None:
        return None
    return result[0], result[1]


def has_overlapping_range(
    session: Session,
    *,
    concept: str,
    valid_from: date,
    valid_to: date | None,
    exclude_id: int | None = None,
) -> bool:
    """Return True if another row for ``concept`` overlaps ``[valid_from, valid_to]``.

    Matches the inclusive ``daterange(..., '[]')`` GiST exclusion constraint in Postgres.
    """
    conditions = [
        FixedExpense.concept == concept,
        or_(FixedExpense.valid_to.is_(None), FixedExpense.valid_to >= valid_from),
    ]
    if valid_to is not None:
        conditions.append(FixedExpense.valid_from <= valid_to)
    if exclude_id is not None:
        conditions.append(FixedExpense.id != exclude_id)

    statement = select(exists().where(*conditions))
    return bool(session.scalar(statement))


def create(
    session: Session,
    *,
    concept: str,
    category_id: int,
    amount: Decimal,
    currency: str = "ARS",
    valid_from: date,
    valid_to: date | None,
) -> FixedExpense:
    """Insert a fixed expense validity row and flush to obtain its generated id."""
    row = FixedExpense(
        concept=concept,
        category_id=category_id,
        amount=amount,
        currency=currency,
        valid_from=valid_from,
        valid_to=valid_to,
    )
    session.add(row)
    session.flush()
    return row
