"""Single source of truth for time.

The whole system runs on one timezone. Every "now"/"today" in the codebase must go
through this module so that a machine configured with another timezone (or UTC in a
container) never shifts a movement to the wrong day or month.
"""

from datetime import date, datetime
from typing import Final
from zoneinfo import ZoneInfo

TIMEZONE_NAME: Final = "America/Argentina/Buenos_Aires"
TIMEZONE: Final = ZoneInfo(TIMEZONE_NAME)


def now() -> datetime:
    """Return the current timezone-aware datetime in the system timezone."""
    return datetime.now(tz=TIMEZONE)


def today() -> date:
    """Return the current calendar date in the system timezone."""
    return now().date()


def current_month() -> date:
    """Return the first day of the current month in the system timezone."""
    return today().replace(day=1)


def to_local(moment: datetime) -> datetime:
    """Convert an aware datetime to the system timezone.

    Raises:
        ValueError: if ``moment`` is naive, because its offset would be a guess.
    """
    if moment.tzinfo is None or moment.utcoffset() is None:
        raise ValueError("Naive datetimes are not allowed; attach a timezone first.")
    return moment.astimezone(TIMEZONE)

