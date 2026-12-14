"""Seed AAA tests for T4.1a pure multi-currency trip conversion and savings plan (`domain.py`)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from core.errors import ValidationDomainError
from modules.trips.domain import TripItemValuationInput, build_trip_savings_plan


def test_build_trip_savings_plan_prioritizes_manual_rate_and_computes_achievable_plan() -> None:
    # Arrange: mixed ARS/USD/EUR items across all 3 states; one USD item overrides market rate.
    items = [
        TripItemValuationInput(monto=Decimal("200000.00"), moneda="ARS", estado="pagado"),
        TripItemValuationInput(monto=Decimal("500.00"), moneda="USD", estado="pagado"),
        TripItemValuationInput(
            monto=Decimal("400.00"),
            moneda="USD",
            estado="reservado",
            tipo_cambio_manual=Decimal("1250.0000"),
        ),
        TripItemValuationInput(
            monto=Decimal("300.00"),
            moneda="EUR",
            estado="estimado",
            tipo_cambio_manual=Decimal("1300.0000"),
        ),
    ]

    # Act: evaluate savings plan 4 months ahead against 500,000 ARS monthly savings capacity.
    valuations, plan = build_trip_savings_plan(
        items,
        fecha_inicio=date(2027, 4, 10),
        today=date(2026, 12, 14),
        usd_market_rate=Decimal("1200.0000"),
        capacidad_ahorro_mensual_ars=Decimal("500000.00"),
    )

    # Assert: manual rate beats market on USD, totals split by status, and plan is achievable.
    assert [v.fuente_tipo_cambio for v in valuations] == [
        "native_ars",
        "market_usd",
        "manual",
        "manual",
    ]
    assert [v.monto_ars for v in valuations] == [
        Decimal("200000.00"),
        Decimal("600000.00"),
        Decimal("500000.00"),
        Decimal("390000.00"),
    ]
    assert plan.total_ars == Decimal("1690000.00")
    assert plan.pagado_ars == Decimal("800000.00")
    assert plan.reservado_ars == Decimal("500000.00")
    assert plan.estimado_ars == Decimal("390000.00")
    assert plan.pendiente_ars == Decimal("890000.00")
    assert plan.progreso_pct == Decimal("47.34")
    assert plan.meses_restantes == 4
    assert plan.ahorro_mensual_necesario_ars == Decimal("222500.00")
    assert plan.diferencia_mensual_ars == Decimal("277500.00")
    assert plan.porcentaje_capacidad_usada == Decimal("44.50")
    assert plan.es_alcanzable is True
    assert plan.items_sin_cotizacion == 0


def test_build_trip_savings_plan_flags_unachievable_deficit_and_requires_manual_eur_rate() -> None:
    # Arrange: 900,000 ARS pending over 3 months (300,000/mo needed) vs 200,000 ARS capacity.
    items = [
        TripItemValuationInput(
            monto=Decimal("750.00"),
            moneda="USD",
            estado="estimado",
            tipo_cambio_manual=Decimal("1200.0000"),
        )
    ]

    # Act: evaluate plan with insufficient monthly savings capacity.
    _valuations, plan = build_trip_savings_plan(
        items,
        fecha_inicio=date(2027, 3, 1),
        today=date(2026, 12, 14),
        usd_market_rate=Decimal("1200.0000"),
        capacidad_ahorro_mensual_ars=Decimal("200000.00"),
    )

    # Assert: deficit is flagged clearly and non-USD foreign currencies reject missing manual FX.
    assert plan.meses_restantes == 3
    assert plan.ahorro_mensual_necesario_ars == Decimal("300000.00")
    assert plan.diferencia_mensual_ars == Decimal("-100000.00")
    assert plan.porcentaje_capacidad_usada == Decimal("150.00")
    assert plan.es_alcanzable is False

    with pytest.raises(ValidationDomainError) as exc_info:
        TripItemValuationInput(monto=Decimal("100.00"), moneda="EUR", estado="estimado")
    assert exc_info.value.code == "missing_manual_rate"
