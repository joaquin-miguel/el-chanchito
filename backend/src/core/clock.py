"""Single source of truth for dates and timestamps in Argentina time (ART)."""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Annotated
from zoneinfo import ZoneInfo

from pydantic import BeforeValidator

from core.errors import ValidationDomainError

APP_TIMEZONE_NAME = "America/Argentina/Buenos_Aires"
APP_TIMEZONE = ZoneInfo(APP_TIMEZONE_NAME)

MIN_CALENDAR_YEAR = 1900
MAX_CALENDAR_YEAR = 2100

ISO_DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def now_art() -> datetime:
    """Return the current timezone-aware datetime in America/Argentina/Buenos_Aires."""
    return datetime.now(tz=APP_TIMEZONE)


def today_art() -> date:
    """Return today's calendar date in America/Argentina/Buenos_Aires."""
    return now_art().date()


def ensure_aware_art(dt: datetime) -> datetime:
    """Validate that `dt` is timezone-aware and convert it to ART.

    Naive datetimes are explicitly rejected to prevent silent UTC/local drift.
    """
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError("Naive datetime values are forbidden; provide a timezone-aware datetime.")
    return dt.astimezone(APP_TIMEZONE)


def parse_strict_calendar_date(value: object) -> object:
    """Accept only `YYYY-MM-DD` strings or pure `date` objects (rejecting UTC/naive datetimes)."""
    if value is None:
        return None
    # `datetime` is a subclass of `date` in Python; reject it so timezones are never stripped.
    if isinstance(value, datetime):
        raise ValueError("Provide a calendar date (YYYY-MM-DD), not a datetime.")
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        cleaned = value.strip()
        if not ISO_DATE_PATTERN.fullmatch(cleaned):
            raise ValueError("Date must follow exact YYYY-MM-DD format without time or timezone.")
        return date.fromisoformat(cleaned)
    raise ValueError("Date must follow exact YYYY-MM-DD format.")


StrictCalendarDate = Annotated[date, BeforeValidator(parse_strict_calendar_date)]


def validate_calendar_date(raw_date: date, *, field_name: str = "fecha") -> date:
    """Require a pure calendar `date` (not `datetime`) within supported year bounds."""
    if isinstance(raw_date, datetime):
        raise ValidationDomainError(
            f"Field '{field_name}' must be a calendar date (YYYY-MM-DD), not a datetime.",
            code="invalid_date",
        )
    if raw_date.year < MIN_CALENDAR_YEAR or raw_date.year > MAX_CALENDAR_YEAR:
        raise ValidationDomainError(
            f"Field '{field_name}' year must be between "
            f"{MIN_CALENDAR_YEAR} and {MAX_CALENDAR_YEAR}.",
            code="invalid_date_range",
        )
    return raw_date
