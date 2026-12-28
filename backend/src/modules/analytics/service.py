"""Real-time analytics use cases and exact Decimal consolidation rules."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from core import clock
from core.errors import ServiceUnavailableError, ValidationDomainError
from core.money import ZERO_AMOUNT, DollarRateType, round_half_up, to_money
from core.months import add_months, first_day_of_month, resolve_month_bounds
from modules.analytics import repository
from modules.analytics.repository import (
    CategoryExpenseRow,
    MonthlyFlowRow,
    PaymentMethodCommitmentRow,
)
from modules.analytics.repository import (
    PaymentMethodExpenseRow as PaymentMethodExpenseRow,
)
from modules.categories import service as categories_service
from modules.rates import service as rates_service
from modules.settings import service as settings_service

MIN_EVOLUTION_MONTHS = 1
MAX_EVOLUTION_MONTHS = 60
DEFAULT_EVOLUTION_MONTHS = 6

MIN_PROJECTION_MONTHS = 1
MAX_PROJECTION_MONTHS = 24
DEFAULT_PROJECTION_MONTHS = 6

FIRST_MONTH_OF_YEAR = 1
LAST_MONTH_OF_YEAR = 12
FIRST_DAY_OF_MONTH = 1
PERCENT_SCALE = Decimal("100")


@dataclass(frozen=True, slots=True)
class MonthlySummary:
    """Live cashflow breakdown for a single month in native currencies and ARS/USD equivalents."""

    mes: date
    categoria_id: int | None
    dolar_referencia: DollarRateType
    cotizacion_usd: Decimal | None
    ingresos_ars: Decimal
    ingresos_usd: Decimal
    gastos_fijos_ars: Decimal
    gastos_fijos_usd: Decimal
    gastos_variables_ars: Decimal
    cuotas_ars: Decimal
    cuotas_usd: Decimal
    total_egresos_ars: Decimal
    total_egresos_usd: Decimal
    sobrante_ars: Decimal
    sobrante_usd: Decimal
    total_ingresos_ars_eq: Decimal | None
    total_egresos_ars_eq: Decimal | None
    sobrante_ars_eq: Decimal | None
    sobrante_usd_eq: Decimal | None


@dataclass(frozen=True, slots=True)
class MonthlyEvolutionPoint:
    """Single month point in the ARS/USD savings evolution series."""

    mes: date
    ingresos_ars: Decimal
    ingresos_usd: Decimal
    gastos_fijos_ars: Decimal
    gastos_fijos_usd: Decimal
    gastos_variables_ars: Decimal
    cuotas_ars: Decimal
    cuotas_usd: Decimal
    egresos_ars: Decimal
    egresos_usd: Decimal
    ahorro_ars: Decimal
    ahorro_usd: Decimal
    cotizacion_usd: Decimal | None
    ahorro_ars_eq: Decimal | None
    ahorro_usd_eq: Decimal | None


@dataclass(frozen=True, slots=True)
class MonthlyEvolution:
    """Contiguous monthly series of incomes, expenses, and savings in ARS and USD."""

    start_month: date
    end_month: date
    months: int
    categoria_id: int | None
    dolar_referencia: DollarRateType
    items: list[MonthlyEvolutionPoint]


@dataclass(frozen=True, slots=True)
class CategoryExpenseItem:
    """Aggregated expenses and share percentage for one category."""

    categoria_id: int
    categoria_nombre: str
    gastos_variables_ars: Decimal
    gastos_fijos_ars: Decimal
    gastos_fijos_usd: Decimal
    cuotas_ars: Decimal
    cuotas_usd: Decimal
    total_ars: Decimal
    total_usd: Decimal
    total_ars_eq: Decimal | None
    porcentaje: Decimal


@dataclass(frozen=True, slots=True)
class CategoryBreakdown:
    """Expense distribution by category for a month or year range."""

    start_month: date
    end_month: date
    dolar_referencia: DollarRateType
    cotizacion_usd: Decimal | None
    total_ars: Decimal
    total_usd: Decimal
    total_ars_eq: Decimal | None
    items: list[CategoryExpenseItem]


@dataclass(frozen=True, slots=True)
class MonthlyPaymentMethodExpenses:
    """Raw monthly expense totals grouped by `medio_pago_id`, paired with honest USD rate."""

    mes: date
    dolar_referencia: DollarRateType
    cotizacion_usd: Decimal | None
    rows: list[PaymentMethodExpenseRow]


@dataclass(frozen=True, slots=True)
class MonthlyPaymentMethodCommitmentsMonth:
    """One month of raw fixed + installment commitments paired with that month's USD rate."""

    mes: date
    cotizacion_usd: Decimal | None
    rows: list[PaymentMethodCommitmentRow]


@dataclass(frozen=True, slots=True)
class MonthlyPaymentMethodCommitments:
    """Contiguous monthly commitments grouped by `medio_pago_id` for projection consumers."""

    start_month: date
    end_month: date
    months: int
    medio_pago_id: int | None
    sin_medio_pago: bool
    dolar_referencia: DollarRateType
    items: list[MonthlyPaymentMethodCommitmentsMonth]


@dataclass(frozen=True, slots=True)
class _ConsolidatedFlow:
    """Internal native + consolidated cashflow totals derived from one `MonthlyFlowRow`."""

    total_egresos_ars: Decimal
    total_egresos_usd: Decimal
    sobrante_ars: Decimal
    sobrante_usd: Decimal
    total_ingresos_ars_eq: Decimal | None
    total_egresos_ars_eq: Decimal | None
    sobrante_ars_eq: Decimal | None
    sobrante_usd_eq: Decimal | None


@dataclass(frozen=True, slots=True)
class _PreparedCategory:
    """Internal category row enriched with native ARS/USD totals prior to sorting and shares."""

    row: CategoryExpenseRow
    total_ars: Decimal
    total_usd: Decimal


def _validate_month_window(
    months: int,
    *,
    min_value: int,
    max_value: int,
    code: str,
) -> int:
    """Validate an integer month-window parameter while rejecting `bool`."""
    if isinstance(months, bool) or not isinstance(months, int):
        raise ValidationDomainError("Parameter 'months' must be an integer.", code=code)
    if months < min_value or months > max_value:
        raise ValidationDomainError(
            f"Parameter 'months' must be between {min_value} and {max_value}.",
            code=code,
        )
    return months


def _validate_optional_category_id(
    session: Session,
    categoria_id: int | None,
) -> int | None:
    """Validate an optional positive `categoria_id` through `categories.service`."""
    if categoria_id is None:
        return None
    if isinstance(categoria_id, bool) or not isinstance(categoria_id, int) or categoria_id < 1:
        raise ValidationDomainError(
            "Parameter 'categoria_id' must be a positive integer.",
            code="invalid_category_id",
        )
    categories_service.ensure_category_exists(session, category_id=categoria_id)
    return categoria_id


def _resolve_month_start(year: int | None, month: int | None, *, current_month: date) -> date:
    """Resolve optional `(year, month)` into a month start using a single captured clock."""
    if year is None and month is None:
        return current_month
    month_start, _ = resolve_month_bounds(year, month)
    return month_start


def _get_current_rate_or_none(
    session: Session,
    *,
    rate_type: DollarRateType,
) -> Decimal | None:
    """Resolve current USD `venta` via `rates.service`, returning `None` if unavailable."""
    try:
        return rates_service.get_current_rate(session, tipo=rate_type).venta
    except ServiceUnavailableError:
        return None


def _convert_to_ars(amount_ars: Decimal, amount_usd: Decimal, rate: Decimal) -> Decimal:
    """Convert an `(ARS, USD)` pair to a 2-decimal ARS equivalent using `ROUND_HALF_UP`."""
    return to_money(amount_ars + round_half_up(amount_usd * rate))


def _compute_consolidated_flow(
    row: MonthlyFlowRow,
    *,
    effective_rate: Decimal | None,
) -> _ConsolidatedFlow:
    """Compute native and consolidated cashflow totals from a single `MonthlyFlowRow`."""
    total_egresos_ars = to_money(row.gastos_fijos_ars + row.gastos_variables_ars + row.cuotas_ars)
    total_egresos_usd = to_money(row.gastos_fijos_usd + row.cuotas_usd)
    sobrante_ars = to_money(row.ingresos_ars - total_egresos_ars)
    sobrante_usd = to_money(row.ingresos_usd - total_egresos_usd)

    if effective_rate is None:
        return _ConsolidatedFlow(
            total_egresos_ars=total_egresos_ars,
            total_egresos_usd=total_egresos_usd,
            sobrante_ars=sobrante_ars,
            sobrante_usd=sobrante_usd,
            total_ingresos_ars_eq=None,
            total_egresos_ars_eq=None,
            sobrante_ars_eq=None,
            sobrante_usd_eq=None,
        )

    total_ingresos_ars_eq = _convert_to_ars(row.ingresos_ars, row.ingresos_usd, effective_rate)
    total_egresos_ars_eq = _convert_to_ars(total_egresos_ars, total_egresos_usd, effective_rate)
    sobrante_ars_eq = to_money(total_ingresos_ars_eq - total_egresos_ars_eq)
    sobrante_usd_eq = round_half_up(sobrante_ars_eq / effective_rate)
    return _ConsolidatedFlow(
        total_egresos_ars=total_egresos_ars,
        total_egresos_usd=total_egresos_usd,
        sobrante_ars=sobrante_ars,
        sobrante_usd=sobrante_usd,
        total_ingresos_ars_eq=total_ingresos_ars_eq,
        total_egresos_ars_eq=total_egresos_ars_eq,
        sobrante_ars_eq=sobrante_ars_eq,
        sobrante_usd_eq=sobrante_usd_eq,
    )


def _resolve_category_period(
    *,
    year: int | None,
    month: int | None,
    current_month: date,
) -> tuple[date, date]:
    """Resolve optional `(year, month)` category filters into inclusive `[start, end]` months.

    - Both omitted: current ART month.
    - `year` + `month`: that specific month.
    - `year` only: full Jan-Dec for past/future years, or Jan-current month (YTD) for current year
      so future fixed expenses/installments do not distort current-year category shares.
    """
    if year is None and month is None:
        return current_month, current_month

    if year is None:
        raise ValidationDomainError(
            "Parameter 'month' requires 'year'.",
            code="incomplete_month_filter",
        )

    if month is not None:
        month_start, _ = resolve_month_bounds(year, month)
        return month_start, month_start

    if year < clock.MIN_CALENDAR_YEAR or year > clock.MAX_CALENDAR_YEAR:
        raise ValidationDomainError(
            f"Filter year must be between {clock.MIN_CALENDAR_YEAR} and {clock.MAX_CALENDAR_YEAR}.",
            code="invalid_month_filter",
        )

    start_month = date(year, FIRST_MONTH_OF_YEAR, FIRST_DAY_OF_MONTH)
    end_month = (
        current_month
        if year == current_month.year
        else date(year, LAST_MONTH_OF_YEAR, FIRST_DAY_OF_MONTH)
    )
    return start_month, end_month


def _compute_share_percentage(part: Decimal, total: Decimal) -> Decimal:
    """Compute a 2-decimal percentage share safely (`0.00` when `total <= 0`)."""
    if total <= ZERO_AMOUNT:
        return ZERO_AMOUNT
    return round_half_up((part * PERCENT_SCALE) / total)


def get_monthly_summary(
    session: Session,
    *,
    year: int | None = None,
    month: int | None = None,
    categoria_id: int | None = None,
) -> MonthlySummary:
    """Return the live financial summary for one calendar month (defaults to current ART month).

    Current/future months use the live/cached reference USD rate; past months honestly use only
    their own calendar month's closing snapshot (or `None` when none was recorded). When
    `categoria_id` is set, only expenses for that category are aggregated and incomes stay `0.00`.
    """
    current_month = first_day_of_month(clock.today_art())
    target_month = _resolve_month_start(year, month, current_month=current_month)
    validated_category_id = _validate_optional_category_id(session, categoria_id)
    rate_type: DollarRateType = settings_service.get_reference_dollar(session)

    # Resolve live rate before running analytics SQL to avoid holding read queries across HTTP I/O.
    live_rate = (
        _get_current_rate_or_none(session, rate_type=rate_type)
        if target_month >= current_month
        else None
    )
    rows = repository.fetch_monthly_flows(
        session,
        start_month=target_month,
        end_month=target_month,
        rate_type=rate_type,
        categoria_id=validated_category_id,
    )
    if not rows:
        raise RuntimeError(f"Analytics flow query returned no row for {target_month.isoformat()}.")
    row = rows[0]

    effective_rate = live_rate if target_month >= current_month else row.cotizacion_usd
    flow = _compute_consolidated_flow(row, effective_rate=effective_rate)

    return MonthlySummary(
        mes=target_month,
        categoria_id=validated_category_id,
        dolar_referencia=rate_type,
        cotizacion_usd=effective_rate,
        ingresos_ars=row.ingresos_ars,
        ingresos_usd=row.ingresos_usd,
        gastos_fijos_ars=row.gastos_fijos_ars,
        gastos_fijos_usd=row.gastos_fijos_usd,
        gastos_variables_ars=row.gastos_variables_ars,
        cuotas_ars=row.cuotas_ars,
        cuotas_usd=row.cuotas_usd,
        total_egresos_ars=flow.total_egresos_ars,
        total_egresos_usd=flow.total_egresos_usd,
        sobrante_ars=flow.sobrante_ars,
        sobrante_usd=flow.sobrante_usd,
        total_ingresos_ars_eq=flow.total_ingresos_ars_eq,
        total_egresos_ars_eq=flow.total_egresos_ars_eq,
        sobrante_ars_eq=flow.sobrante_ars_eq,
        sobrante_usd_eq=flow.sobrante_usd_eq,
    )


def get_monthly_evolution(
    session: Session,
    *,
    months: int = DEFAULT_EVOLUTION_MONTHS,
    year: int | None = None,
    month: int | None = None,
    categoria_id: int | None = None,
) -> MonthlyEvolution:
    """Return a contiguous monthly ARS/USD series ending at `(year, month)`.

    When `categoria_id` is set, only expenses for that category are aggregated and incomes are
    omitted (`0.00`).
    """
    validated_months = _validate_month_window(
        months,
        min_value=MIN_EVOLUTION_MONTHS,
        max_value=MAX_EVOLUTION_MONTHS,
        code="invalid_evolution_months",
    )
    current_month = first_day_of_month(clock.today_art())
    end_month = _resolve_month_start(year, month, current_month=current_month)
    start_month = add_months(end_month, -(validated_months - 1))
    if start_month.year < clock.MIN_CALENDAR_YEAR:
        raise ValidationDomainError(
            f"Evolution start month cannot precede year {clock.MIN_CALENDAR_YEAR}.",
            code="invalid_month_filter",
        )

    validated_category_id = _validate_optional_category_id(session, categoria_id)
    rate_type: DollarRateType = settings_service.get_reference_dollar(session)
    live_rate = (
        _get_current_rate_or_none(session, rate_type=rate_type)
        if end_month >= current_month
        else None
    )
    rows = repository.fetch_monthly_flows(
        session,
        start_month=start_month,
        end_month=end_month,
        rate_type=rate_type,
        categoria_id=validated_category_id,
    )

    items: list[MonthlyEvolutionPoint] = []
    for row in rows:
        # Past months strictly use their own closing snapshot (`None` if absent).
        effective_rate = live_rate if row.mes >= current_month else row.cotizacion_usd
        flow = _compute_consolidated_flow(row, effective_rate=effective_rate)

        items.append(
            MonthlyEvolutionPoint(
                mes=row.mes,
                ingresos_ars=row.ingresos_ars,
                ingresos_usd=row.ingresos_usd,
                gastos_fijos_ars=row.gastos_fijos_ars,
                gastos_fijos_usd=row.gastos_fijos_usd,
                gastos_variables_ars=row.gastos_variables_ars,
                cuotas_ars=row.cuotas_ars,
                cuotas_usd=row.cuotas_usd,
                egresos_ars=flow.total_egresos_ars,
                egresos_usd=flow.total_egresos_usd,
                ahorro_ars=flow.sobrante_ars,
                ahorro_usd=flow.sobrante_usd,
                cotizacion_usd=effective_rate,
                ahorro_ars_eq=flow.sobrante_ars_eq,
                ahorro_usd_eq=flow.sobrante_usd_eq,
            )
        )

    return MonthlyEvolution(
        start_month=start_month,
        end_month=end_month,
        months=validated_months,
        categoria_id=validated_category_id,
        dolar_referencia=rate_type,
        items=items,
    )


def get_category_breakdown(
    session: Session,
    *,
    year: int | None = None,
    month: int | None = None,
) -> CategoryBreakdown:
    """Return expenses grouped by category for a month (default current ART) or a full/YTD year.

    Each month's USD expenses are valued in SQL using that month's own closing rate (or live rate
    for current/future months). Single-month responses report `cotizacion_usd`; multi-month ranges
    leave `cotizacion_usd` as `None` because different monthly closing rates apply.
    """
    current_month = first_day_of_month(clock.today_art())
    start_month, end_month = _resolve_category_period(
        year=year,
        month=month,
        current_month=current_month,
    )
    rate_type: DollarRateType = settings_service.get_reference_dollar(session)
    live_rate = (
        _get_current_rate_or_none(session, rate_type=rate_type)
        if end_month >= current_month
        else None
    )

    rows = repository.fetch_category_expenses(
        session,
        start_month=start_month,
        end_month=end_month,
        current_month=current_month,
        rate_type=rate_type,
        live_rate=live_rate,
    )

    single_month_rate: Decimal | None = None
    if start_month == end_month:
        single_month_rate = (
            live_rate
            if start_month >= current_month
            else repository.fetch_month_closing_rate(
                session,
                month_start=start_month,
                rate_type=rate_type,
            )
        )

    prepared = [
        _PreparedCategory(
            row=row,
            total_ars=to_money(row.gastos_variables_ars + row.gastos_fijos_ars + row.cuotas_ars),
            total_usd=to_money(row.gastos_fijos_usd + row.cuotas_usd),
        )
        for row in rows
    ]

    grand_total_ars = sum((entry.total_ars for entry in prepared), start=ZERO_AMOUNT)
    grand_total_usd = sum((entry.total_usd for entry in prepared), start=ZERO_AMOUNT)
    all_categories_valued = all(entry.row.total_ars_eq is not None for entry in prepared)
    grand_total_ars_eq: Decimal | None = (
        sum(
            (entry.row.total_ars_eq for entry in prepared if entry.row.total_ars_eq is not None),
            start=ZERO_AMOUNT,
        )
        if all_categories_valued
        else None
    )

    if all_categories_valued:
        prepared.sort(
            key=lambda entry: (
                -(entry.row.total_ars_eq or ZERO_AMOUNT),
                entry.row.categoria_nombre.lower(),
            )
        )
    else:
        prepared.sort(
            key=lambda entry: (
                -entry.total_ars,
                -entry.total_usd,
                entry.row.categoria_nombre.lower(),
            )
        )

    items: list[CategoryExpenseItem] = []
    for entry in prepared:
        row = entry.row
        if (
            grand_total_ars_eq is not None
            and grand_total_ars_eq > ZERO_AMOUNT
            and row.total_ars_eq is not None
        ):
            porcentaje = _compute_share_percentage(row.total_ars_eq, grand_total_ars_eq)
        elif grand_total_ars > ZERO_AMOUNT:
            porcentaje = _compute_share_percentage(entry.total_ars, grand_total_ars)
        else:
            porcentaje = _compute_share_percentage(entry.total_usd, grand_total_usd)

        items.append(
            CategoryExpenseItem(
                categoria_id=row.categoria_id,
                categoria_nombre=row.categoria_nombre,
                gastos_variables_ars=row.gastos_variables_ars,
                gastos_fijos_ars=row.gastos_fijos_ars,
                gastos_fijos_usd=row.gastos_fijos_usd,
                cuotas_ars=row.cuotas_ars,
                cuotas_usd=row.cuotas_usd,
                total_ars=entry.total_ars,
                total_usd=entry.total_usd,
                total_ars_eq=row.total_ars_eq,
                porcentaje=porcentaje,
            )
        )

    return CategoryBreakdown(
        start_month=start_month,
        end_month=end_month,
        dolar_referencia=rate_type,
        cotizacion_usd=single_month_rate,
        total_ars=grand_total_ars,
        total_usd=grand_total_usd,
        total_ars_eq=grand_total_ars_eq,
        items=items,
    )


def get_monthly_expenses_by_payment_method(
    session: Session,
    *,
    year: int | None = None,
    month: int | None = None,
) -> MonthlyPaymentMethodExpenses:
    """Return raw single-month expenses by `medio_pago_id` with honest reference USD valuation."""
    current_month = first_day_of_month(clock.today_art())
    target_month = _resolve_month_start(year, month, current_month=current_month)
    rate_type: DollarRateType = settings_service.get_reference_dollar(session)

    # Resolve live FX before opening analytics SQL queries to avoid holding reads across HTTP I/O.
    effective_rate = (
        _get_current_rate_or_none(session, rate_type=rate_type)
        if target_month >= current_month
        else repository.fetch_month_closing_rate(
            session,
            month_start=target_month,
            rate_type=rate_type,
        )
    )
    rows = repository.fetch_expenses_by_payment_method(session, month_start=target_month)
    return MonthlyPaymentMethodExpenses(
        mes=target_month,
        dolar_referencia=rate_type,
        cotizacion_usd=effective_rate,
        rows=rows,
    )


def get_future_commitments_by_payment_method(
    session: Session,
    *,
    year: int | None = None,
    month: int | None = None,
    months: int = DEFAULT_PROJECTION_MONTHS,
    medio_pago_id: int | None = None,
    sin_medio_pago: bool = False,
) -> MonthlyPaymentMethodCommitments:
    """Return contiguous monthly fixed + installment commitments by `medio_pago_id`."""
    validated_months = _validate_month_window(
        months,
        min_value=MIN_PROJECTION_MONTHS,
        max_value=MAX_PROJECTION_MONTHS,
        code="invalid_projection_months",
    )
    if sin_medio_pago and medio_pago_id is not None:
        raise ValidationDomainError(
            "Parameters 'medio_pago_id' and 'sin_medio_pago=true' cannot be combined.",
            code="conflicting_payment_method_filter",
        )
    if medio_pago_id is not None and (
        isinstance(medio_pago_id, bool) or not isinstance(medio_pago_id, int) or medio_pago_id < 1
    ):
        raise ValidationDomainError(
            "Parameter 'medio_pago_id' must be a positive integer.",
            code="invalid_payment_method_id",
        )

    current_month = first_day_of_month(clock.today_art())
    start_month = _resolve_month_start(year, month, current_month=current_month)
    end_month = add_months(start_month, validated_months - 1)
    if end_month.year > clock.MAX_CALENDAR_YEAR:
        raise ValidationDomainError(
            f"Projection end month cannot exceed year {clock.MAX_CALENDAR_YEAR}.",
            code="invalid_month_filter",
        )

    rate_type: DollarRateType = settings_service.get_reference_dollar(session)
    live_rate = (
        _get_current_rate_or_none(session, rate_type=rate_type)
        if end_month >= current_month
        else None
    )
    raw_rows = repository.fetch_commitments_by_payment_method(
        session,
        start_month=start_month,
        end_month=end_month,
        rate_type=rate_type,
        medio_pago_id=medio_pago_id,
        sin_medio_pago=sin_medio_pago,
    )

    grouped: dict[date, list[PaymentMethodCommitmentRow]] = {}
    for row in raw_rows:
        grouped.setdefault(row.mes, []).append(row)

    items: list[MonthlyPaymentMethodCommitmentsMonth] = []
    for month_offset in range(validated_months):
        target_month = add_months(start_month, month_offset)
        month_rows = grouped.get(target_month, [])
        closing_rate = month_rows[0].cotizacion_usd if month_rows else None
        effective_rate = live_rate if target_month >= current_month else closing_rate
        items.append(
            MonthlyPaymentMethodCommitmentsMonth(
                mes=target_month,
                cotizacion_usd=effective_rate,
                rows=[row for row in month_rows if row.has_commitment],
            )
        )

    return MonthlyPaymentMethodCommitments(
        start_month=start_month,
        end_month=end_month,
        months=validated_months,
        medio_pago_id=medio_pago_id,
        sin_medio_pago=sin_medio_pago,
        dolar_referencia=rate_type,
        items=items,
    )
