"""Seed AAA tests for T3.4a analytics Decimal math, honest historical FX, and YTD bounds."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from sqlalchemy.orm import Session

from core import clock
from core.clock import ensure_aware_art
from modules.analytics import repository, service
from modules.analytics.repository import CategoryExpenseRow, MonthlyFlowRow
from modules.rates import service as rates_service
from modules.rates.service import RateQuote
from modules.settings import service as settings_service


def _fake_quote(venta: Decimal, *, now: datetime) -> RateQuote:
    """Build a synthetic `RateQuote` matching `rates.service.get_current_rate`."""
    return RateQuote(
        fecha=now.date(),
        moneda="USD",
        tipo="mep",
        compra=venta - Decimal("5.0000"),
        venta=venta,
        fuente="dolarapi",
        actualizado_en=now,
        source="cache",
        is_fallback=False,
    )


def test_get_monthly_summary_consolidates_ars_and_usd_before_running_sql(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange: fix ART date, MEP rate (1200.0000), and trace call order (rate before SQL query).
    now = ensure_aware_art(datetime(2026, 12, 11, 18, 0, tzinfo=UTC))
    monkeypatch.setattr(clock, "now_art", lambda: now)
    monkeypatch.setattr(settings_service, "get_reference_dollar", lambda _s: "mep")
    call_order: list[str] = []

    def _fake_rate(_session: Session, **_kw: object) -> RateQuote:
        call_order.append("rate")
        return _fake_quote(Decimal("1200.0000"), now=now)

    def _fake_flows(_session: Session, **_kw: object) -> list[MonthlyFlowRow]:
        call_order.append("sql")
        return [
            MonthlyFlowRow(
                mes=date(2026, 12, 1),
                ingresos_ars=Decimal("1000000.00"),
                ingresos_usd=Decimal("500.00"),
                gastos_fijos_ars=Decimal("300000.00"),
                gastos_fijos_usd=Decimal("20.00"),
                gastos_variables_ars=Decimal("200000.00"),
                cuotas_ars=Decimal("100000.00"),
                cuotas_usd=Decimal("30.00"),
                cotizacion_usd=Decimal("1190.0000"),
            )
        ]

    monkeypatch.setattr(rates_service, "get_current_rate", _fake_rate)
    monkeypatch.setattr(repository, "fetch_monthly_flows", _fake_flows)

    # Act: compute the live monthly summary for the current ART month.
    summary = service.get_monthly_summary(Session())

    # Assert: live rate resolves before SQL, and native + consolidated totals match exact math.
    assert call_order == ["rate", "sql"]
    assert summary.mes == date(2026, 12, 1)
    assert summary.dolar_referencia == "mep"
    assert summary.cotizacion_usd == Decimal("1200.0000")
    assert summary.total_egresos_ars == Decimal("600000.00")
    assert summary.total_egresos_usd == Decimal("50.00")
    assert summary.sobrante_ars == Decimal("400000.00")
    assert summary.sobrante_usd == Decimal("450.00")
    assert summary.total_ingresos_ars_eq == Decimal("1600000.00")
    assert summary.total_egresos_ars_eq == Decimal("660000.00")
    assert summary.sobrante_ars_eq == Decimal("940000.00")
    # 940000 / 1200 = 783.3333... -> rounds HALF_UP to 783.33 USD.
    assert summary.sobrante_usd_eq == Decimal("783.33")


def test_get_monthly_evolution_keeps_missing_past_snapshot_as_none_honestly(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange: 3-month series (Oct without snapshot, Nov with snapshot 1100, Dec live 1200).
    now = ensure_aware_art(datetime(2026, 12, 11, 18, 0, tzinfo=UTC))
    monkeypatch.setattr(clock, "now_art", lambda: now)
    monkeypatch.setattr(settings_service, "get_reference_dollar", lambda _s: "mep")
    monkeypatch.setattr(
        rates_service,
        "get_current_rate",
        lambda _s, **_kw: _fake_quote(Decimal("1200.0000"), now=now),
    )
    monkeypatch.setattr(
        repository,
        "fetch_monthly_flows",
        lambda _s, **_kw: [
            MonthlyFlowRow(
                mes=date(2026, 10, 1),
                ingresos_ars=Decimal("500000.00"),
                ingresos_usd=Decimal("100.00"),
                gastos_fijos_ars=Decimal("200000.00"),
                gastos_fijos_usd=Decimal("0.00"),
                gastos_variables_ars=Decimal("0.00"),
                cuotas_ars=Decimal("0.00"),
                cuotas_usd=Decimal("0.00"),
                cotizacion_usd=None,
            ),
            MonthlyFlowRow(
                mes=date(2026, 11, 1),
                ingresos_ars=Decimal("550000.00"),
                ingresos_usd=Decimal("0.00"),
                gastos_fijos_ars=Decimal("0.00"),
                gastos_fijos_usd=Decimal("0.00"),
                gastos_variables_ars=Decimal("0.00"),
                cuotas_ars=Decimal("0.00"),
                cuotas_usd=Decimal("0.00"),
                cotizacion_usd=Decimal("1100.0000"),
            ),
            MonthlyFlowRow(
                mes=date(2026, 12, 1),
                ingresos_ars=Decimal("600000.00"),
                ingresos_usd=Decimal("0.00"),
                gastos_fijos_ars=Decimal("0.00"),
                gastos_fijos_usd=Decimal("0.00"),
                gastos_variables_ars=Decimal("0.00"),
                cuotas_ars=Decimal("0.00"),
                cuotas_usd=Decimal("0.00"),
                cotizacion_usd=Decimal("1190.0000"),
            ),
        ],
    )

    # Act: request a 3-month savings evolution ending in December 2026.
    evolution = service.get_monthly_evolution(Session(), months=3)

    # Assert: Oct stays None (never uses Dec live rate), Nov uses 1100, Dec uses live 1200.
    oct_pt, nov_pt, dec_pt = evolution.items
    assert oct_pt.ahorro_ars == Decimal("300000.00")
    assert oct_pt.ahorro_usd == Decimal("100.00")
    assert oct_pt.cotizacion_usd is None
    assert oct_pt.ahorro_ars_eq is None
    assert oct_pt.ahorro_usd_eq is None

    assert nov_pt.cotizacion_usd == Decimal("1100.0000")
    assert nov_pt.ahorro_usd_eq == Decimal("500.00")

    assert dec_pt.cotizacion_usd == Decimal("1200.0000")
    assert dec_pt.ahorro_usd_eq == Decimal("500.00")


def test_get_category_breakdown_current_year_uses_ytd_and_exact_percentages(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange: mid-year ART date (June 2026) with per-month SQL-valued category totals.
    now = ensure_aware_art(datetime(2026, 6, 15, 15, 0, tzinfo=UTC))
    monkeypatch.setattr(clock, "now_art", lambda: now)
    monkeypatch.setattr(settings_service, "get_reference_dollar", lambda _s: "mep")
    monkeypatch.setattr(
        rates_service,
        "get_current_rate",
        lambda _s, **_kw: _fake_quote(Decimal("1000.0000"), now=now),
    )

    captured_bounds: list[tuple[date, date, date, Decimal | None]] = []

    def _fake_fetch_categories(
        _session: Session,
        *,
        start_month: date,
        end_month: date,
        current_month: date,
        rate_type: str,
        live_rate: Decimal | None,
    ) -> list[CategoryExpenseRow]:
        _ = rate_type
        captured_bounds.append((start_month, end_month, current_month, live_rate))
        return [
            CategoryExpenseRow(
                categoria_id=3,
                categoria_nombre="Comida",
                gastos_variables_ars=Decimal("100000.00"),
                gastos_fijos_ars=Decimal("0.00"),
                gastos_fijos_usd=Decimal("0.00"),
                cuotas_ars=Decimal("0.00"),
                cuotas_usd=Decimal("0.00"),
                total_ars_eq=Decimal("100000.00"),
            ),
            CategoryExpenseRow(
                categoria_id=7,
                categoria_nombre="Suscripciones",
                gastos_variables_ars=Decimal("0.00"),
                gastos_fijos_ars=Decimal("50000.00"),
                gastos_fijos_usd=Decimal("150.00"),
                cuotas_ars=Decimal("0.00"),
                cuotas_usd=Decimal("0.00"),
                total_ars_eq=Decimal("200000.00"),
            ),
        ]

    monkeypatch.setattr(repository, "fetch_category_expenses", _fake_fetch_categories)

    # Act: request annual category breakdown for the current year without specifying `month`.
    breakdown = service.get_category_breakdown(Session(), year=2026)

    # Assert: period caps at June (YTD), multi-month `cotizacion_usd` is None, sorted desc.
    assert captured_bounds == [
        (date(2026, 1, 1), date(2026, 6, 1), date(2026, 6, 1), Decimal("1000.0000"))
    ]
    assert breakdown.start_month == date(2026, 1, 1)
    assert breakdown.end_month == date(2026, 6, 1)
    assert breakdown.cotizacion_usd is None
    assert breakdown.total_ars == Decimal("150000.00")
    assert breakdown.total_usd == Decimal("150.00")
    assert breakdown.total_ars_eq == Decimal("300000.00")
    assert [item.categoria_nombre for item in breakdown.items] == ["Suscripciones", "Comida"]
    assert breakdown.items[0].total_ars_eq == Decimal("200000.00")
    assert breakdown.items[0].porcentaje == Decimal("66.67")
    assert breakdown.items[1].total_ars_eq == Decimal("100000.00")
    assert breakdown.items[1].porcentaje == Decimal("33.33")
