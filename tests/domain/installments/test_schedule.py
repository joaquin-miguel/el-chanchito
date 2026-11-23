from datetime import date

import pytest
from pydantic import ValidationError

from domain.installments import (
    MAX_INSTALLMENT_COUNT,
    Installment,
    InstallmentPlan,
    build_schedule,
    installment_for_month,
    progress_at,
)
from tests.domain.installments.helpers import D, amounts, make_plan, months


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
