"""Use case for the live monthly summary shown right after each entry (no dbt needed)."""

from datetime import date

from sqlalchemy.orm import Session

from core.clock import current_month
from domain.enums import Currency
from domain.installments import InstallmentPlan, installment_for_month
from domain.money import CENT, ZERO
from domain.months import add_months, first_day_of_month
from domain.schemas import MonthlyInstallmentItem, MonthlySummary
from repositories import movements as movement_repo


def get_monthly_summary(
    session: Session,
    month: date | None = None,
) -> MonthlySummary:
    """Compute the live financial summary for ``month`` (defaults to the current month).

    Combines SQL aggregates for incomes, fixed expenses and variable expenses with the
    pure installment engine so installment numbers and cent-exact rounding always come
    from ``domain.installments``.
    """
    target_month = first_day_of_month(month) if month is not None else current_month()
    next_month = add_months(target_month, 1)

    incomes = movement_repo.sum_incomes_by_currency_for_month(
        session, month_start=target_month, next_month_start=next_month
    )
    fixed_by_currency = movement_repo.sum_fixed_expenses_by_currency_for_month(
        session, month_start=target_month, next_month_start=next_month
    )
    fixed_expenses = fixed_by_currency[Currency.ARS]
    fixed_expenses_usd = fixed_by_currency[Currency.USD]
    variable_expenses = movement_repo.sum_variable_expenses_for_month(
        session, month_start=target_month, next_month_start=next_month
    )

    candidate_purchases = movement_repo.list_installment_purchases_up_to_month(
        session, month_start=target_month
    )
    installment_items: list[MonthlyInstallmentItem] = []
    for purchase, category_name in candidate_purchases:
        plan = InstallmentPlan(
            total_amount=purchase.total_amount,
            installment_count=purchase.installment_count,
            first_installment_month=purchase.first_installment_month,
            interest_rate_pct=purchase.interest_rate_pct,
            actual_installment_amount=purchase.actual_installment_amount,
        )
        installment = installment_for_month(plan, target_month)
        if installment is not None:
            installment_items.append(
                MonthlyInstallmentItem(
                    purchase_id=purchase.id,
                    concept=purchase.concept,
                    category=category_name,
                    number=installment.number,
                    count=installment.count,
                    label=installment.label,
                    amount=installment.amount,
                    currency=Currency(purchase.currency.strip()),
                )
            )

    installments_ars = sum(
        (item.amount for item in installment_items if item.currency is Currency.ARS),
        start=ZERO,
    ).quantize(CENT)
    installments_usd = sum(
        (item.amount for item in installment_items if item.currency is Currency.USD),
        start=ZERO,
    ).quantize(CENT)
    total_expenses = (fixed_expenses + variable_expenses + installments_ars).quantize(CENT)
    income_ars = incomes[Currency.ARS]
    income_usd = incomes[Currency.USD]
    balance_ars = (income_ars - total_expenses).quantize(CENT)

    return MonthlySummary(
        month=target_month,
        income_ars=income_ars,
        income_usd=income_usd,
        fixed_expenses=fixed_expenses,
        fixed_expenses_usd=fixed_expenses_usd,
        variable_expenses=variable_expenses,
        installments=installments_ars,
        installments_usd=installments_usd,
        total_expenses=total_expenses,
        balance_ars=balance_ars,
        installment_items=tuple(installment_items),
    )
