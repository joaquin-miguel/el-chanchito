"""Single source of truth for dates and timestamps in Argentina time (ART)."""

from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

APP_TIMEZONE_NAME = "America/Argentina/Buenos_Aires"
APP_TIMEZONE = ZoneInfo(APP_TIMEZONE_NAME)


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
