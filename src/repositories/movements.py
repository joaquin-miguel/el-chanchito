"""Repository for financial movements in ``negocio``.

Repositories never call ``session.commit()``: transaction boundaries belong to the caller
(``session_scope()``, FastAPI's ``get_session()``, or a test fixture). Calling ``flush()``
populates database-generated fields (``id``, ``creado_en``) within the active transaction.
"""

from datetime import date
from decimal import Decimal

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from domain.enums import Currency
from domain.money import CENT
from repositories.models import (
    Category,
    FixedExpense,
    Income,
    InstallmentPurchase,
    VariableExpense,
)

ZERO_MONEY = Decimal("0.00")


def _quantize(value: Decimal | None) -> Decimal:
    return (value if value is not None else ZERO_MONEY).quantize(CENT)


# -----------------------------------------------------------------------------
# Writes
# -----------------------------------------------------------------------------
def create_variable_expense(
    session: Session,
    *,
    occurred_on: date,
    concept: str | None,
    category_id: int,
    amount: Decimal,
) -> VariableExpense:
    """Insert a variable expense and flush to obtain its generated id and timestamp."""
    row = VariableExpense(
        occurred_on=occurred_on,
        concept=concept,
        category_id=category_id,
        amount=amount,
    )
    session.add(row)
    session.flush()
    return row


def create_income(
    session: Session,
    *,
    occurred_on: date,
    concept: str,
    kind: str,
    amount: Decimal,
    currency: str,
) -> Income:
    """Insert an income movement and flush to obtain its generated id and timestamp."""
    row = Income(
        occurred_on=occurred_on,
        concept=concept,
        kind=kind,
        amount=amount,
        currency=currency,
    )
    session.add(row)
    session.flush()
    return row


def create_installment_purchase(
    session: Session,
    *,
    concept: str,
    category_id: int,
    total_amount: Decimal,
    currency: str = "ARS",
    installment_count: int,
    first_installment_month: date,
    interest_rate_pct: Decimal,
    actual_installment_amount: Decimal | None,
    purchase_date: date | None,
) -> InstallmentPurchase:
    """Insert an installment purchase plan and flush to obtain its generated id."""
    row = InstallmentPurchase(
        concept=concept,
        category_id=category_id,
        total_amount=total_amount,
        currency=currency,
        installment_count=installment_count,
        first_installment_month=first_installment_month,
        interest_rate_pct=interest_rate_pct,
        actual_installment_amount=actual_installment_amount,
        purchase_date=purchase_date,
    )
    session.add(row)
    session.flush()
    return row


# -----------------------------------------------------------------------------
# Monthly reads (half-open date intervals keep B-tree indexes usable)
# -----------------------------------------------------------------------------
def sum_incomes_by_currency_for_month(
    session: Session,
    *,
    month_start: date,
    next_month_start: date,
) -> dict[Currency, Decimal]:
    """Return total income per currency within ``[month_start, next_month_start)``."""
    statement = (
        select(Income.currency, func.sum(Income.amount))
        .where(Income.occurred_on >= month_start, Income.occurred_on < next_month_start)
        .group_by(Income.currency)
    )
    totals: dict[Currency, Decimal] = {Currency.ARS: ZERO_MONEY, Currency.USD: ZERO_MONEY}
    for raw_currency, total in session.execute(statement).all():
        currency = Currency(raw_currency.strip())
        totals[currency] = _quantize(total)
    return totals


def sum_variable_expenses_for_month(
    session: Session,
    *,
    month_start: date,
    next_month_start: date,
) -> Decimal:
    """Return the sum of variable expenses within ``[month_start, next_month_start)``."""
    statement = select(func.sum(VariableExpense.amount)).where(
        VariableExpense.occurred_on >= month_start,
        VariableExpense.occurred_on < next_month_start,
    )
    return _quantize(session.scalar(statement))


def sum_fixed_expenses_by_currency_for_month(
    session: Session,
    *,
    month_start: date,
    next_month_start: date,
) -> dict[Currency, Decimal]:
    """Return total fixed expenses per currency in force during ``[month_start, next_month_start)``.

    Uses ``DISTINCT ON (concepto)`` ordered by ``vigente_desde DESC`` so that if a fixed
    expense changes mid-month, only its latest amount in force that month is counted.
    """
    active_per_concept = (
        select(FixedExpense.amount, FixedExpense.currency)
        .distinct(FixedExpense.concept)
        .where(
            FixedExpense.valid_from < next_month_start,
            or_(FixedExpense.valid_to.is_(None), FixedExpense.valid_to >= month_start),
        )
        .order_by(FixedExpense.concept, FixedExpense.valid_from.desc())
        .subquery()
    )
    statement = select(
        active_per_concept.c.currency, func.sum(active_per_concept.c.amount)
    ).group_by(active_per_concept.c.currency)
    totals: dict[Currency, Decimal] = {Currency.ARS: ZERO_MONEY, Currency.USD: ZERO_MONEY}
    for raw_currency, total in session.execute(statement).all():
        currency = Currency(raw_currency.strip())
        totals[currency] = _quantize(total)
    return totals


def list_installment_purchases_up_to_month(
    session: Session,
    *,
    month_start: date,
) -> list[tuple[InstallmentPurchase, str]]:
    """Return every installment purchase started on or before ``month_start`` with category name."""
    statement = (
        select(InstallmentPurchase, Category.name)
        .join(Category, InstallmentPurchase.category_id == Category.id)
        .where(InstallmentPurchase.first_installment_month <= month_start)
        .order_by(InstallmentPurchase.first_installment_month, InstallmentPurchase.id)
    )
    return [
        (purchase, category_name) for purchase, category_name in session.execute(statement).all()
    ]


# -----------------------------------------------------------------------------
# Monthly listings and deletes (recent movements UI)
# -----------------------------------------------------------------------------
def list_variable_expenses_for_month(
    session: Session,
    *,
    month_start: date,
    next_month_start: date,
) -> list[tuple[VariableExpense, str]]:
    """Return variable expenses in ``[month_start, next_month_start)`` with category name."""
    statement = (
        select(VariableExpense, Category.name)
        .join(Category, VariableExpense.category_id == Category.id)
        .where(
            VariableExpense.occurred_on >= month_start,
            VariableExpense.occurred_on < next_month_start,
        )
        .order_by(VariableExpense.occurred_on.desc(), VariableExpense.created_at.desc())
    )
    return [(row, category_name) for row, category_name in session.execute(statement).all()]


def list_incomes_for_month(
    session: Session,
    *,
    month_start: date,
    next_month_start: date,
) -> list[Income]:
    """Return incomes in ``[month_start, next_month_start)`` ordered newest first."""
    statement = (
        select(Income)
        .where(Income.occurred_on >= month_start, Income.occurred_on < next_month_start)
        .order_by(Income.occurred_on.desc(), Income.created_at.desc())
    )
    return list(session.scalars(statement))


def list_installment_purchases_for_month(
    session: Session,
    *,
    month_start: date,
    next_month_start: date,
) -> list[tuple[InstallmentPurchase, str]]:
    """Return purchases bought in or starting their first installment in the target month."""
    statement = (
        select(InstallmentPurchase, Category.name)
        .join(Category, InstallmentPurchase.category_id == Category.id)
        .where(
            or_(
                InstallmentPurchase.first_installment_month == month_start,
                and_(
                    InstallmentPurchase.purchase_date.is_not(None),
                    InstallmentPurchase.purchase_date >= month_start,
                    InstallmentPurchase.purchase_date < next_month_start,
                ),
            )
        )
        .order_by(InstallmentPurchase.created_at.desc())
    )
    return [(row, category_name) for row, category_name in session.execute(statement).all()]


def delete_variable_expense(session: Session, expense_id: int) -> bool:
    """Delete a variable expense by id; return False if not found."""
    row = session.get(VariableExpense, expense_id)
    if row is None:
        return False
    session.delete(row)
    session.flush()
    return True


def delete_income(session: Session, income_id: int) -> bool:
    """Delete an income by id; return False if not found."""
    row = session.get(Income, income_id)
    if row is None:
        return False
    session.delete(row)
    session.flush()
    return True


def delete_installment_purchase(session: Session, purchase_id: int) -> bool:
    """Delete an installment purchase plan by id; return False if not found."""
    row = session.get(InstallmentPurchase, purchase_id)
    if row is None:
        return False
    session.delete(row)
    session.flush()
    return True
