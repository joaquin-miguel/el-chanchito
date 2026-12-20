"""Pure monthly budget evaluation and month-end projection engine (zero DB/HTTP coupling)."""

from __future__ import annotations

import calendar
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Literal

from core import clock
from core.errors import ValidationDomainError
from core.money import (
    ZERO_AMOUNT,
    CurrencyCode,
    MoneyInput,
    round_half_up,
    to_money,
    validate_currency,
    validate_positive_money,
    validate_positive_rate,
)
from core.months import ensure_month_start, first_day_of_month

BudgetAlertStatus = Literal["ok", "warning", "exceeded", "unavailable"]

WARNING_THRESHOLD_PCT = Decimal("80.00")
PERCENT_SCALE = Decimal("100")


def _validate_non_negative_money(raw_amount: MoneyInput, *, field_name: str) -> Decimal:
    """Parse a 2-decimal monetary total and reject negative values."""
    try:
        amount = to_money(raw_amount)
    except (TypeError, ValueError) as exc:
        raise ValidationDomainError(str(exc), code="invalid_amount") from exc
    if amount < ZERO_AMOUNT:
        raise ValidationDomainError(
            f"'{field_name}' cannot be negative.",
            code="invalid_amount",
        )
    return amount


@dataclass(frozen=True, slots=True)
class BudgetTarget:
    """Validated monthly spending cap in its native currency (`ARS` or `USD`)."""

    monto: Decimal
    moneda: CurrencyCode = "ARS"

    def __post_init__(self) -> None:
        object.__setattr__(self, "monto", validate_positive_money(self.monto, field_name="monto"))
        object.__setattr__(self, "moneda", validate_currency(self.moneda))


@dataclass(frozen=True, slots=True)
class MonthlyExpenseSnapshot:
    """Actual expenses for a month split between committed (fixed/installments) and variable."""

    gastos_variables_ars: Decimal = ZERO_AMOUNT
    gastos_fijos_ars: Decimal = ZERO_AMOUNT
    gastos_fijos_usd: Decimal = ZERO_AMOUNT
    cuotas_ars: Decimal = ZERO_AMOUNT
    cuotas_usd: Decimal = ZERO_AMOUNT

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "gastos_variables_ars",
            _validate_non_negative_money(
                self.gastos_variables_ars, field_name="gastos_variables_ars"
            ),
        )
        object.__setattr__(
            self,
            "gastos_fijos_ars",
            _validate_non_negative_money(self.gastos_fijos_ars, field_name="gastos_fijos_ars"),
        )
        object.__setattr__(
            self,
            "gastos_fijos_usd",
            _validate_non_negative_money(self.gastos_fijos_usd, field_name="gastos_fijos_usd"),
        )
        object.__setattr__(
            self,
            "cuotas_ars",
            _validate_non_negative_money(self.cuotas_ars, field_name="cuotas_ars"),
        )
        object.__setattr__(
            self,
            "cuotas_usd",
            _validate_non_negative_money(self.cuotas_usd, field_name="cuotas_usd"),
        )


@dataclass(frozen=True, slots=True)
class MonthProgressWindow:
    """Calendar day counts for evaluating pace and remaining daily allowance in a month."""

    mes: date
    es_mes_actual: bool
    dias_mes: int
    dias_transcurridos: int
    dias_restantes: int


@dataclass(frozen=True, slots=True)
class BudgetEvaluation:
    """Evaluated budget consumption, alert status, month-end projection, and daily margin."""

    monto_tope: Decimal
    moneda: CurrencyCode
    tope_ars_eq: Decimal | None
    tope_usd_eq: Decimal | None
    gastado_ars: Decimal
    gastado_usd: Decimal
    gastado_ars_eq: Decimal | None
    comprometido_ars_eq: Decimal | None
    variables_ars: Decimal
    restante_ars_eq: Decimal | None
    porcentaje_usado: Decimal | None
    estado: BudgetAlertStatus
    proyeccion_cierre_ars_eq: Decimal | None
    proyeccion_porcentaje: Decimal | None
    proyeccion_excede_tope: bool | None
    margen_diario_ars_eq: Decimal | None


def compute_month_progress_window(*, target_month: date, today: date) -> MonthProgressWindow:
    """Compute elapsed and inclusive remaining days for `target_month` relative to `today` (ART)."""
    validated_today = clock.validate_calendar_date(today, field_name="today")
    normalized_target = ensure_month_start(
        clock.validate_calendar_date(target_month, field_name="target_month")
    )
    current_month = first_day_of_month(validated_today)
    dias_mes = calendar.monthrange(normalized_target.year, normalized_target.month)[1]

    if normalized_target == current_month:
        elapsed = validated_today.day
        # Inclusive of today so day 1 divides by full month length and the last day divides by 1.
        remaining = dias_mes - elapsed + 1
        return MonthProgressWindow(
            mes=normalized_target,
            es_mes_actual=True,
            dias_mes=dias_mes,
            dias_transcurridos=elapsed,
            dias_restantes=remaining,
        )

    if normalized_target < current_month:
        return MonthProgressWindow(
            mes=normalized_target,
            es_mes_actual=False,
            dias_mes=dias_mes,
            dias_transcurridos=dias_mes,
            dias_restantes=0,
        )

    return MonthProgressWindow(
        mes=normalized_target,
        es_mes_actual=False,
        dias_mes=dias_mes,
        dias_transcurridos=0,
        dias_restantes=dias_mes,
    )


def convert_budget_target(
    target: BudgetTarget,
    *,
    usd_rate: Decimal | None,
) -> tuple[Decimal | None, Decimal | None]:
    """Resolve `(tope_ars_eq, tope_usd_eq)` for a budget cap using `usd_rate` when available."""
    validated_rate = (
        validate_positive_rate(usd_rate, field_name="usd_rate") if usd_rate is not None else None
    )

    if target.moneda == "ARS":
        tope_usd_eq = (
            round_half_up(target.monto / validated_rate) if validated_rate is not None else None
        )
        return target.monto, tope_usd_eq

    if validated_rate is None:
        return None, target.monto

    tope_ars_eq = round_half_up(target.monto * validated_rate)
    if tope_ars_eq <= ZERO_AMOUNT:
        return None, target.monto
    return tope_ars_eq, target.monto


def sum_budget_targets_ars_eq(
    targets: Sequence[BudgetTarget],
    *,
    usd_rate: Decimal | None,
) -> Decimal | None:
    """Sum configured category caps in ARS equivalent, returning `None` if any USD cap lacks FX."""
    if not targets:
        return ZERO_AMOUNT

    total = ZERO_AMOUNT
    for target in targets:
        tope_ars_eq, _ = convert_budget_target(target, usd_rate=usd_rate)
        if tope_ars_eq is None:
            return None
        total = to_money(total + tope_ars_eq)
    return total


def _classify_alert_status(
    *,
    gastado_ars_eq: Decimal,
    tope_ars_eq: Decimal,
) -> BudgetAlertStatus:
    """Classify budget usage via exact cross-multiplication to avoid rounding contradictions."""
    if gastado_ars_eq > tope_ars_eq:
        return "exceeded"
    if gastado_ars_eq * PERCENT_SCALE >= tope_ars_eq * WARNING_THRESHOLD_PCT:
        return "warning"
    return "ok"


def evaluate_budget(
    target: BudgetTarget,
    expenses: MonthlyExpenseSnapshot,
    *,
    window: MonthProgressWindow,
    usd_rate: Decimal | None,
) -> BudgetEvaluation:
    """Evaluate a spending cap against monthly expenses with honest FX and smart projection.

    Month-end projection (computed exclusively for the current ART month) treats fixed expenses
    and installments as already 100% committed for the month and extrapolates only variable daily
    spending: `comprometido + round_half_up(variables * dias_mes / dias_transcurridos)`.
    """
    validated_rate = (
        validate_positive_rate(usd_rate, field_name="usd_rate") if usd_rate is not None else None
    )
    tope_ars_eq, tope_usd_eq = convert_budget_target(target, usd_rate=validated_rate)

    comprometido_ars = to_money(expenses.gastos_fijos_ars + expenses.cuotas_ars)
    gastado_ars = to_money(comprometido_ars + expenses.gastos_variables_ars)
    gastado_usd = to_money(expenses.gastos_fijos_usd + expenses.cuotas_usd)

    # Pure ARS spending is exact even when no USD rate exists; unvalued USD stays honestly None.
    if gastado_usd == ZERO_AMOUNT:
        comprometido_ars_eq: Decimal | None = comprometido_ars
        gastado_ars_eq: Decimal | None = gastado_ars
    elif validated_rate is not None:
        usd_ars_eq = round_half_up(gastado_usd * validated_rate)
        comprometido_ars_eq = to_money(comprometido_ars + usd_ars_eq)
        gastado_ars_eq = to_money(comprometido_ars_eq + expenses.gastos_variables_ars)
    else:
        comprometido_ars_eq = None
        gastado_ars_eq = None

    if tope_ars_eq is None or gastado_ars_eq is None or comprometido_ars_eq is None:
        return BudgetEvaluation(
            monto_tope=target.monto,
            moneda=target.moneda,
            tope_ars_eq=tope_ars_eq,
            tope_usd_eq=tope_usd_eq,
            gastado_ars=gastado_ars,
            gastado_usd=gastado_usd,
            gastado_ars_eq=gastado_ars_eq,
            comprometido_ars_eq=comprometido_ars_eq,
            variables_ars=expenses.gastos_variables_ars,
            restante_ars_eq=None,
            porcentaje_usado=None,
            estado="unavailable",
            proyeccion_cierre_ars_eq=None,
            proyeccion_porcentaje=None,
            proyeccion_excede_tope=None,
            margen_diario_ars_eq=None,
        )

    restante_ars_eq = to_money(tope_ars_eq - gastado_ars_eq)
    porcentaje_usado = round_half_up((gastado_ars_eq * PERCENT_SCALE) / tope_ars_eq)
    estado = _classify_alert_status(gastado_ars_eq=gastado_ars_eq, tope_ars_eq=tope_ars_eq)

    proyeccion_cierre_ars_eq: Decimal | None = None
    proyeccion_porcentaje: Decimal | None = None
    proyeccion_excede_tope: bool | None = None
    margen_diario_ars_eq: Decimal | None = None

    if window.es_mes_actual and window.dias_transcurridos > 0 and window.dias_restantes > 0:
        proyeccion_variables = round_half_up(
            (expenses.gastos_variables_ars * Decimal(window.dias_mes))
            / Decimal(window.dias_transcurridos)
        )
        proyeccion_cierre_ars_eq = to_money(comprometido_ars_eq + proyeccion_variables)
        proyeccion_porcentaje = round_half_up(
            (proyeccion_cierre_ars_eq * PERCENT_SCALE) / tope_ars_eq
        )
        proyeccion_excede_tope = proyeccion_cierre_ars_eq > tope_ars_eq
        margen_diario_ars_eq = (
            round_half_up(restante_ars_eq / Decimal(window.dias_restantes))
            if restante_ars_eq > ZERO_AMOUNT
            else ZERO_AMOUNT
        )

    return BudgetEvaluation(
        monto_tope=target.monto,
        moneda=target.moneda,
        tope_ars_eq=tope_ars_eq,
        tope_usd_eq=tope_usd_eq,
        gastado_ars=gastado_ars,
        gastado_usd=gastado_usd,
        gastado_ars_eq=gastado_ars_eq,
        comprometido_ars_eq=comprometido_ars_eq,
        variables_ars=expenses.gastos_variables_ars,
        restante_ars_eq=restante_ars_eq,
        porcentaje_usado=porcentaje_usado,
        estado=estado,
        proyeccion_cierre_ars_eq=proyeccion_cierre_ars_eq,
        proyeccion_porcentaje=proyeccion_porcentaje,
        proyeccion_excede_tope=proyeccion_excede_tope,
        margen_diario_ars_eq=margen_diario_ars_eq,
    )
