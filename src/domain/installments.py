"""Installment purchase engine ("compras en cuotas").

Pure functions only: no clock, no I/O. Callers pass the reference month explicitly
(usually ``core.clock.current_month()``), which keeps every rule deterministic and testable.

Pricing modes, in order of precedence:

1. **Actual installment amount** (``actual_installment_amount``): the amount printed on the
   card statement. It wins over any rate because it is what is really charged; every
   installment equals it and the financed total is ``amount * count``.
2. **Percentage surcharge** (``interest_rate_pct > 0``): a *total* surcharge over the
   purchase amount (not a monthly rate). Financed total =
   ``round_half_up(total * (1 + rate / 100))``.
3. **Interest free** (default): financed total = purchase amount.

Rounding guarantee: the financed total is split in integer cents. The remainder cents
are assigned one by one to the *first* installments (as card issuers usually bill the
difference up front), so installments differ by at most one cent and their sum equals
the financed total exactly.
"""

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Final, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from core.exceptions import InvalidInstallmentPlanError
from domain.money import (
    HUNDRED,
    ZERO,
    Money,
    Percentage,
    from_cents,
    round_to_cents,
    to_cents,
)
from domain.months import add_months, first_day_of_month, months_between

MIN_INSTALLMENT_COUNT: Final = 1
MAX_INSTALLMENT_COUNT: Final = 120

PositiveMoney = Annotated[Money, Field(gt=ZERO)]
NonNegativePercentage = Annotated[Percentage, Field(ge=ZERO)]


class PricingMode(StrEnum):
    """How the financed total of a plan is determined."""

    INTEREST_FREE = "sin_interes"
    SURCHARGE = "recargo_porcentual"
    ACTUAL_AMOUNT = "monto_real_por_cuota"


class InstallmentPlan(BaseModel):
    """Input of the engine: a purchase paid in monthly installments."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    total_amount: PositiveMoney
    """Purchase amount before any surcharge."""

    installment_count: int = Field(
        ge=MIN_INSTALLMENT_COUNT, le=MAX_INSTALLMENT_COUNT, strict=True
    )

    first_installment_month: date
    """Month in which the first installment appears on the statement (normalized to day 1)."""

    interest_rate_pct: NonNegativePercentage = ZERO
    """Total surcharge over ``total_amount`` as a percentage; ``0`` means interest free."""

    actual_installment_amount: PositiveMoney | None = None
    """Real amount of each installment, when known. Takes precedence over the rate."""

    @field_validator("first_installment_month", mode="before")
    @classmethod
    def _reject_datetime(cls, value: object) -> object:
        # A datetime would carry a time and maybe a timezone: ambiguous for a month.
        if isinstance(value, datetime):
            raise TypeError("first_installment_month must be a date, not a datetime.")
        return value

    @field_validator("first_installment_month")
    @classmethod
    def _normalize_to_first_day(cls, value: date) -> date:
        return first_day_of_month(value)

    @model_validator(mode="after")
    def _check_schedule_is_feasible(self) -> Self:
        if to_cents(self.financed_total) < self.installment_count:
            raise InvalidInstallmentPlanError(
                "The financed total cannot give at least one cent to every installment."
            )
        try:
            add_months(self.first_installment_month, self.installment_count - 1)
        except ValueError as error:
            raise InvalidInstallmentPlanError(
                "The last installment falls outside the supported calendar range."
            ) from error
        return self

    @property
    def pricing_mode(self) -> PricingMode:
        """Pricing mode applied, following the documented precedence."""
        if self.actual_installment_amount is not None:
            return PricingMode.ACTUAL_AMOUNT
        if self.interest_rate_pct > ZERO:
            return PricingMode.SURCHARGE
        return PricingMode.INTEREST_FREE

    @property
    def financed_total(self) -> Decimal:
        """Total actually paid across all installments."""
        # Same precedence as ``pricing_mode``, written with explicit narrowing for mypy.
        if self.actual_installment_amount is not None:
            return self.actual_installment_amount * self.installment_count
        if self.interest_rate_pct > ZERO:
            factor = 1 + self.interest_rate_pct / HUNDRED
            return round_to_cents(self.total_amount * factor)
        return self.total_amount

    @property
    def surcharge_amount(self) -> Decimal:
        """Financing cost: financed total minus purchase amount (may be negative)."""
        return self.financed_total - self.total_amount

    @property
    def last_installment_month(self) -> date:
        """Month of the last installment, rolling the year over when needed."""
        return add_months(self.first_installment_month, self.installment_count - 1)


class Installment(BaseModel):
    """One monthly installment of a plan."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    number: int = Field(ge=1)
    """1-based position within the plan."""

    count: int = Field(ge=1)
    """Total number of installments of the plan."""

    month: date
    amount: Decimal

    @property
    def label(self) -> str:
        """Human-readable position, e.g. ``"3/6"``."""
        return f"{self.number}/{self.count}"


class InstallmentProgress(BaseModel):
    """Snapshot of a plan as seen from a reference month."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    as_of_month: date
    billed_count: int
    pending_count: int
    billed_amount: Decimal
    pending_amount: Decimal
    current: Installment | None
    """Installment billed in ``as_of_month``, if any."""

    @property
    def has_started(self) -> bool:
        """True once at least one installment has been billed."""
        return self.billed_count > 0

    @property
    def is_finished(self) -> bool:
        """True when every installment has been billed."""
        return self.pending_count == 0


def split_amount(total: Decimal, parts: int) -> tuple[Decimal, ...]:
    """Split ``total`` into ``parts`` cent-exact amounts whose sum is exactly ``total``.

    Remainder cents go to the first parts, so amounts differ by at most one cent.

    Raises:
        ValueError: if ``parts`` is not positive, ``total`` is negative or has sub-cent
            precision.
    """
    if parts < 1:
        raise ValueError("parts must be a positive integer.")
    if total < ZERO:
        raise ValueError("total must not be negative.")
    base_cents, remainder_cents = divmod(to_cents(total), parts)
    return tuple(
        from_cents(base_cents + (1 if index < remainder_cents else 0)) for index in range(parts)
    )


def _installment_amounts(plan: InstallmentPlan) -> tuple[Decimal, ...]:
    if plan.actual_installment_amount is not None:
        return (plan.actual_installment_amount,) * plan.installment_count
    return split_amount(plan.financed_total, plan.installment_count)


def build_schedule(plan: InstallmentPlan) -> tuple[Installment, ...]:
    """Expand a plan into its ordered monthly installments."""
    amounts = _installment_amounts(plan)
    return tuple(
        Installment(
            number=index + 1,
            count=plan.installment_count,
            month=add_months(plan.first_installment_month, index),
            amount=amount,
        )
        for index, amount in enumerate(amounts)
    )


def installment_for_month(plan: InstallmentPlan, month: date) -> Installment | None:
    """Return the installment billed in ``month`` (any day of it), or ``None``.

    ``None`` means the plan has not started yet or is already finished.
    """
    offset = months_between(plan.first_installment_month, month)
    if not 0 <= offset < plan.installment_count:
        return None
    return build_schedule(plan)[offset]


def progress_at(plan: InstallmentPlan, month: date) -> InstallmentProgress:
    """Describe how much of ``plan`` has been billed up to and including ``month``."""
    schedule = build_schedule(plan)
    offset = months_between(plan.first_installment_month, month)
    billed_count = min(max(offset + 1, 0), plan.installment_count)
    billed = schedule[:billed_count]
    pending = schedule[billed_count:]
    current = schedule[offset] if 0 <= offset < plan.installment_count else None
    return InstallmentProgress(
        as_of_month=first_day_of_month(month),
        billed_count=len(billed),
        pending_count=len(pending),
        billed_amount=sum((item.amount for item in billed), start=ZERO),
        pending_amount=sum((item.amount for item in pending), start=ZERO),
        current=current,
    )
