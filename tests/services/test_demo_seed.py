"""Tests for the synthetic demo dataset loader & reset (runs inside rolled-back transaction)."""

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy.orm import Session

from core.exceptions import DomainError
from services import demo_seed
from services import summary as summary_service
from services import trips as trips_service

D = Decimal


class TestDemoSeed:
    def test_populates_six_months_and_produces_consistent_summary_and_trip(
        self, db_session: Session
    ) -> None:
        ref_month = date(2026, 11, 1)
        result = demo_seed.seed_demo_data(db_session, reference_month=ref_month)

        assert result.incomes == 9
        assert result.fixed_expense_rows == 7
        assert result.variable_expenses >= 50
        assert result.installment_purchases == 4
        assert result.exchange_rates == 6
        assert result.trips == 1
        assert result.trip_items == 6

        # Current month live summary must show positive ARS and USD activity.
        monthly = summary_service.get_monthly_summary(db_session, month=ref_month)
        assert monthly.income_ars == D("1650000.00")
        assert monthly.income_usd == D("300.00")
        assert monthly.fixed_expenses == D("487000.00")
        assert monthly.fixed_expenses_usd == D("12.00")
        assert monthly.installments > D("0.00")
        assert monthly.installments_usd == D("40.00")
        assert monthly.variable_expenses > D("0.00")
        assert monthly.balance_ars > D("0.00")

        trips = trips_service.list_trips(db_session)
        assert len(trips) == 1
        assert trips[0].start_date == date(2027, 3, 12)

    def test_refuses_to_run_on_non_empty_database_by_default(self, db_session: Session) -> None:
        demo_seed.seed_demo_data(db_session, reference_month=date(2026, 11, 1))

        with pytest.raises(DomainError, match="ya contiene datos"):
            demo_seed.seed_demo_data(db_session, reference_month=date(2026, 11, 1))

    def test_reset_demo_data_replaces_existing_rows_cleanly(self, db_session: Session) -> None:
        ref_month = date(2026, 11, 1)
        demo_seed.seed_demo_data(db_session, reference_month=ref_month)

        result = demo_seed.reset_demo_data(db_session, reference_month=ref_month)

        assert result.incomes == 9
        assert result.fixed_expense_rows == 7
        monthly = summary_service.get_monthly_summary(db_session, month=ref_month)
        assert monthly.income_ars == D("1650000.00")
        assert monthly.fixed_expenses_usd == D("12.00")
        assert monthly.installments_usd == D("40.00")
