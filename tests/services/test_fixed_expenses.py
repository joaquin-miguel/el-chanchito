"""Integration tests for fixed expenses (SCD Type 2 versioning) against PostgreSQL."""

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy.orm import Session

from core.exceptions import DomainError, NotFoundError
from domain.schemas import (
    FixedExpenseClose,
    FixedExpenseCreate,
    FixedExpenseUpdateAmount,
)
from services.fixed_expenses import (
    close_fixed_expense,
    list_active_fixed_expenses,
    register_fixed_expense,
    update_fixed_expense_amount,
)
from services.summary import get_monthly_summary

D = Decimal


class TestFixedExpensesService:
    def test_creates_open_ended_subscription_and_lists_it_as_active(
        self, db_session: Session
    ) -> None:
        created = register_fixed_expense(
            db_session,
            FixedExpenseCreate(
                concept="Spotify",
                category="suscripciones",
                amount=D("4500.00"),
                valid_from=date(2026, 1, 1),
            ),
        )

        assert created.id > 0
        assert created.category == "Suscripciones"
        assert created.valid_to is None
        active = list_active_fixed_expenses(db_session, as_of=date(2026, 11, 27))
        assert [item.id for item in active] == [created.id]

    def test_rejects_overlapping_validity_for_same_concept(self, db_session: Session) -> None:
        register_fixed_expense(
            db_session,
            FixedExpenseCreate(
                concept="Internet",
                category="Servicios",
                amount=D("25000.00"),
                valid_from=date(2026, 1, 1),
            ),
        )

        with pytest.raises(DomainError, match="superpone"):
            register_fixed_expense(
                db_session,
                FixedExpenseCreate(
                    concept="Internet",
                    category="Servicios",
                    amount=D("30000.00"),
                    valid_from=date(2026, 6, 1),
                ),
            )

    def test_update_amount_applies_scd2_preserving_past_months(self, db_session: Session) -> None:
        original = register_fixed_expense(
            db_session,
            FixedExpenseCreate(
                concept="Plan celular",
                category="Servicios",
                amount=D("15000.00"),
                valid_from=date(2026, 1, 1),
            ),
        )

        updated = update_fixed_expense_amount(
            db_session,
            original.id,
            FixedExpenseUpdateAmount(
                new_amount=D("18500.00"),
                effective_from=date(2026, 12, 1),
            ),
        )

        assert updated.id != original.id
        assert updated.amount == D("18500.00")
        assert updated.valid_from == date(2026, 12, 1)
        assert updated.valid_to is None

        # Past month keeps old price; new month reflects the updated price.
        assert get_monthly_summary(db_session, month=date(2026, 11, 1)).fixed_expenses == D(
            "15000.00"
        )
        assert get_monthly_summary(db_session, month=date(2026, 12, 1)).fixed_expenses == D(
            "18500.00"
        )

    def test_update_amount_on_same_start_date_corrects_in_place(self, db_session: Session) -> None:
        original = register_fixed_expense(
            db_session,
            FixedExpenseCreate(
                concept="Gimnasio",
                category="Salud",
                amount=D("20000.00"),
                valid_from=date(2026, 11, 27),
            ),
        )

        corrected = update_fixed_expense_amount(
            db_session,
            original.id,
            FixedExpenseUpdateAmount(
                new_amount=D("22000.00"),
                effective_from=date(2026, 11, 27),
            ),
        )

        assert corrected.id == original.id
        assert corrected.amount == D("22000.00")

    def test_update_amount_rejects_date_before_current_valid_from(
        self, db_session: Session
    ) -> None:
        original = register_fixed_expense(
            db_session,
            FixedExpenseCreate(
                concept="Alquiler",
                category="Vivienda",
                amount=D("300000.00"),
                valid_from=date(2026, 6, 1),
            ),
        )

        with pytest.raises(DomainError, match="anterior"):
            update_fixed_expense_amount(
                db_session,
                original.id,
                FixedExpenseUpdateAmount(
                    new_amount=D("350000.00"),
                    effective_from=date(2026, 5, 31),
                ),
            )

    def test_close_stops_counting_in_following_month_and_keeps_history(
        self, db_session: Session
    ) -> None:
        sub = register_fixed_expense(
            db_session,
            FixedExpenseCreate(
                concept="Netflix",
                category="Suscripciones",
                amount=D("12000.00"),
                valid_from=date(2026, 1, 1),
            ),
        )

        closed = close_fixed_expense(
            db_session,
            sub.id,
            FixedExpenseClose(valid_to=date(2026, 11, 30)),
        )

        assert closed.valid_to == date(2026, 11, 30)
        assert get_monthly_summary(db_session, month=date(2026, 11, 1)).fixed_expenses == D(
            "12000.00"
        )
        assert get_monthly_summary(db_session, month=date(2026, 12, 1)).fixed_expenses == D("0.00")
        assert list_active_fixed_expenses(db_session, as_of=date(2026, 12, 1)) == []

    def test_raises_not_found_for_unknown_id_or_category(self, db_session: Session) -> None:
        with pytest.raises(NotFoundError):
            register_fixed_expense(
                db_session,
                FixedExpenseCreate(concept="X", category="Inexistente", amount=D("100")),
            )
        with pytest.raises(NotFoundError):
            close_fixed_expense(db_session, 999_999, FixedExpenseClose(valid_to=date(2026, 11, 27)))
