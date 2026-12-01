"""Use cases for recurring fixed expenses and subscriptions (SCD Type 2).

Each price change closes the previous validity row (``valid_to = effective_from - 1 day``)
and inserts a new open-ended row in the same transaction, preserving historical months
without ever violating Postgres's non-overlapping GiST exclusion constraint.
"""

from datetime import date, timedelta

from sqlalchemy.orm import Session

from core.clock import today
from core.exceptions import DomainError, NotFoundError
from domain.enums import Currency
from domain.money import CENT
from domain.schemas import (
    FixedExpenseClose,
    FixedExpenseCreate,
    FixedExpenseRead,
    FixedExpenseUpdateAmount,
)
from repositories import categories as category_repo
from repositories import fixed_expenses as fixed_repo
from repositories.models import FixedExpense


def _to_read(row: FixedExpense, category_name: str) -> FixedExpenseRead:
    return FixedExpenseRead(
        id=row.id,
        concept=row.concept,
        category_id=row.category_id,
        category=category_name,
        amount=row.amount.quantize(CENT),
        currency=Currency(row.currency.strip()),
        valid_from=row.valid_from,
        valid_to=row.valid_to,
        created_at=row.created_at,
    )


def list_active_fixed_expenses(
    session: Session,
    *,
    as_of: date | None = None,
) -> list[FixedExpenseRead]:
    """Return fixed expenses currently in force (or ending on/after ``as_of``)."""
    reference = as_of if as_of is not None else today()
    rows = fixed_repo.list_active(session, as_of=reference)
    return [_to_read(row, category_name) for row, category_name in rows]


def register_fixed_expense(
    session: Session,
    data: FixedExpenseCreate,
) -> FixedExpenseRead:
    """Validate and create a new fixed expense validity row."""
    category = category_repo.get_by_name(session, data.category)
    if category is None:
        raise NotFoundError(f"Category '{data.category}' does not exist.")

    if fixed_repo.has_overlapping_range(
        session,
        concept=data.concept,
        valid_from=data.valid_from,
        valid_to=data.valid_to,
    ):
        raise DomainError(
            f"Ya existe una vigencia de '{data.concept}' que se superpone con ese período."
        )

    row = fixed_repo.create(
        session,
        concept=data.concept,
        category_id=category.id,
        amount=data.amount,
        currency=data.currency.value,
        valid_from=data.valid_from,
        valid_to=data.valid_to,
    )
    return _to_read(row, category.name)


def update_fixed_expense_amount(
    session: Session,
    fixed_expense_id: int,
    data: FixedExpenseUpdateAmount,
) -> FixedExpenseRead:
    """Update a fixed expense's amount using SCD Type 2 versioning.

    * If ``effective_from > current.valid_from``: closes ``current`` on the day before
      ``effective_from`` and inserts a new open-ended row with ``new_amount``.
    * If ``effective_from == current.valid_from``: corrects ``current.amount`` in place
      (handles same-day typo fixes without creating an invalid range).
    * Otherwise raises ``DomainError``.
    """
    found = fixed_repo.get_by_id_with_category(session, fixed_expense_id)
    if found is None:
        raise NotFoundError(f"Fixed expense {fixed_expense_id} does not exist.")
    current, category_name = found

    if current.valid_to is not None:
        raise DomainError("Solo se puede actualizar el precio de un gasto fijo vigente (sin fin).")

    if data.effective_from < current.valid_from:
        raise DomainError(
            "La fecha del nuevo precio no puede ser anterior al inicio de la vigencia actual "
            f"({current.valid_from.isoformat()})."
        )

    if data.effective_from == current.valid_from:
        current.amount = data.new_amount
        session.flush()
        return _to_read(current, category_name)

    # Flush the closed range first so Postgres's GiST exclusion constraint sees no overlap.
    current.valid_to = data.effective_from - timedelta(days=1)
    session.flush()

    if fixed_repo.has_overlapping_range(
        session,
        concept=current.concept,
        valid_from=data.effective_from,
        valid_to=None,
        exclude_id=current.id,
    ):
        raise DomainError(
            f"Ya existe otra vigencia de '{current.concept}' a partir de {data.effective_from}."
        )

    new_row = fixed_repo.create(
        session,
        concept=current.concept,
        category_id=current.category_id,
        amount=data.new_amount,
        currency=current.currency.strip(),
        valid_from=data.effective_from,
        valid_to=None,
    )
    return _to_read(new_row, category_name)


def close_fixed_expense(
    session: Session,
    fixed_expense_id: int,
    data: FixedExpenseClose,
) -> FixedExpenseRead:
    """End a fixed expense by setting its inclusive ``valid_to`` date."""
    found = fixed_repo.get_by_id_with_category(session, fixed_expense_id)
    if found is None:
        raise NotFoundError(f"Fixed expense {fixed_expense_id} does not exist.")
    current, category_name = found

    if data.valid_to < current.valid_from:
        raise DomainError(
            "La fecha de baja no puede ser anterior al inicio de la vigencia "
            f"({current.valid_from.isoformat()})."
        )

    current.valid_to = data.valid_to
    session.flush()
    return _to_read(current, category_name)
