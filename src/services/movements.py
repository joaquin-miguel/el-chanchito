"""Use cases for registering financial movements and listing categories.

Every entry point (FastAPI, Streamlit, future Telegram bot) calls this layer so that
validation and domain rules live in a single place.
"""

from datetime import date

from sqlalchemy.orm import Session

from core.clock import current_month
from core.exceptions import NotFoundError
from domain.enums import Currency, IncomeType
from domain.installments import InstallmentPlan
from domain.money import CENT
from domain.months import add_months, first_day_of_month
from domain.schemas import (
    CategoryRead,
    IncomeCreate,
    IncomeRead,
    InstallmentPurchaseCreate,
    InstallmentPurchaseRead,
    MovementItem,
    MovementKind,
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
        currency=data.currency.value,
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
        currency=Currency(row.currency.strip()),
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


def list_movements_for_month(
    session: Session,
    *,
    month: date | None = None,
    limit: int = 20,
) -> list[MovementItem]:
    """Return punctual movements for ``month`` sorted newest-first, capped at ``limit``."""
    target_month = first_day_of_month(month) if month is not None else current_month()
    next_month = add_months(target_month, 1)

    items: list[MovementItem] = []

    for expense, category_name in movement_repo.list_variable_expenses_for_month(
        session, month_start=target_month, next_month_start=next_month
    ):
        items.append(
            MovementItem(
                id=expense.id,
                kind=MovementKind.VARIABLE_EXPENSE,
                occurred_on=expense.occurred_on,
                concept=expense.concept,
                category=category_name,
                amount=expense.amount.quantize(CENT),
                currency=Currency.ARS,
                detail=None,
                created_at=expense.created_at,
            )
        )

    for income in movement_repo.list_incomes_for_month(
        session, month_start=target_month, next_month_start=next_month
    ):
        items.append(
            MovementItem(
                id=income.id,
                kind=MovementKind.INCOME,
                occurred_on=income.occurred_on,
                concept=income.concept,
                category=None,
                amount=income.amount.quantize(CENT),
                currency=Currency(income.currency.strip()),
                detail=income.kind.capitalize(),
                created_at=income.created_at,
            )
        )

    for purchase, category_name in movement_repo.list_installment_purchases_for_month(
        session, month_start=target_month, next_month_start=next_month
    ):
        plan = InstallmentPlan(
            total_amount=purchase.total_amount,
            installment_count=purchase.installment_count,
            first_installment_month=purchase.first_installment_month,
            interest_rate_pct=purchase.interest_rate_pct,
            actual_installment_amount=purchase.actual_installment_amount,
        )
        items.append(
            MovementItem(
                id=purchase.id,
                kind=MovementKind.INSTALLMENT_PURCHASE,
                occurred_on=purchase.purchase_date or purchase.first_installment_month,
                concept=purchase.concept,
                category=category_name,
                amount=plan.financed_total.quantize(CENT),
                currency=Currency(purchase.currency.strip()),
                detail=f"{purchase.installment_count} cuotas",
                created_at=purchase.created_at,
            )
        )

    items.sort(key=lambda item: (item.occurred_on, item.created_at), reverse=True)
    return items[:limit]


def delete_variable_expense(session: Session, expense_id: int) -> None:
    """Delete a variable expense or raise ``NotFoundError``."""
    if not movement_repo.delete_variable_expense(session, expense_id):
        raise NotFoundError(f"Variable expense {expense_id} does not exist.")


def delete_income(session: Session, income_id: int) -> None:
    """Delete an income movement or raise ``NotFoundError``."""
    if not movement_repo.delete_income(session, income_id):
        raise NotFoundError(f"Income {income_id} does not exist.")


def delete_installment_purchase(session: Session, purchase_id: int) -> None:
    """Delete an installment purchase plan or raise ``NotFoundError``."""
    if not movement_repo.delete_installment_purchase(session, purchase_id):
        raise NotFoundError(f"Installment purchase {purchase_id} does not exist.")
