"""Exhaustive tests for the installment engine (``domain.installments``).

Structure: arrange / act / assert. Money literals are always ``Decimal`` strings.
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Any

import pytest
from pydantic import ValidationError

from core.clock import TIMEZONE
from domain.installments import (
    MAX_INSTALLMENT_COUNT,
    Installment,
    InstallmentPlan,
    PricingMode,
    build_schedule,
    installment_for_month,
    progress_at,
    split_amount,
)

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


# =============================================================================
# Input validation
# =============================================================================
class TestPlanValidation:
    @pytest.mark.parametrize("total", [D("0"), D("0.00"), D("-0.01"), D("-100")])
    def test_rejects_non_positive_total(self, total: Decimal) -> None:
        with pytest.raises(ValidationError, match="greater than 0"):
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
        with pytest.raises(ValidationError, match="greater than or equal to 0"):
            make_plan(interest_rate_pct=rate)

    def test_rejects_interest_rate_with_more_than_four_decimals(self) -> None:
        with pytest.raises(ValidationError, match="decimal places"):
            make_plan(interest_rate_pct=D("1.00001"))

    @pytest.mark.parametrize("amount", [D("0"), D("-1.00")])
    def test_rejects_non_positive_actual_installment_amount(self, amount: Decimal) -> None:
        with pytest.raises(ValidationError, match="greater than 0"):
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


# =============================================================================
# Interest free
# =============================================================================
class TestInterestFree:
    def test_pricing_mode_is_interest_free_by_default(self) -> None:
        plan = make_plan()

        assert plan.pricing_mode is PricingMode.INTEREST_FREE
        assert plan.financed_total == D("100000.00")
        assert plan.surcharge_amount == D("0")

    def test_explicit_zero_rate_is_interest_free(self) -> None:
        plan = make_plan(interest_rate_pct=D("0.0000"))

        assert plan.pricing_mode is PricingMode.INTEREST_FREE

    def test_exact_division_gives_equal_installments(self) -> None:
        plan = make_plan(total_amount=D("1200.00"), installment_count=12)

        assert amounts(plan) == [D("100.00")] * 12

    def test_single_installment_equals_total(self) -> None:
        plan = make_plan(total_amount=D("1234.56"), installment_count=1)

        assert amounts(plan) == [D("1234.56")]

    def test_remainder_cent_goes_to_first_installment(self) -> None:
        plan = make_plan(total_amount=D("100.00"), installment_count=3)

        assert amounts(plan) == [D("33.34"), D("33.33"), D("33.33")]

    def test_remainder_cents_are_spread_over_first_installments(self) -> None:
        # 1000.00 / 7 = 142.857... -> 100000 cents = 7 * 14285 + 5
        plan = make_plan(total_amount=D("1000.00"), installment_count=7)

        assert amounts(plan) == [D("142.86")] * 5 + [D("142.85")] * 2

    def test_largest_remainder_case(self) -> None:
        # 0.11 in 6 -> base 1 cent, remainder 5 cents.
        plan = make_plan(total_amount=D("0.11"), installment_count=6)

        assert amounts(plan) == [D("0.02")] * 5 + [D("0.01")]


# =============================================================================
# Percentage surcharge
# =============================================================================
class TestSurcharge:
    def test_surcharge_is_total_not_monthly(self) -> None:
        plan = make_plan(interest_rate_pct=D("20"))

        assert plan.pricing_mode is PricingMode.SURCHARGE
        assert plan.financed_total == D("120000.00")
        assert plan.surcharge_amount == D("20000.00")
        assert amounts(plan) == [D("20000.00")] * 6

    def test_fractional_rate(self) -> None:
        plan = make_plan(total_amount=D("1000.00"), installment_count=3, interest_rate_pct=D("12.5"))

        assert plan.financed_total == D("1125.00")
        assert amounts(plan) == [D("375.00")] * 3

    def test_financed_total_rounds_half_up(self) -> None:
        # 10.00 * 1.0045 = 10.045 -> HALF_UP 10.05 (HALF_EVEN would give 10.04).
        plan = make_plan(total_amount=D("10.00"), installment_count=1, interest_rate_pct=D("0.45"))

        assert plan.financed_total == D("10.05")

    def test_financed_total_rounds_down_below_half(self) -> None:
        # 33.33 * 1.10 = 36.663 -> 36.66
        plan = make_plan(total_amount=D("33.33"), installment_count=1, interest_rate_pct=D("10"))

        assert plan.financed_total == D("36.66")

    def test_surcharge_with_uneven_split(self) -> None:
        # 100.00 * 1.15 = 115.00 / 7 -> 11500 cents = 7 * 1642 + 6
        plan = make_plan(total_amount=D("100.00"), installment_count=7, interest_rate_pct=D("15"))

        assert amounts(plan) == [D("16.43")] * 6 + [D("16.42")]
        assert sum(amounts(plan)) == D("115.00")

    def test_high_precision_rate(self) -> None:
        # 999.99 * 1.123456 = 1123.4447... -> 1123.44
        plan = make_plan(
            total_amount=D("999.99"), installment_count=4, interest_rate_pct=D("12.3456")
        )

        assert plan.financed_total == D("1123.44")
        assert sum(amounts(plan)) == D("1123.44")


# =============================================================================
# Actual amount per installment
# =============================================================================
class TestActualInstallmentAmount:
    def test_every_installment_equals_the_actual_amount(self) -> None:
        plan = make_plan(actual_installment_amount=D("17500.00"))

        assert plan.pricing_mode is PricingMode.ACTUAL_AMOUNT
        assert amounts(plan) == [D("17500.00")] * 6
        assert plan.financed_total == D("105000.00")
        assert plan.surcharge_amount == D("5000.00")

    def test_actual_amount_takes_precedence_over_rate(self) -> None:
        plan = make_plan(interest_rate_pct=D("50"), actual_installment_amount=D("17500.00"))

        assert plan.pricing_mode is PricingMode.ACTUAL_AMOUNT
        assert plan.financed_total == D("105000.00")

    def test_issuer_rounding_down_yields_negative_surcharge(self) -> None:
        # Statement shows 33.33 x 3 for a 100.00 purchase: the engine must not "fix" it.
        plan = make_plan(
            total_amount=D("100.00"), installment_count=3, actual_installment_amount=D("33.33")
        )

        assert sum(amounts(plan)) == D("99.99")
        assert plan.surcharge_amount == D("-0.01")


# =============================================================================
# Rounding invariant: sum of installments == financed total, always
# =============================================================================
TOTALS = [D("0.12"), D("1.00"), D("99.99"), D("100.00"), D("123456.78"), D("999999999999.99")]
COUNTS = [1, 2, 3, 6, 7, 11, 12, 18, 24, 120]
RATES = [D("0"), D("0.01"), D("7.77"), D("33.3333"), D("100")]


class TestRoundingInvariant:
    @pytest.mark.parametrize("total", TOTALS)
    @pytest.mark.parametrize("count", COUNTS)
    @pytest.mark.parametrize("rate", RATES)
    def test_sum_equals_financed_total(self, total: Decimal, count: int, rate: Decimal) -> None:
        if total * 100 < count:
            pytest.skip("infeasible combination is covered by validation tests")
        plan = make_plan(total_amount=total, installment_count=count, interest_rate_pct=rate)

        schedule = amounts(plan)

        assert sum(schedule) == plan.financed_total
        assert len(schedule) == count

    @pytest.mark.parametrize("total", TOTALS[1:])
    @pytest.mark.parametrize("count", COUNTS)
    def test_installments_differ_by_at_most_one_cent_and_never_increase(
        self, total: Decimal, count: int
    ) -> None:
        schedule = amounts(make_plan(total_amount=total, installment_count=count))

        assert max(schedule) - min(schedule) <= D("0.01")
        assert schedule == sorted(schedule, reverse=True)

    @pytest.mark.parametrize("count", COUNTS)
    def test_every_installment_has_exactly_two_decimals(self, count: int) -> None:
        schedule = amounts(make_plan(total_amount=D("1000.00"), installment_count=count))

        assert all(amount.as_tuple().exponent == -2 for amount in schedule)
        assert all(isinstance(amount, Decimal) for amount in schedule)


# =============================================================================
# Months, numbering and year rollover
# =============================================================================
class TestSchedule:
    def test_numbering_and_count(self) -> None:
        schedule = build_schedule(make_plan())

        assert [item.number for item in schedule] == [1, 2, 3, 4, 5, 6]
        assert {item.count for item in schedule} == {6}
        assert schedule[2].label == "3/6"

    def test_months_roll_over_the_year(self) -> None:
        plan = make_plan(first_installment_month=date(2026, 11, 1), installment_count=6)

        assert months(plan) == [
            date(2026, 11, 1),
            date(2026, 12, 1),
            date(2027, 1, 1),
            date(2027, 2, 1),
            date(2027, 3, 1),
            date(2027, 4, 1),
        ]
        assert plan.last_installment_month == date(2027, 4, 1)

    def test_single_installment_in_december_stays_in_the_same_year(self) -> None:
        plan = make_plan(first_installment_month=date(2026, 12, 1), installment_count=1)

        assert months(plan) == [date(2026, 12, 1)]

    def test_december_start_moves_to_january_of_next_year(self) -> None:
        plan = make_plan(first_installment_month=date(2026, 12, 1), installment_count=2)

        assert months(plan) == [date(2026, 12, 1), date(2027, 1, 1)]

    def test_plan_spanning_several_years(self) -> None:
        plan = make_plan(first_installment_month=date(2026, 3, 1), installment_count=24)

        assert plan.last_installment_month == date(2028, 2, 1)
        assert len({month.year for month in months(plan)}) == 3

    def test_maximum_installment_count(self) -> None:
        plan = make_plan(
            first_installment_month=date(2026, 1, 1), installment_count=MAX_INSTALLMENT_COUNT
        )

        assert plan.last_installment_month == date(2035, 12, 1)
        assert sum(amounts(plan)) == plan.financed_total

    def test_months_are_consecutive_and_first_day(self) -> None:
        schedule_months = months(make_plan(installment_count=36))

        assert all(month.day == 1 for month in schedule_months)
        assert schedule_months == sorted(set(schedule_months))

    def test_installments_are_immutable(self) -> None:
        installment = build_schedule(make_plan())[0]

        with pytest.raises(ValidationError, match="frozen"):
            installment.amount = D("1")  # type: ignore[misc]


# =============================================================================
# Installment billed in a given month (computed installment number)
# =============================================================================
class TestInstallmentForMonth:
    @pytest.fixture
    def plan(self) -> InstallmentPlan:
        # Nov 2026 .. Apr 2027
        return make_plan(total_amount=D("100.00"), installment_count=6)

    def test_before_first_month_returns_none(self, plan: InstallmentPlan) -> None:
        assert installment_for_month(plan, date(2026, 10, 31)) is None

    def test_first_month(self, plan: InstallmentPlan) -> None:
        installment = installment_for_month(plan, date(2026, 11, 1))

        assert installment == Installment(
            number=1, count=6, month=date(2026, 11, 1), amount=D("16.67")
        )

    def test_any_day_of_the_month_is_accepted(self, plan: InstallmentPlan) -> None:
        installment = installment_for_month(plan, date(2027, 2, 28))

        assert installment is not None
        assert installment.label == "4/6"

    def test_after_year_rollover(self, plan: InstallmentPlan) -> None:
        installment = installment_for_month(plan, date(2027, 1, 15))

        assert installment is not None
        assert installment.number == 3

    def test_last_month(self, plan: InstallmentPlan) -> None:
        installment = installment_for_month(plan, date(2027, 4, 30))

        assert installment is not None
        assert installment.label == "6/6"
        assert installment.amount == D("16.66")

    def test_finished_plan_returns_none(self, plan: InstallmentPlan) -> None:
        assert installment_for_month(plan, date(2027, 5, 1)) is None
        assert installment_for_month(plan, date(2030, 1, 1)) is None


# =============================================================================
# Progress snapshot (billed vs pending, finished plans)
# =============================================================================
class TestProgress:
    @pytest.fixture
    def plan(self) -> InstallmentPlan:
        # 120000.00 financed in 6 x 20000.00, Nov 2026 .. Apr 2027
        return make_plan(interest_rate_pct=D("20"))

    def test_before_start(self, plan: InstallmentPlan) -> None:
        progress = progress_at(plan, date(2026, 10, 15))

        assert progress.billed_count == 0
        assert progress.pending_count == 6
        assert progress.billed_amount == D("0")
        assert progress.pending_amount == D("120000.00")
        assert progress.current is None
        assert not progress.has_started
        assert not progress.is_finished

    def test_first_month(self, plan: InstallmentPlan) -> None:
        progress = progress_at(plan, date(2026, 11, 20))

        assert progress.billed_count == 1
        assert progress.current is not None
        assert progress.current.number == 1
        assert progress.has_started

    def test_mid_plan_across_year(self, plan: InstallmentPlan) -> None:
        progress = progress_at(plan, date(2027, 2, 1))

        assert progress.billed_count == 4
        assert progress.pending_count == 2
        assert progress.billed_amount == D("80000.00")
        assert progress.pending_amount == D("40000.00")
        assert progress.current is not None
        assert progress.current.label == "4/6"

    def test_last_installment_month_is_finished(self, plan: InstallmentPlan) -> None:
        progress = progress_at(plan, date(2027, 4, 1))

        assert progress.is_finished
        assert progress.current is not None
        assert progress.current.label == "6/6"

    def test_after_last_installment(self, plan: InstallmentPlan) -> None:
        progress = progress_at(plan, date(2028, 1, 1))

        assert progress.is_finished
        assert progress.current is None
        assert progress.billed_count == 6
        assert progress.billed_amount == D("120000.00")
        assert progress.pending_amount == D("0")

    def test_as_of_month_is_normalized(self, plan: InstallmentPlan) -> None:
        assert progress_at(plan, date(2027, 2, 17)).as_of_month == date(2027, 2, 1)

    def test_billed_plus_pending_is_always_the_financed_total(self) -> None:
        plan = make_plan(total_amount=D("1000.00"), installment_count=7, interest_rate_pct=D("9"))

        for offset in range(-2, 10):
            month = date(2026 + (10 + offset) // 12, (10 + offset) % 12 + 1, 1)
            progress = progress_at(plan, month)

            assert progress.billed_amount + progress.pending_amount == plan.financed_total
            assert progress.billed_count + progress.pending_count == plan.installment_count


# =============================================================================
# split_amount (low-level helper)
# =============================================================================
class TestSplitAmount:
    def test_zero_total_gives_zero_parts(self) -> None:
        assert split_amount(D("0"), 3) == (D("0.00"),) * 3

    @pytest.mark.parametrize("parts", [0, -1])
    def test_rejects_non_positive_parts(self, parts: int) -> None:
        with pytest.raises(ValueError, match="parts"):
            split_amount(D("10"), parts)

    def test_rejects_negative_total(self) -> None:
        with pytest.raises(ValueError, match="negative"):
            split_amount(D("-10"), 2)

    def test_rejects_sub_cent_total(self) -> None:
        with pytest.raises(ValueError, match="sub-cent"):
            split_amount(D("10.001"), 2)

