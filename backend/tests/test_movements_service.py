"""Seed AAA tests for T2.2 movement business rules (positive Decimal amounts and ART dates)."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from sqlalchemy.orm import Session

from core import clock
from core.clock import ensure_aware_art
from core.errors import ValidationDomainError
from modules.categories import service as categories_service
from modules.movements import repository, service
from modules.movements.models import VariableExpense


def test_create_variable_expense_non_positive_amount_raises_validation_error() -> None:
    # Arrange: use a zero monetary amount on an unbound session (must fail before touching the DB).
    session = Session()
    non_positive_amount = Decimal("0.00")

    # Act & Assert: amounts <= 0 are rejected immediately with a clear domain validation error.
    with pytest.raises(ValidationDomainError) as exc_info:
        service.create_variable_expense(
            session,
            categoria_id=1,
            monto=non_positive_amount,
        )

    assert exc_info.value.code == "invalid_amount"


def test_create_variable_expense_omitted_date_defaults_to_today_art(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange: 2026-12-12 01:30 UTC is still 2026-12-11 22:30 in America/Argentina/Buenos_Aires.
    late_night_art = ensure_aware_art(datetime(2026, 12, 12, 1, 30, tzinfo=UTC))
    monkeypatch.setattr(clock, "now_art", lambda: late_night_art)

    monkeypatch.setattr(
        categories_service,
        "ensure_category_active",
        lambda _session, *, category_id: None,
    )

    def _fake_create_expense(
        _session: Session,
        *,
        fecha: date,
        concepto: str | None,
        categoria_id: int,
        monto: Decimal,
        medio_pago_id: int | None = None,
    ) -> VariableExpense:
        return VariableExpense(
            id_gasto_variable=1,
            fecha=fecha,
            concepto=concepto,
            categoria_id=categoria_id,
            medio_pago_id=medio_pago_id,
            monto=monto,
        )

    monkeypatch.setattr(repository, "create_variable_expense", _fake_create_expense)

    session = Session()
    committed = False

    def _fake_commit() -> None:
        nonlocal committed
        committed = True

    monkeypatch.setattr(session, "commit", _fake_commit)

    # Act: create a minimal variable expense (only monto + categoria_id, omitting fecha).
    expense = service.create_variable_expense(
        session,
        categoria_id=3,
        monto=Decimal("2500.00"),
    )

    # Assert: omitted fecha resolves to the ART calendar date (Dec 11, not UTC Dec 12).
    assert expense.fecha == date(2026, 12, 11)
    assert expense.monto == Decimal("2500.00")
    assert expense.categoria_id == 3
    assert expense.concepto is None
    assert committed is True
