from datetime import date
from decimal import Decimal
from typing import Any

from domain.installments import InstallmentPlan, build_schedule

D = Decimal
NOV_2026 = date(2026, 11, 1)


def make_plan(**overrides: Any) -> InstallmentPlan:
    """Interest-free 100000 ARS in 6 installments starting Nov 2026, unless overridden."""
    fields: dict[str, Any] = {
        "total_amount": D("100000.00"),
        "installment_count": 6,
        "first_installment_month": NOV_2026,
    }
    fields.update(overrides)
    return InstallmentPlan(**fields)


def amounts(plan: InstallmentPlan) -> list[Decimal]:
    return [item.amount for item in build_schedule(plan)]


def months(plan: InstallmentPlan) -> list[date]:
    return [item.month for item in build_schedule(plan)]
