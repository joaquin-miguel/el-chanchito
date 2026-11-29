"""Pure unit tests for trip currency conversion and monthly savings plan math."""

from datetime import date
from decimal import Decimal

from domain.enums import TripCurrency, TripItemStatus
from domain.trips import (
    PricedTripItem,
    compute_trip_savings_plan,
    months_until_trip,
    resolve_item_ars,
)

D = Decimal


class TestMonthsUntilTrip:
    def test_counts_calendar_months_across_years_and_clamps_past_to_zero(self) -> None:
        assert months_until_trip(date(2027, 3, 15), date(2026, 11, 1)) == 4
        assert months_until_trip(date(2026, 11, 28), date(2026, 11, 1)) == 0
        assert months_until_trip(date(2026, 8, 10), date(2026, 11, 1)) == 0


class TestCurrencyResolution:
    def test_resolves_ars_manual_override_market_and_missing_rates(self) -> None:
        market = {TripCurrency.USD: D("1600.0000"), TripCurrency.EUR: D("1750.0000")}

        assert resolve_item_ars(
            D("50000"), TripCurrency.ARS, manual_rate=None, market_rates=market
        ) == (D("50000.00"), D("1.0000"), False)

        assert resolve_item_ars(
            D("100"), TripCurrency.USD, manual_rate=D("1500.0000"), market_rates=market
        ) == (D("150000.00"), D("1500.0000"), True)

        assert resolve_item_ars(
            D("200"), TripCurrency.EUR, manual_rate=None, market_rates=market
        ) == (D("350000.00"), D("1750.0000"), False)

        assert resolve_item_ars(
            D("500"), TripCurrency.BRL, manual_rate=None, market_rates=market
        ) == (None, None, False)


class TestSavingsPlanCalculation:
    def test_on_track_plan_splits_remaining_across_months_and_valuates_usd(self) -> None:
        items = [
            PricedTripItem(TripItemStatus.PAID, D("400000.00")),
            PricedTripItem(TripItemStatus.RESERVED, D("500000.00")),
            PricedTripItem(TripItemStatus.ESTIMATED, D("300000.00")),
        ]
        plan = compute_trip_savings_plan(
            start_date=date(2027, 3, 15),
            reference_month=date(2026, 11, 1),
            items=items,
            current_monthly_savings_ars=D("300000.00"),
            usd_reference_sell=D("1600.0000"),
        )

        assert plan.total_ars == D("1200000.00")
        assert plan.paid_ars == D("400000.00")
        assert plan.remaining_ars == D("800000.00")
        assert plan.paid_pct == D("33.3")
        assert plan.months_remaining == 4
        assert plan.required_monthly_savings_ars == D("200000.00")
        assert plan.monthly_gap_ars == D("100000.00")
        assert plan.on_track is True
        assert plan.estimated_months_at_current_pace == 3
        assert plan.total_usd == D("750.00")
        assert plan.remaining_usd == D("500.00")
        assert plan.required_monthly_savings_usd == D("125.00")

    def test_deficit_and_non_positive_savings(self) -> None:
        items = [PricedTripItem(TripItemStatus.ESTIMATED, D("600000.00"))]

        short = compute_trip_savings_plan(
            start_date=date(2027, 2, 1),
            reference_month=date(2026, 11, 1),
            items=items,
            current_monthly_savings_ars=D("150000.00"),
        )
        assert short.required_monthly_savings_ars == D("200000.00")
        assert short.monthly_gap_ars == D("-50000.00")
        assert short.on_track is False
        assert short.estimated_months_at_current_pace == 4

        negative = compute_trip_savings_plan(
            start_date=date(2027, 2, 1),
            reference_month=date(2026, 11, 1),
            items=items,
            current_monthly_savings_ars=D("-10000.00"),
        )
        assert negative.on_track is False
        assert negative.estimated_months_at_current_pace is None

    def test_fully_paid_and_zero_months_remaining_edge_cases(self) -> None:
        paid_plan = compute_trip_savings_plan(
            start_date=date(2027, 1, 1),
            reference_month=date(2026, 11, 1),
            items=[PricedTripItem(TripItemStatus.PAID, D("250000.00"))],
            current_monthly_savings_ars=D("0.00"),
        )
        assert paid_plan.remaining_ars == D("0.00")
        assert paid_plan.required_monthly_savings_ars == D("0.00")
        assert paid_plan.on_track is True
        assert paid_plan.estimated_months_at_current_pace == 0

        immediate = compute_trip_savings_plan(
            start_date=date(2026, 11, 20),
            reference_month=date(2026, 11, 1),
            items=[PricedTripItem(TripItemStatus.RESERVED, D("180000.00"))],
            current_monthly_savings_ars=D("100000.00"),
        )
        assert immediate.months_remaining == 0
        assert immediate.required_monthly_savings_ars == D("180000.00")
        assert immediate.on_track is False
