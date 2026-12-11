"""Calendar month arithmetic normalized to day 1 of each month."""

from __future__ import annotations

from datetime import date

from core import clock
from core.errors import ValidationDomainError

MONTHS_PER_YEAR = 12
FIRST_DAY_OF_MONTH = 1


def first_day_of_month(target_date: date) -> date:
    """Normalize any calendar date to the first day of its month."""
    return date(target_date.year, target_date.month, FIRST_DAY_OF_MONTH)


def ensure_month_start(target_date: date) -> date:
    """Ensure a date explicitly represents a month start (day == 1)."""
    if target_date.day != FIRST_DAY_OF_MONTH:
        raise ValueError(f"Expected first day of month (day=1), got {target_date.isoformat()}.")
    return target_date


def add_months(month_start: date, offset: int) -> date:
    """Shift a normalized month-start date by `offset` months (positive, zero, or negative)."""
    normalized = ensure_month_start(month_start)
    total_months = normalized.year * MONTHS_PER_YEAR + (normalized.month - 1) + offset
    new_year, zero_based_month = divmod(total_months, MONTHS_PER_YEAR)
    return date(new_year, zero_based_month + 1, FIRST_DAY_OF_MONTH)


def month_bounds(year: int, month: int) -> tuple[date, date]:
    """Return the half-open date range `[month_start, next_month_start)` for SQL queries.

    Using a half-open range (`>= start AND < end`) avoids 28/29/30/31 month-end edge cases.
    """
    start = date(year, month, FIRST_DAY_OF_MONTH)
    return start, add_months(start, 1)


def resolve_month_bounds(year: int | None, month: int | None) -> tuple[date, date]:
    """Resolve optional `(year, month)` query filters into half-open month bounds."""
    if year is None and month is None:
        today = clock.today_art()
        return month_bounds(today.year, today.month)

    if year is None or month is None:
        raise ValidationDomainError(
            "Both 'year' and 'month' must be provided together.",
            code="incomplete_month_filter",
        )

    if year < clock.MIN_CALENDAR_YEAR or year > clock.MAX_CALENDAR_YEAR:
        raise ValidationDomainError(
            f"Filter year must be between {clock.MIN_CALENDAR_YEAR} and {clock.MAX_CALENDAR_YEAR}.",
            code="invalid_month_filter",
        )

    try:
        return month_bounds(year, month)
    except ValueError as exc:
        raise ValidationDomainError(
            f"Invalid year/month filter: {year}-{month}.",
            code="invalid_month_filter",
        ) from exc


def months_between(start_month: date, end_month: date) -> int:
    """Return the signed whole-month distance (`end_month - start_month`)."""
    start = ensure_month_start(start_month)
    end = ensure_month_start(end_month)
    return (end.year - start.year) * MONTHS_PER_YEAR + (end.month - start.month)
