"""Seed AAA tests for pure monthly budget evaluation, projection, and FX honesty."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from modules.budgets.domain import (
    BudgetTarget,
    MonthlyExpenseSnapshot,
    compute_month_progress_window,
    evaluate_budget,
)


def test_evaluate_budget_projects_current_month_extrapolating_only_variables() -> None:
    # Arrange: day 15 of a 30-day month; 500k committed (fixed + installments) + 300k variable.
    target = BudgetTarget(monto=Decimal("1000000.00"), moneda="ARS")
    expenses = MonthlyExpenseSnapshot(
        gastos_fijos_ars=Decimal("400000.00"),
        cuotas_ars=Decimal("100000.00"),
        gastos_variables_ars=Decimal("300000.00"),
    )
    window = compute_month_progress_window(
        target_month=date(2026, 6, 1),
        today=date(2026, 6, 15),
    )

    # Act: evaluate current-month consumption, alert status, projection, and daily allowance.
    result = evaluate_budget(target, expenses, window=window, usd_rate=Decimal("1250.0000"))

    # Assert: exact 80% enters warning, projection extrapolates only variables (500k + 600k = 1.1M),
    # and remaining 200k is split across the 16 inclusive remaining days (days 15..30).
    assert result.tope_ars_eq == Decimal("1000000.00")
    assert result.tope_usd_eq == Decimal("800.00")
    assert result.gastado_ars_eq == Decimal("800000.00")
    assert result.comprometido_ars_eq == Decimal("500000.00")
    assert result.restante_ars_eq == Decimal("200000.00")
    assert result.porcentaje_usado == Decimal("80.00")
    assert result.estado == "warning"
    assert result.proyeccion_cierre_ars_eq == Decimal("1100000.00")
    assert result.proyeccion_porcentaje == Decimal("110.00")
    assert result.proyeccion_excede_tope is True
    assert result.margen_diario_ars_eq == Decimal("12500.00")


def test_evaluate_budget_usd_cap_closed_month_and_missing_rate_stays_honest() -> None:
    # Arrange: USD 20 cap with USD 15 spent on a closed past month (no extrapolation expected).
    target = BudgetTarget(monto=Decimal("20.00"), moneda="USD")
    expenses = MonthlyExpenseSnapshot(gastos_fijos_usd=Decimal("15.00"))
    closed_window = compute_month_progress_window(
        target_month=date(2026, 10, 1),
        today=date(2026, 12, 20),
    )

    # Act: evaluate first with that month's closing rate and then with no FX snapshot available.
    valued = evaluate_budget(
        target,
        expenses,
        window=closed_window,
        usd_rate=Decimal("1300.0000"),
    )
    unvalued = evaluate_budget(
        target,
        expenses,
        window=closed_window,
        usd_rate=None,
    )

    # Assert: closed month omits projection; missing FX marks status unavailable instead of zeroing.
    assert valued.tope_ars_eq == Decimal("26000.00")
    assert valued.tope_usd_eq == Decimal("20.00")
    assert valued.gastado_ars_eq == Decimal("19500.00")
    assert valued.porcentaje_usado == Decimal("75.00")
    assert valued.estado == "ok"
    assert valued.proyeccion_cierre_ars_eq is None
    assert valued.margen_diario_ars_eq is None

    assert unvalued.estado == "unavailable"
    assert unvalued.tope_ars_eq is None
    assert unvalued.tope_usd_eq == Decimal("20.00")
    assert unvalued.gastado_ars_eq is None
    assert unvalued.porcentaje_usado is None


def test_evaluate_budget_exceeded_by_one_cent_without_fx_clamps_daily_margin_to_zero() -> None:
    # Arrange: pure ARS budget exceeded by 1 cent even though no USD rate is available.
    target = BudgetTarget(monto=Decimal("100000.00"), moneda="ARS")
    expenses = MonthlyExpenseSnapshot(gastos_variables_ars=Decimal("100000.01"))
    window = compute_month_progress_window(
        target_month=date(2026, 12, 1),
        today=date(2026, 12, 20),
    )

    # Act: evaluate without USD rate (valid because both cap and expenses are pure ARS).
    result = evaluate_budget(target, expenses, window=window, usd_rate=None)

    # Assert: exact comparison marks `exceeded` despite 100.00% rounding and clamps margin to 0.00.
    assert result.estado == "exceeded"
    assert result.porcentaje_usado == Decimal("100.00")
    assert result.restante_ars_eq == Decimal("-0.01")
    assert result.margen_diario_ars_eq == Decimal("0.00")
