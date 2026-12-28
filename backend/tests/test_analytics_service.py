"""Seed AAA tests for T3.4a analytics Decimal math, honest historical FX, and YTD bounds."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from sqlalchemy.orm import Session

from core import clock
from core.clock import ensure_aware_art
from core.errors import NotFoundError
from modules.analytics import repository, service
from modules.analytics.repository import CategoryExpenseRow, MonthlyFlowRow
from modules.analytics.schemas import MonthlyEvolutionResponse
from modules.categories import service as categories_service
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


def test_get_monthly_evolution_with_categoria_id_validates_and_defaults_to_six_months(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange: fix ART date (Dec 2026), stub category existence check, and capture SQL filter args.
    now = ensure_aware_art(datetime(2026, 12, 11, 18, 0, tzinfo=UTC))
    monkeypatch.setattr(clock, "now_art", lambda: now)
    monkeypatch.setattr(settings_service, "get_reference_dollar", lambda _s: "mep")
    monkeypatch.setattr(
        rates_service,
        "get_current_rate",
        lambda _s, **_kw: _fake_quote(Decimal("1200.0000"), now=now),
    )

    validated_ids: list[int] = []
    captured_query: dict[str, object] = {}

    def _fake_ensure_category(_session: Session, *, category_id: int) -> None:
        validated_ids.append(category_id)

    def _fake_flows(
        _session: Session,
        *,
        start_month: date,
        end_month: date,
        rate_type: str,
        categoria_id: int | None = None,
    ) -> list[MonthlyFlowRow]:
        captured_query.update(
            {
                "start_month": start_month,
                "end_month": end_month,
                "rate_type": rate_type,
                "categoria_id": categoria_id,
            }
        )
        return [
            MonthlyFlowRow(
                mes=date(2026, 12, 1),
                ingresos_ars=Decimal("0.00"),
                ingresos_usd=Decimal("0.00"),
                gastos_fijos_ars=Decimal("40000.00"),
                gastos_fijos_usd=Decimal("10.00"),
                gastos_variables_ars=Decimal("80000.00"),
                cuotas_ars=Decimal("20000.00"),
                cuotas_usd=Decimal("0.00"),
                cotizacion_usd=Decimal("1190.0000"),
            )
        ]

    monkeypatch.setattr(categories_service, "ensure_category_exists", _fake_ensure_category)
    monkeypatch.setattr(repository, "fetch_monthly_flows", _fake_flows)

    # Act: request monthly evolution scoped to category 3 using the default window.
    evolution = service.get_monthly_evolution(Session(), categoria_id=3)

    # Assert: default window is 6 months (Jul..Dec 2026), category validated, and incomes stay 0.
    assert validated_ids == [3]
    assert captured_query == {
        "start_month": date(2026, 7, 1),
        "end_month": date(2026, 12, 1),
        "rate_type": "mep",
        "categoria_id": 3,
    }
    assert evolution.months == 6
    assert evolution.categoria_id == 3
    assert len(evolution.items) == 1
    assert evolution.items[0].ingresos_ars == Decimal("0.00")
    assert evolution.items[0].egresos_ars == Decimal("140000.00")
    assert evolution.items[0].egresos_usd == Decimal("10.00")
    # Documented contract: when incomes are omitted, net savings fields equal `-expenses`.
    assert evolution.items[0].ahorro_ars == Decimal("-140000.00")
    assert evolution.items[0].ahorro_usd == Decimal("-10.00")
    assert evolution.items[0].ahorro_ars_eq == Decimal("-152000.00")
    assert evolution.items[0].ahorro_usd_eq == Decimal("-126.67")


def test_get_monthly_summary_rejects_unknown_categoria_id_before_fetching_rates(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange: simulate missing category and guard against calling external FX lookup.
    now = ensure_aware_art(datetime(2026, 12, 11, 18, 0, tzinfo=UTC))
    monkeypatch.setattr(clock, "now_art", lambda: now)

    def _missing_category(_session: Session, *, category_id: int) -> None:
        raise NotFoundError(f"Category {category_id} was not found.", code="category_not_found")

    def _unexpected_rate(_session: Session, **_kw: object) -> RateQuote:
        raise AssertionError("get_current_rate must not run when categoria_id does not exist")

    monkeypatch.setattr(categories_service, "ensure_category_exists", _missing_category)
    monkeypatch.setattr(rates_service, "get_current_rate", _unexpected_rate)

    # Act & Assert: unknown category fails fast with NotFoundError before touching rates or SQL.
    with pytest.raises(NotFoundError) as exc_info:
        service.get_monthly_summary(Session(), categoria_id=999)

    assert exc_info.value.code == "category_not_found"


def test_get_monthly_evolution_exposes_expense_breakdown_matching_totals(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange: 2-month series (Nov closing rate 1100, Dec live rate 1200) with all expense buckets.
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
                mes=date(2026, 11, 1),
                ingresos_ars=Decimal("900000.00"),
                ingresos_usd=Decimal("0.00"),
                gastos_fijos_ars=Decimal("250000.00"),
                gastos_fijos_usd=Decimal("15.00"),
                gastos_variables_ars=Decimal("180000.00"),
                cuotas_ars=Decimal("70000.00"),
                cuotas_usd=Decimal("25.00"),
                cotizacion_usd=Decimal("1100.0000"),
            ),
            MonthlyFlowRow(
                mes=date(2026, 12, 1),
                ingresos_ars=Decimal("1000000.00"),
                ingresos_usd=Decimal("200.00"),
                gastos_fijos_ars=Decimal("300000.00"),
                gastos_fijos_usd=Decimal("20.00"),
                gastos_variables_ars=Decimal("220000.00"),
                cuotas_ars=Decimal("80000.00"),
                cuotas_usd=Decimal("10.00"),
                cotizacion_usd=Decimal("1180.0000"),
            ),
        ],
    )

    # Act: compute the 2-month evolution and validate against the HTTP response schema.
    evolution = service.get_monthly_evolution(Session(), months=2)
    serialized = MonthlyEvolutionResponse.model_validate(evolution)

    # Assert: each month exposes exact native buckets reconciling cent-for-cent with total egress.
    nov_pt, dec_pt = serialized.items
    assert nov_pt.gastos_fijos_ars == Decimal("250000.00")
    assert nov_pt.gastos_fijos_usd == Decimal("15.00")
    assert nov_pt.gastos_variables_ars == Decimal("180000.00")
    assert nov_pt.cuotas_ars == Decimal("70000.00")
    assert nov_pt.cuotas_usd == Decimal("25.00")
    assert (
        nov_pt.gastos_fijos_ars + nov_pt.gastos_variables_ars + nov_pt.cuotas_ars
        == nov_pt.egresos_ars
    )
    assert nov_pt.gastos_fijos_usd + nov_pt.cuotas_usd == nov_pt.egresos_usd

    assert dec_pt.gastos_fijos_ars == Decimal("300000.00")
    assert dec_pt.gastos_fijos_usd == Decimal("20.00")
    assert dec_pt.gastos_variables_ars == Decimal("220000.00")
    assert dec_pt.cuotas_ars == Decimal("80000.00")
    assert dec_pt.cuotas_usd == Decimal("10.00")
    assert (
        dec_pt.gastos_fijos_ars + dec_pt.gastos_variables_ars + dec_pt.cuotas_ars
        == dec_pt.egresos_ars
    )
    assert dec_pt.gastos_fijos_usd + dec_pt.cuotas_usd == dec_pt.egresos_usd


def test_get_monthly_evolution_keeps_native_breakdown_when_past_snapshot_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange: past month (Oct 2026) with mixed ARS+USD expenses, no FX snapshot, and filter.
    now = ensure_aware_art(datetime(2026, 12, 11, 18, 0, tzinfo=UTC))
    monkeypatch.setattr(clock, "now_art", lambda: now)
    monkeypatch.setattr(settings_service, "get_reference_dollar", lambda _s: "mep")
    monkeypatch.setattr(categories_service, "ensure_category_exists", lambda _s, **_kw: None)
    monkeypatch.setattr(
        repository,
        "fetch_monthly_flows",
        lambda _s, **_kw: [
            MonthlyFlowRow(
                mes=date(2026, 10, 1),
                ingresos_ars=Decimal("0.00"),
                ingresos_usd=Decimal("0.00"),
                gastos_fijos_ars=Decimal("50000.00"),
                gastos_fijos_usd=Decimal("12.50"),
                gastos_variables_ars=Decimal("35000.00"),
                cuotas_ars=Decimal("15000.00"),
                cuotas_usd=Decimal("7.50"),
                cotizacion_usd=None,
            )
        ],
    )

    # Act: request 1-month past evolution filtered to category 5.
    evolution = service.get_monthly_evolution(
        Session(),
        months=1,
        year=2026,
        month=10,
        categoria_id=5,
    )

    # Assert: native breakdown stays exact while consolidated equivalents remain honestly None.
    point = evolution.items[0]
    assert point.gastos_fijos_ars == Decimal("50000.00")
    assert point.gastos_fijos_usd == Decimal("12.50")
    assert point.gastos_variables_ars == Decimal("35000.00")
    assert point.cuotas_ars == Decimal("15000.00")
    assert point.cuotas_usd == Decimal("7.50")
    assert point.egresos_ars == Decimal("100000.00")
    assert point.egresos_usd == Decimal("20.00")
    assert point.cotizacion_usd is None
    assert point.ahorro_ars_eq is None
    assert point.ahorro_usd_eq is None
