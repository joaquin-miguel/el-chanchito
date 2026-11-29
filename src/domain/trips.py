"""Pure domain calculations for the Trips module (currency conversion & monthly savings plan).

Zero database, HTTP or UI dependencies: every calculation uses exact ``Decimal`` arithmetic.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal
from typing import Final

from domain.enums import TripCurrency, TripItemStatus
from domain.money import CENT, HUNDRED, ZERO, round_to_cents
from domain.months import first_day_of_month

ARS_PARITY: Final = Decimal("1.0000")
TENTH: Final = Decimal("0.1")


@dataclass(frozen=True)
class PricedTripItem:
    """Minimal item projection needed to compute a trip's savings plan."""

    status: TripItemStatus
    amount_ars: Decimal | None


@dataclass(frozen=True)
class TripSavingsPlan:
    """Aggregated cost breakdown and monthly savings requirement for a trip."""

    total_ars: Decimal
    paid_ars: Decimal
    reserved_ars: Decimal
    estimated_ars: Decimal
    remaining_ars: Decimal
    paid_pct: Decimal
    months_remaining: int
    required_monthly_savings_ars: Decimal
    current_monthly_savings_ars: Decimal
    monthly_gap_ars: Decimal
    on_track: bool
    estimated_months_at_current_pace: int | None
    total_usd: Decimal | None
    remaining_usd: Decimal | None
    required_monthly_savings_usd: Decimal | None


def months_until_trip(start_date: date, reference_month: date) -> int:
    """Whole calendar months available to save before ``start_date`` (clamped to ``>= 0``).

    Example: from November 2026 to March 2027 -> 4 saving months (Nov, Dec, Jan, Feb).
    When the trip starts in the current month or is already in the past, returns ``0``.
    """
    ref_first = first_day_of_month(reference_month)
    trip_first = first_day_of_month(start_date)
    diff = (trip_first.year - ref_first.year) * 12 + (trip_first.month - ref_first.month)
    return max(diff, 0)


def resolve_item_ars(
    amount: Decimal,
    currency: TripCurrency,
    *,
    manual_rate: Decimal | None,
    market_rates: Mapping[TripCurrency, Decimal],
) -> tuple[Decimal | None, Decimal | None, bool]:
    """Convert an item's ``amount`` in ``currency`` to ARS.

    Returns ``(amount_ars, rate_used, rate_is_manual)``. Manual exchange rates always
    take precedence over market quotes; returns ``(None, None, False)`` if no rate exists.
    """
    if currency == TripCurrency.ARS:
        return round_to_cents(amount), ARS_PARITY, False

    if manual_rate is not None:
        return round_to_cents(amount * manual_rate), manual_rate, True

    market_rate = market_rates.get(currency)
    if market_rate is None or market_rate <= ZERO:
        return None, None, False

    return round_to_cents(amount * market_rate), market_rate, False


def _to_usd(amount_ars: Decimal, usd_sell_rate: Decimal | None) -> Decimal | None:
    if usd_sell_rate is None or usd_sell_rate <= ZERO:
        return None
    return (amount_ars / usd_sell_rate).quantize(CENT, rounding=ROUND_HALF_UP)


def compute_trip_savings_plan(
    *,
    start_date: date,
    reference_month: date,
    items: Sequence[PricedTripItem],
    current_monthly_savings_ars: Decimal,
    usd_reference_sell: Decimal | None = None,
) -> TripSavingsPlan:
    """Compute totals, remaining budget and monthly savings required to reach ``start_date``."""
    paid = ZERO
    reserved = ZERO
    estimated = ZERO

    for item in items:
        if item.amount_ars is None:
            continue
        if item.status == TripItemStatus.PAID:
            paid += item.amount_ars
        elif item.status == TripItemStatus.RESERVED:
            reserved += item.amount_ars
        else:
            estimated += item.amount_ars

    paid_ars = round_to_cents(paid)
    reserved_ars = round_to_cents(reserved)
    estimated_ars = round_to_cents(estimated)
    total_ars = round_to_cents(paid_ars + reserved_ars + estimated_ars)
    remaining_ars = round_to_cents(reserved_ars + estimated_ars)

    paid_pct = (
        (paid_ars * HUNDRED / total_ars).quantize(TENTH, rounding=ROUND_HALF_UP)
        if total_ars > ZERO
        else Decimal("0.0")
    )

    months_rem = months_until_trip(start_date, reference_month)
    if remaining_ars == ZERO:
        required_monthly = round_to_cents(ZERO)
    elif months_rem == 0:
        required_monthly = remaining_ars
    else:
        required_monthly = round_to_cents(remaining_ars / Decimal(months_rem))

    current_savings = round_to_cents(current_monthly_savings_ars)
    monthly_gap = round_to_cents(current_savings - required_monthly)
    on_track = remaining_ars == ZERO or current_savings >= required_monthly

    estimated_months: int | None
    if remaining_ars == ZERO:
        estimated_months = 0
    elif current_savings <= ZERO:
        estimated_months = None
    else:
        estimated_months = int(
            (remaining_ars / current_savings).to_integral_value(rounding=ROUND_CEILING)
        )

    return TripSavingsPlan(
        total_ars=total_ars,
        paid_ars=paid_ars,
        reserved_ars=reserved_ars,
        estimated_ars=estimated_ars,
        remaining_ars=remaining_ars,
        paid_pct=paid_pct,
        months_remaining=months_rem,
        required_monthly_savings_ars=required_monthly,
        current_monthly_savings_ars=current_savings,
        monthly_gap_ars=monthly_gap,
        on_track=on_track,
        estimated_months_at_current_pace=estimated_months,
        total_usd=_to_usd(total_ars, usd_reference_sell),
        remaining_usd=_to_usd(remaining_ars, usd_reference_sell),
        required_monthly_savings_usd=_to_usd(required_monthly, usd_reference_sell),
    )
