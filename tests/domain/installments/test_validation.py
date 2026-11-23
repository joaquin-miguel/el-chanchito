from datetime import date, datetime
from decimal import Decimal

import pytest
from pydantic import ValidationError

from core.clock import TIMEZONE
from domain.installments import MAX_INSTALLMENT_COUNT
from tests.domain.installments.helpers import NOV_2026, D, amounts, make_plan


# =============================================================================
# Input validation
# =============================================================================
class TestPlanValidation:
    @pytest.mark.parametrize("total", [D("0"), D("0.00"), D("-0.01"), D("-100")])
    def test_rejects_non_positive_total(self, total: Decimal) -> None:
        with pytest.raises(ValidationError, match="greater than"):
            make_plan(total_amount=total)

    @pytest.mark.parametrize(
        "field", ["total_amount", "interest_rate_pct", "actual_installment_amount"]
    )
    def test_rejects_float_for_exact_quantities(self, field: str) -> None:
        with pytest.raises(ValidationError, match="float is not allowed"):
            make_plan(**{field: 10.5})

    def test_rejects_sub_cent_total(self) -> None:
        with pytest.raises(ValidationError, match="decimal places"):
            make_plan(total_amount=D("100.005"))

    def test_rejects_total_that_does_not_fit_numeric_14_2(self) -> None:
        with pytest.raises(ValidationError, match="digits"):
            make_plan(total_amount=D("1000000000000.00"))

    def test_accepts_largest_numeric_14_2_total(self) -> None:
        plan = make_plan(total_amount=D("999999999999.99"))

        assert sum(amounts(plan)) == D("999999999999.99")

    @pytest.mark.parametrize("value", ["NaN", "Infinity", "-Infinity"])
    def test_rejects_non_finite_total(self, value: str) -> None:
        with pytest.raises(ValidationError):
            make_plan(total_amount=D(value))

    def test_accepts_numeric_strings(self) -> None:
        plan = make_plan(total_amount="1500.50", interest_rate_pct="10")

        assert plan.total_amount == D("1500.50")
        assert plan.interest_rate_pct == D("10")

    @pytest.mark.parametrize("count", [0, -1, MAX_INSTALLMENT_COUNT + 1])
    def test_rejects_out_of_range_installment_count(self, count: int) -> None:
        with pytest.raises(ValidationError, match="installment_count"):
            make_plan(installment_count=count)

    @pytest.mark.parametrize("count", [True, 3.0, "3", D("3")])
    def test_rejects_non_int_installment_count(self, count: object) -> None:
        with pytest.raises(ValidationError, match="installment_count"):
            make_plan(installment_count=count)

    @pytest.mark.parametrize("rate", [D("-0.0001"), D("-5")])
    def test_rejects_negative_interest_rate(self, rate: Decimal) -> None:
        with pytest.raises(ValidationError, match="greater than"):
            make_plan(interest_rate_pct=rate)

    def test_rejects_interest_rate_with_more_than_four_decimals(self) -> None:
        with pytest.raises(ValidationError, match="decimal places"):
            make_plan(interest_rate_pct=D("1.00001"))

    @pytest.mark.parametrize("amount", [D("0"), D("-1.00")])
    def test_rejects_non_positive_actual_installment_amount(self, amount: Decimal) -> None:
        with pytest.raises(ValidationError, match="greater than"):
            make_plan(actual_installment_amount=amount)

    def test_rejects_datetime_as_first_month(self) -> None:
        with pytest.raises(ValidationError, match="not a datetime"):
            make_plan(first_installment_month=datetime(2026, 11, 1, tzinfo=TIMEZONE))

    @pytest.mark.parametrize("day", [1, 15, 30])
    def test_normalizes_first_month_to_day_one(self, day: int) -> None:
        plan = make_plan(first_installment_month=date(2026, 11, day))

        assert plan.first_installment_month == NOV_2026

    def test_rejects_unknown_fields(self) -> None:
        with pytest.raises(ValidationError, match="extra"):
            make_plan(cuotas=3)

    def test_plan_is_immutable(self) -> None:
        plan = make_plan()

        with pytest.raises(ValidationError, match="frozen"):
            plan.installment_count = 3  # type: ignore[misc]

    def test_rejects_plan_that_cannot_give_one_cent_per_installment(self) -> None:
        with pytest.raises(ValidationError, match="at least one cent"):
            make_plan(total_amount=D("0.02"), installment_count=3)

    def test_accepts_plan_with_exactly_one_cent_per_installment(self) -> None:
        plan = make_plan(total_amount=D("0.03"), installment_count=3)

        assert amounts(plan) == [D("0.01")] * 3

    def test_surcharge_can_make_a_tiny_plan_feasible(self) -> None:
        # 0.02 * 1.5 = 0.03 -> one cent per installment.
        plan = make_plan(total_amount=D("0.02"), installment_count=3, interest_rate_pct=D("50"))

        assert amounts(plan) == [D("0.01")] * 3

    def test_rejects_schedule_beyond_supported_calendar(self) -> None:
        with pytest.raises(ValidationError, match="calendar range"):
            make_plan(first_installment_month=date(9999, 12, 1), installment_count=2)

    def test_accepts_last_installment_on_last_supported_month(self) -> None:
        plan = make_plan(first_installment_month=date(9999, 12, 1), installment_count=1)

        assert plan.last_installment_month == date(9999, 12, 1)
