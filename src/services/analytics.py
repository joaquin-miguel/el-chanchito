"""Use cases serving precalculated analytics marts built by dbt."""

from datetime import date

from sqlalchemy.orm import Session

from domain.months import first_day_of_month
from domain.schemas import (
    CategoryExpenseRow,
    CommittedInstallmentRow,
    SavingsEvolutionRow,
)
from repositories import analytics as analytics_repo


def get_savings_evolution(
    session: Session,
    *,
    year: int | None = None,
) -> list[SavingsEvolutionRow]:
    """Return monthly income, expenses and savings evolution (optionally filtered by year)."""
    return analytics_repo.list_savings_evolution(session, year=year)


def get_expenses_by_category(
    session: Session,
    *,
    year: int | None = None,
    month: date | None = None,
) -> list[CategoryExpenseRow]:
    """Return total expenses per category for the requested period."""
    normalized_month = first_day_of_month(month) if month is not None else None
    return analytics_repo.list_expenses_by_category(session, year=year, month=normalized_month)


def get_committed_installments(session: Session) -> list[CommittedInstallmentRow]:
    """Return the monthly schedule of committed installments."""
    return analytics_repo.list_committed_installments(session)
