"""AAA tests for critical `core` monetary, timezone, and month invariants."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

import pytest

from core.clock import APP_TIMEZONE, ensure_aware_art
from core.money import to_money
from core.months import add_months, month_bounds


def test_to_money_float_input_raises_type_error() -> None:
    # Arrange: simulate an untyped float reaching the monetary boundary at runtime.
    unsafe_float_amount: Any = 123.45

    # Act & Assert: floating-point inputs must be rejected immediately to avoid binary rounding.
    with pytest.raises(TypeError, match="float"):
        to_money(unsafe_float_amount)


def test_to_money_half_cent_uses_round_half_up() -> None:
    # Arrange: 10.005 rounds DOWN under Python's default ROUND_HALF_EVEN, but UP in commercial math.
    raw_amount = "10.005"

    # Act: convert and quantize to 2 decimal places using domain rounding rules.
    result = to_money(raw_amount)

    # Assert: half-cent ties always round away from zero (ROUND_HALF_UP).
    assert result == Decimal("10.01")


def test_ensure_aware_art_naive_datetime_raises_value_error() -> None:
    # Arrange: build a naive datetime (no tzinfo) explicitly forbidden by domain rules.
    naive_dt = datetime(2026, 12, 10, 15, 30)  # noqa: DTZ001

    # Act & Assert: clock guard must reject naive datetimes rather than guessing a timezone.
    with pytest.raises(ValueError, match="Naive datetime"):
        ensure_aware_art(naive_dt)


def test_ensure_aware_art_utc_near_midnight_shifts_calendar_date() -> None:
    # Arrange: 01:30 UTC on Dec 11 is still 22:30 on Dec 10 in Argentina (UTC-3).
    utc_dt = datetime(2026, 12, 11, 1, 30, tzinfo=UTC)

    # Act: normalize the timezone-aware timestamp into ART.
    art_dt = ensure_aware_art(utc_dt)

    # Assert: both the timezone and the shifted local calendar date/time match ART.
    assert art_dt.tzinfo == APP_TIMEZONE
    assert art_dt.date() == date(2026, 12, 10)
    assert (art_dt.hour, art_dt.minute) == (22, 30)


def test_month_bounds_december_returns_half_open_year_rollover() -> None:
    # Arrange: choose December to exercise the year-rollover boundary.
    year = 2026
    month = 12

    # Act: compute the half-open [start, end_exclusive) range used by monthly SQL filters.
    start, end_exclusive = month_bounds(year, month)

    # Assert: start is Dec 1 and end_exclusive rolls cleanly into Jan 1 of the next year.
    assert start == date(2026, 12, 1)
    assert end_exclusive == date(2027, 1, 1)


def test_add_months_negative_offset_crosses_year_backward() -> None:
    # Arrange: start at January 1 so subtracting one month crosses back into the previous year.
    january = date(2026, 1, 1)

    # Act: shift backward by one month.
    previous_month = add_months(january, -1)

    # Assert: month rolls cleanly to December of the previous year without off-by-one errors.
    assert previous_month == date(2025, 12, 1)
