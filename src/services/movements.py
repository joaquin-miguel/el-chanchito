"""Use cases for registering financial movements and listing categories.

Every entry point (FastAPI, Streamlit, future Telegram bot) calls this layer so that
validation and domain rules live in a single place.
"""

from sqlalchemy.orm import Session

from core.exceptions import NotFoundError
from domain.enums import Currency, IncomeType
from domain.money import CENT
from domain.schemas import (
    CategoryRead,
    IncomeCreate,
    IncomeRead,
    InstallmentPurchaseCreate,
    InstallmentPurchaseRead,
    VariableExpenseCreate,
    VariableExpenseRead,
)
from repositories import categories as category_repo
from repositories import movements as movement_repo
from repositories.models import Category


def _resolve_category(session: Session, name: str) -> Category:
    category = category_repo.get_by_name(session, name)
    if category is None:
        raise NotFoundError(f"Category '{name}' does not exist.")
    return category


def list_categories(session: Session) -> list[CategoryRead]:
    """Return all available expense categories ordered by id."""
    return [CategoryRead(id=row.id, name=row.name) for row in category_repo.list_all(session)]


def register_variable_expense(
    session: Session,
    data: VariableExpenseCreate,
) -> VariableExpenseRead:
    """Validate and persist a daily variable expense.

    Raises:
        NotFoundError: if ``data.category`` does not match any existing category.
    """
    category = _resolve_category(session, data.category)
    row = movement_repo.create_variable_expense(
        session,
        occurred_on=data.occurred_on,
        concept=data.concept,
        category_id=category.id,
        amount=data.amount,
    )
    return VariableExpenseRead(
        id=row.id,
        occurred_on=row.occurred_on,
        concept=row.concept,
        category_id=category.id,
        category=category.name,
        amount=row.amount.quantize(CENT),
        created_at=row.created_at,
    )


def register_income(session: Session, data: IncomeCreate) -> IncomeRead:
    """Validate and persist an income movement."""
    row = movement_repo.create_income(
        session,
        occurred_on=data.occurred_on,
        concept=data.concept,
        kind=data.kind.value,
        amount=data.amount,
        currency=data.currency.value,
    )
    return IncomeRead(
        id=row.id,
        occurred_on=row.occurred_on,
        concept=row.concept,
        kind=IncomeType(row.kind),
        amount=row.amount.quantize(CENT),
        currency=Currency(row.currency.strip()),
        created_at=row.created_at,
    )


def register_installment_purchase(
    session: Session,
    data: InstallmentPurchaseCreate,
) -> InstallmentPurchaseRead:
    """Validate and persist an installment purchase plan.

    Raises:
        NotFoundError: if ``data.category`` does not match any existing category.
    """
    category = _resolve_category(session, data.category)
    plan = data.to_plan()
    row = movement_repo.create_installment_purchase(
        session,
        concept=data.concept,
        category_id=category.id,
        total_amount=data.total_amount,
        installment_count=data.installment_count,
        first_installment_month=data.first_installment_month,
        interest_rate_pct=data.interest_rate_pct,
        actual_installment_amount=data.actual_installment_amount,
        purchase_date=data.purchase_date,
    )
    return InstallmentPurchaseRead(
        id=row.id,
        concept=row.concept,
        category_id=category.id,
        category=category.name,
        total_amount=row.total_amount.quantize(CENT),
        installment_count=row.installment_count,
        first_installment_month=row.first_installment_month,
        interest_rate_pct=row.interest_rate_pct,
        actual_installment_amount=(
            row.actual_installment_amount.quantize(CENT)
            if row.actual_installment_amount is not None
            else None
        ),
        financed_total=plan.financed_total.quantize(CENT),
        purchase_date=row.purchase_date,
        created_at=row.created_at,
    )
