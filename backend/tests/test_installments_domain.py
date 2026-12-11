"""Seed AAA tests for T3.2 pure installment financing and schedule engine (`domain.py`)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from modules.installments.domain import (
    InstallmentEntry,
    InstallmentTerms,
    build_installment_schedule,
    evaluate_installment_for_month,
)


def test_build_schedule_interest_free_distributes_remainder_cents_first() -> None:
    # Arrange: 100.00 ARS in 3 interest-free installments leaves a 1-cent remainder.
    terms = InstallmentTerms(
        monto_total=Decimal("100.00"),
        cant_cuotas=3,
        mes_primera_cuota=date(2026, 4, 1),
    )

    # Act: build the complete month-by-month installment schedule.
    schedule = build_installment_schedule(terms)

    # Assert: remainder cent goes to installment 1 and the sum equals monto_total exactly.
    assert schedule == (
        InstallmentEntry(numero_cuota=1, mes=date(2026, 4, 1), monto=Decimal("33.34")),
        InstallmentEntry(numero_cuota=2, mes=date(2026, 5, 1), monto=Decimal("33.33")),
        InstallmentEntry(numero_cuota=3, mes=date(2026, 6, 1), monto=Decimal("33.33")),
    )
    assert sum((entry.monto for entry in schedule), start=Decimal("0.00")) == Decimal("100.00")


def test_evaluate_for_month_with_interest_rate_computes_surcharge_and_progress() -> None:
    # Arrange: 1,000.00 ARS purchase with a 15.50% surcharge in 4 installments (total 1,155.00).
    terms = InstallmentTerms(
        monto_total=Decimal("1000.00"),
        cant_cuotas=4,
        mes_primera_cuota=date(2026, 3, 1),
        tasa_interes_pct=Decimal("15.50"),
    )

    # Act: evaluate the purchase on its second installment month (April 2026).
    snapshot = evaluate_installment_for_month(terms, reference_month=date(2026, 4, 1))

    # Assert: surcharge is applied, installment 2 is active, and inclusive progress balances.
    assert snapshot.status == "active"
    assert snapshot.financing_mode == "interest_rate"
    assert snapshot.total_financiado == Decimal("1155.00")
    assert snapshot.recargo_total == Decimal("155.00")
    assert snapshot.mes_ultima_cuota == date(2026, 6, 1)
    assert snapshot.cuota_actual == 2
    assert snapshot.monto_cuota_actual == Decimal("288.75")
    assert snapshot.cuotas_pagadas == 2
    assert snapshot.cuotas_restantes == 2
    assert snapshot.monto_pagado == Decimal("577.50")
    assert snapshot.monto_restante == Decimal("577.50")
    assert snapshot.monto_pagado + snapshot.monto_restante == snapshot.total_financiado


def test_evaluate_for_month_after_last_installment_returns_finished() -> None:
    # Arrange: 6-installment purchase spanning Jan 2026 through Jun 2026.
    terms = InstallmentTerms(
        monto_total=Decimal("60000.00"),
        cant_cuotas=6,
        mes_primera_cuota=date(2026, 1, 1),
    )

    # Act: evaluate one month after the final installment (July 2026).
    snapshot = evaluate_installment_for_month(terms, reference_month=date(2026, 7, 1))

    # Assert: purchase is finished with no active charge and zero remaining balance.
    assert snapshot.status == "finished"
    assert snapshot.mes_ultima_cuota == date(2026, 6, 1)
    assert snapshot.cuota_actual is None
    assert snapshot.monto_cuota_actual is None
    assert snapshot.cuotas_pagadas == 6
    assert snapshot.cuotas_restantes == 0
    assert snapshot.monto_pagado == Decimal("60000.00")
    assert snapshot.monto_restante == Decimal("0.00")
