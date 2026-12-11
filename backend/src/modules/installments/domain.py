"""Pure installment schedule, financing precedence, and progress engine (zero DB/HTTP coupling)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from core import clock
from core.errors import ValidationDomainError
from core.money import (
    MONEY_QUANT,
    RATE_QUANT,
    ZERO_AMOUNT,
    CurrencyCode,
    MoneyInput,
    round_half_up,
    to_decimal,
    to_money,
    validate_currency,
    validate_positive_money,
)
from core.months import add_months, ensure_month_start, months_between

MIN_INSTALLMENTS = 1
MAX_INSTALLMENTS = 120
MIN_CALENDAR_HORIZON_MONTHS = 1
MAX_CALENDAR_HORIZON_MONTHS = MAX_INSTALLMENTS
DEFAULT_CALENDAR_HORIZON_MONTHS = 12

RATE_PRECISION = 7
RATE_SCALE = 4
ZERO_RATE = Decimal("0.0000")
MAX_INTEREST_RATE_PCT = Decimal("999.9999")

CENTS_PER_UNIT = Decimal("100")
PERCENT_DIVISOR = Decimal("100")

FinancingMode = Literal["real_installment", "interest_rate", "interest_free"]
InstallmentStatus = Literal["scheduled", "active", "finished"]


def _validate_int_range(
    value: int,
    *,
    min_value: int,
    max_value: int,
    label: str,
    code: str,
) -> int:
    """Validate an integer bound while rejecting `bool` (which subclasses `int`)."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValidationDomainError(f"{label} must be an integer.", code=code)
    if value < min_value or value > max_value:
        raise ValidationDomainError(
            f"{label} must be between {min_value} and {max_value}.",
            code=code,
        )
    return value


def validate_installment_count(cant_cuotas: int) -> int:
    """Validate that installment count is an integer within `[1, 120]`."""
    return _validate_int_range(
        cant_cuotas,
        min_value=MIN_INSTALLMENTS,
        max_value=MAX_INSTALLMENTS,
        label="Installment count 'cant_cuotas'",
        code="invalid_installment_count",
    )


def validate_calendar_horizon(months: int) -> int:
    """Validate that a future calendar horizon falls within `[1, 120]` months."""
    return _validate_int_range(
        months,
        min_value=MIN_CALENDAR_HORIZON_MONTHS,
        max_value=MAX_CALENDAR_HORIZON_MONTHS,
        label="Calendar horizon 'months'",
        code="invalid_calendar_horizon",
    )


def validate_interest_rate_pct(raw_rate: MoneyInput) -> Decimal:
    """Validate a non-negative total surcharge percentage quantized to `NUMERIC(7, 4)`."""
    try:
        parsed = round_half_up(to_decimal(raw_rate), quant=RATE_QUANT)
    except (TypeError, ValueError) as exc:
        raise ValidationDomainError(str(exc), code="invalid_interest_rate") from exc

    if parsed < ZERO_RATE:
        raise ValidationDomainError(
            "Interest rate 'tasa_interes_pct' cannot be negative.",
            code="invalid_interest_rate",
        )
    if parsed > MAX_INTEREST_RATE_PCT:
        raise ValidationDomainError(
            f"Interest rate 'tasa_interes_pct' cannot exceed {MAX_INTEREST_RATE_PCT}.",
            code="interest_rate_exceeds_limit",
        )
    return parsed


def validate_month_start(raw_date: date, *, field_name: str = "mes_primera_cuota") -> date:
    """Validate a pure calendar `date` within supported years falling strictly on day 1."""
    if isinstance(raw_date, datetime):
        raise ValidationDomainError(
            f"Field '{field_name}' must be a calendar date (YYYY-MM-DD), not a datetime.",
            code="invalid_month_start",
        )
    validated = clock.validate_calendar_date(raw_date, field_name=field_name)
    try:
        return ensure_month_start(validated)
    except ValueError as exc:
        raise ValidationDomainError(
            f"Field '{field_name}' must be the first day of a month (YYYY-MM-01).",
            code="invalid_month_start",
        ) from exc


@dataclass(frozen=True, slots=True)
class InstallmentTerms:
    """Validated immutable financing terms for a single installment purchase."""

    monto_total: Decimal
    cant_cuotas: int
    mes_primera_cuota: date
    tasa_interes_pct: Decimal = ZERO_RATE
    monto_cuota_real: Decimal | None = None
    moneda: CurrencyCode = "ARS"

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "monto_total",
            validate_positive_money(self.monto_total, field_name="monto_total"),
        )
        object.__setattr__(self, "cant_cuotas", validate_installment_count(self.cant_cuotas))
        object.__setattr__(
            self,
            "mes_primera_cuota",
            validate_month_start(self.mes_primera_cuota, field_name="mes_primera_cuota"),
        )
        object.__setattr__(
            self,
            "tasa_interes_pct",
            validate_interest_rate_pct(self.tasa_interes_pct),
        )
        object.__setattr__(
            self,
            "monto_cuota_real",
            validate_positive_money(self.monto_cuota_real, field_name="monto_cuota_real")
            if self.monto_cuota_real is not None
            else None,
        )
        object.__setattr__(self, "moneda", validate_currency(self.moneda))


def create_installment_terms(
    *,
    monto_total: MoneyInput,
    cant_cuotas: int,
    mes_primera_cuota: date,
    tasa_interes_pct: MoneyInput = ZERO_RATE,
    monto_cuota_real: MoneyInput | None = None,
    moneda: str = "ARS",
) -> InstallmentTerms:
    """Parse raw numeric/string inputs into validated `InstallmentTerms`."""
    return InstallmentTerms(
        monto_total=validate_positive_money(monto_total, field_name="monto_total"),
        cant_cuotas=cant_cuotas,
        mes_primera_cuota=mes_primera_cuota,
        tasa_interes_pct=validate_interest_rate_pct(tasa_interes_pct),
        monto_cuota_real=(
            validate_positive_money(monto_cuota_real, field_name="monto_cuota_real")
            if monto_cuota_real is not None
            else None
        ),
        moneda=validate_currency(moneda),
    )


@dataclass(frozen=True, slots=True)
class InstallmentEntry:
    """One scheduled installment month and its exact 2-decimal amount."""

    numero_cuota: int
    mes: date
    monto: Decimal


@dataclass(frozen=True, slots=True)
class InstallmentMonthSnapshot:
    """Computed installment state, active charge, and inclusive progress for a reference month."""

    reference_month: date
    status: InstallmentStatus
    financing_mode: FinancingMode
    total_financiado: Decimal
    recargo_total: Decimal
    mes_ultima_cuota: date
    cuota_actual: int | None
    monto_cuota_actual: Decimal | None
    cuotas_pagadas: int
    cuotas_restantes: int
    monto_pagado: Decimal
    monto_restante: Decimal


@dataclass(frozen=True, slots=True)
class FutureCalendarMonth:
    """Aggregated installment commitments for a single month, separated by currency."""

    mes: date
    total_ars: Decimal
    total_usd: Decimal
    cantidad_cuotas: int


def resolve_financing_total(terms: InstallmentTerms) -> tuple[Decimal, FinancingMode]:
    """Compute `(total_financiado, mode)` applying `monto_cuota_real > tasa_interes_pct > 0%`."""
    if terms.monto_cuota_real is not None:
        total = validate_positive_money(
            terms.monto_cuota_real * terms.cant_cuotas,
            field_name="total_financiado",
        )
        return total, "real_installment"

    if terms.tasa_interes_pct > ZERO_RATE:
        surcharge_factor = Decimal("1") + (terms.tasa_interes_pct / PERCENT_DIVISOR)
        total = validate_positive_money(
            round_half_up(terms.monto_total * surcharge_factor),
            field_name="total_financiado",
        )
        return total, "interest_rate"

    return terms.monto_total, "interest_free"


def split_amount_exact(total_amount: MoneyInput, *, parts: int) -> tuple[Decimal, ...]:
    """Split a positive amount into `parts` installments using integer-cent `divmod`.

    Remainder cents go 1 cent at a time to the first `remainder` installments so
    `sum(result) == to_money(total_amount)` with zero cent drift.
    """
    validated_total = validate_positive_money(total_amount, field_name="total_amount")
    validated_parts = validate_installment_count(parts)

    total_cents = int((validated_total * CENTS_PER_UNIT).to_integral_exact())
    base_cents, remainder_cents = divmod(total_cents, validated_parts)

    # Multiplying integer cents by `MONEY_QUANT` preserves exact 2-decimal scale (e.g. `33.00`).
    higher = Decimal(base_cents + 1) * MONEY_QUANT
    lower = Decimal(base_cents) * MONEY_QUANT
    return (higher,) * remainder_cents + (lower,) * (validated_parts - remainder_cents)


def build_installment_schedule(terms: InstallmentTerms) -> tuple[InstallmentEntry, ...]:
    """Generate the full month-by-month schedule of exact installment entries."""
    total_financiado, _ = resolve_financing_total(terms)
    amounts = split_amount_exact(total_financiado, parts=terms.cant_cuotas)
    return tuple(
        InstallmentEntry(
            numero_cuota=index + 1,
            mes=add_months(terms.mes_primera_cuota, index),
            monto=amount,
        )
        for index, amount in enumerate(amounts)
    )


def evaluate_installment_for_month(
    terms: InstallmentTerms,
    *,
    reference_month: date,
) -> InstallmentMonthSnapshot:
    """Compute status, active installment charge, and inclusive progress at `reference_month`."""
    normalized_ref = validate_month_start(reference_month, field_name="reference_month")
    total_financiado, financing_mode = resolve_financing_total(terms)
    amounts = split_amount_exact(total_financiado, parts=terms.cant_cuotas)
    offset = months_between(terms.mes_primera_cuota, normalized_ref)

    if offset < 0:
        status: InstallmentStatus = "scheduled"
        cuota_actual: int | None = None
        monto_cuota_actual: Decimal | None = None
        cuotas_pagadas = 0
    elif offset >= terms.cant_cuotas:
        status = "finished"
        cuota_actual = None
        monto_cuota_actual = None
        cuotas_pagadas = terms.cant_cuotas
    else:
        status = "active"
        cuota_actual = offset + 1
        monto_cuota_actual = amounts[offset]
        # Inclusive progress: the active month's installment counts as elapsed for that month.
        cuotas_pagadas = cuota_actual

    monto_pagado = sum(amounts[:cuotas_pagadas], start=ZERO_AMOUNT)
    return InstallmentMonthSnapshot(
        reference_month=normalized_ref,
        status=status,
        financing_mode=financing_mode,
        total_financiado=total_financiado,
        recargo_total=to_money(total_financiado - terms.monto_total),
        mes_ultima_cuota=add_months(terms.mes_primera_cuota, terms.cant_cuotas - 1),
        cuota_actual=cuota_actual,
        monto_cuota_actual=monto_cuota_actual,
        cuotas_pagadas=cuotas_pagadas,
        cuotas_restantes=terms.cant_cuotas - cuotas_pagadas,
        monto_pagado=monto_pagado,
        monto_restante=to_money(total_financiado - monto_pagado),
    )


def build_future_calendar(
    plans: Sequence[InstallmentTerms],
    *,
    start_month: date,
    months: int = DEFAULT_CALENDAR_HORIZON_MONTHS,
) -> tuple[FutureCalendarMonth, ...]:
    """Project monthly committed installment totals over `months` starting at `start_month`."""
    normalized_start = validate_month_start(start_month, field_name="start_month")
    validated_months = validate_calendar_horizon(months)

    plan_amounts = [
        (plan, split_amount_exact(resolve_financing_total(plan)[0], parts=plan.cant_cuotas))
        for plan in plans
    ]

    result: list[FutureCalendarMonth] = []
    for month_offset in range(validated_months):
        target_month = add_months(normalized_start, month_offset)
        total_ars = ZERO_AMOUNT
        total_usd = ZERO_AMOUNT
        active_count = 0

        for plan, amounts in plan_amounts:
            installment_offset = months_between(plan.mes_primera_cuota, target_month)
            if 0 <= installment_offset < plan.cant_cuotas:
                active_count += 1
                if plan.moneda == "USD":
                    total_usd += amounts[installment_offset]
                else:
                    total_ars += amounts[installment_offset]

        result.append(
            FutureCalendarMonth(
                mes=target_month,
                total_ars=total_ars,
                total_usd=total_usd,
                cantidad_cuotas=active_count,
            )
        )

    return tuple(result)
