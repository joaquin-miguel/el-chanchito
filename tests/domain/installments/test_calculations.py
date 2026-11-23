from decimal import Decimal

import pytest

from domain.installments import (
    PricingMode,
    split_amount,
)
from tests.domain.installments.helpers import D, amounts, make_plan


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
        plan = make_plan(
            total_amount=D("1000.00"), installment_count=3, interest_rate_pct=D("12.5")
        )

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


# Only combinations that give every installment at least one cent; the infeasible ones
# are covered by TestPlanValidation. Generating them (instead of skipping) keeps the
# report clean: every collected case is a real check.
FEASIBLE = [(total, count) for total in TOTALS for count in COUNTS if total * 100 >= count]


class TestRoundingInvariant:
    @pytest.mark.parametrize(("total", "count"), FEASIBLE)
    @pytest.mark.parametrize("rate", RATES)
    def test_sum_equals_financed_total(self, total: Decimal, count: int, rate: Decimal) -> None:
        plan = make_plan(total_amount=total, installment_count=count, interest_rate_pct=rate)

        schedule = amounts(plan)

        assert sum(schedule) == plan.financed_total
        assert len(schedule) == count

    @pytest.mark.parametrize(("total", "count"), FEASIBLE)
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
