"""Seed AAA tests for payment method monthly summaries, projections, and unassigned filters."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from sqlalchemy.orm import Session

from core import clock
from core.clock import ensure_aware_art
from core.errors import NotFoundError, ValidationDomainError
from core.money import ZERO_AMOUNT
from modules.analytics import repository as analytics_repository
from modules.analytics.repository import PaymentMethodCommitmentRow, PaymentMethodExpenseRow
from modules.movements import service as movements_service
from modules.payment_methods import repository as pm_repository
from modules.payment_methods import service as pm_service
from modules.payment_methods.models import PaymentMethod
from modules.rates import service as rates_service
from modules.rates.service import RateQuote
from modules.settings import service as settings_service


def _fake_quote(venta: Decimal, *, now: datetime) -> RateQuote:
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


def _pm(
    pm_id: int,
    nombre: str,
    tipo: str = "credito",
    *,
    activo: bool = True,
    digits: str | None = None,
) -> PaymentMethod:
    return PaymentMethod(
        id_medio_pago=pm_id,
        nombre=nombre,
        tipo=tipo,
        ultimos_digitos=digits,
        activo=activo,
    )


def _exp(
    pm_id: int | None,
    *,
    var_ars: str = "0.00",
    fix_ars: str = "0.00",
    fix_usd: str = "0.00",
    inst_ars: str = "0.00",
    inst_usd: str = "0.00",
) -> PaymentMethodExpenseRow:
    return PaymentMethodExpenseRow(
        medio_pago_id=pm_id,
        gastos_variables_ars=Decimal(var_ars),
        gastos_fijos_ars=Decimal(fix_ars),
        gastos_fijos_usd=Decimal(fix_usd),
        cuotas_ars=Decimal(inst_ars),
        cuotas_usd=Decimal(inst_usd),
        cantidad_variables=1 if Decimal(var_ars) > ZERO_AMOUNT else 0,
        cantidad_fijos=1
        if (Decimal(fix_ars) > ZERO_AMOUNT or Decimal(fix_usd) > ZERO_AMOUNT)
        else 0,
        cantidad_cuotas=(
            1 if (Decimal(inst_ars) > ZERO_AMOUNT or Decimal(inst_usd) > ZERO_AMOUNT) else 0
        ),
    )


def _comm(
    mes: date,
    pm_id: int | None,
    *,
    fix_ars: str = "0.00",
    fix_usd: str = "0.00",
    inst_ars: str = "0.00",
) -> PaymentMethodCommitmentRow:
    return PaymentMethodCommitmentRow(
        mes=mes,
        cotizacion_usd=None,
        has_commitment=True,
        medio_pago_id=pm_id,
        gastos_fijos_ars=Decimal(fix_ars),
        gastos_fijos_usd=Decimal(fix_usd),
        cuotas_ars=Decimal(inst_ars),
        cuotas_usd=ZERO_AMOUNT,
        cantidad_fijos=1
        if (Decimal(fix_ars) > ZERO_AMOUNT or Decimal(fix_usd) > ZERO_AMOUNT)
        else 0,
        cantidad_cuotas=1 if Decimal(inst_ars) > ZERO_AMOUNT else 0,
    )


def test_get_payment_methods_summary_hydrates_catalog_and_reconciles_with_unassigned(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange: 4 catalog methods (active/inactive, w/ and w/o spend) plus unassigned expenses.
    now = ensure_aware_art(datetime(2026, 12, 20, 15, 0, tzinfo=UTC))
    monkeypatch.setattr(clock, "now_art", lambda: now)
    monkeypatch.setattr(settings_service, "get_reference_dollar", lambda _s: "mep")
    monkeypatch.setattr(
        rates_service,
        "get_current_rate",
        lambda _s, **_kw: _fake_quote(Decimal("1200.0000"), now=now),
    )
    monkeypatch.setattr(
        pm_repository,
        "list_payment_methods",
        lambda _s, *, include_inactive=True: [
            _pm(1, "Visa Galicia", "credito", digits="4821"),
            _pm(2, "Efectivo", "efectivo"),
            _pm(3, "Visa Vieja", "credito", activo=False, digits="1111"),
            _pm(4, "Débito Cerrado", "debito", activo=False),
        ],
    )
    monkeypatch.setattr(
        analytics_repository,
        "fetch_expenses_by_payment_method",
        lambda _s, *, month_start: [
            _exp(1, var_ars="50000.00", fix_ars="100000.00", fix_usd="50.00", inst_ars="30000.00"),
            _exp(3, inst_ars="30000.00"),
            _exp(None, var_ars="30000.00"),
        ],
    )

    # Act: compute the hydrated monthly statement summary.
    summary = pm_service.get_payment_methods_summary(Session())

    # Assert: Visa=240k (80%), Visa Vieja=30k (10%), Efectivo=$0 (0%), Sin asignar=30k (10%).
    assert summary.total_ars == Decimal("240000.00")
    assert summary.total_usd == Decimal("50.00")
    assert summary.total_ars_eq == Decimal("300000.00")
    assert [item.nombre for item in summary.items] == ["Visa Galicia", "Visa Vieja", "Efectivo"]
    assert summary.items[0].total_ars_eq == Decimal("240000.00")
    assert summary.items[0].porcentaje == Decimal("80.00")
    assert summary.items[1].activo is False
    assert summary.sin_asignar.total_ars_eq == Decimal("30000.00")
    assert summary.sin_asignar.porcentaje == Decimal("10.00")


def test_get_payment_methods_projection_keeps_missing_past_fx_honest_and_rejects_unknown_id(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange: Dec 2026 clock; Nov lacks a USD snapshot while Dec uses live MEP 1300.
    now = ensure_aware_art(datetime(2026, 12, 20, 15, 0, tzinfo=UTC))
    monkeypatch.setattr(clock, "now_art", lambda: now)
    monkeypatch.setattr(settings_service, "get_reference_dollar", lambda _s: "mep")
    monkeypatch.setattr(
        rates_service,
        "get_current_rate",
        lambda _s, **_kw: _fake_quote(Decimal("1300.0000"), now=now),
    )
    monkeypatch.setattr(
        pm_repository,
        "list_payment_methods",
        lambda _s, *, include_inactive=True: [
            _pm(1, "Visa Galicia", "credito", digits="4821"),
            _pm(2, "Débito Santander", "debito", digits="1176"),
        ],
    )
    monkeypatch.setattr(
        pm_repository,
        "get_payment_method_by_id",
        lambda _s, *, payment_method_id, for_update=False: None,
    )
    monkeypatch.setattr(
        analytics_repository,
        "fetch_commitments_by_payment_method",
        lambda _s, **_kw: [
            _comm(date(2026, 11, 1), 1, fix_usd="10.00"),
            _comm(date(2026, 11, 1), 2, fix_ars="40000.00"),
            _comm(date(2026, 12, 1), 1, fix_usd="10.00", inst_ars="20000.00"),
        ],
    )

    # Act: project Nov–Dec 2026, then test filtering by an unknown payment method ID.
    projection = pm_service.get_payment_methods_projection(Session(), year=2026, month=11, months=2)

    # Assert: Nov pure-ARS debit stays valued while USD credit stays None; Dec uses live 1300.
    nov, dec = projection.items
    assert nov.cotizacion_usd is None
    assert nov.total_ars_eq is None
    nov_by_id = {entry.medio_pago_id: entry for entry in nov.por_medio}
    assert nov_by_id[2].total_ars_eq == Decimal("40000.00")
    assert nov_by_id[1].total_ars_eq is None
    assert dec.cotizacion_usd == Decimal("1300.0000")
    assert dec.total_ars_eq == Decimal("33000.00")

    with pytest.raises(NotFoundError) as exc_info:
        pm_service.get_payment_methods_projection(Session(), medio_pago_id=999)
    assert exc_info.value.code == "payment_method_not_found"


def test_list_variable_expenses_rejects_combining_medio_pago_id_and_sin_medio_pago() -> None:
    # Arrange: unbound session (conflicting filters must fail before any DB query).
    session = Session()

    # Act & Assert: mutually exclusive filters raise a clear 422 domain error.
    with pytest.raises(ValidationDomainError) as exc_info:
        movements_service.list_variable_expenses(session, medio_pago_id=1, sin_medio_pago=True)
    assert exc_info.value.code == "conflicting_payment_method_filter"
