"""Calendar-month arithmetic.

A "month" is represented as the ``date`` of its first day. This keeps it a native,
orderable type that maps 1:1 to a PostgreSQL ``DATE`` and to ``date_trunc('month', ...)``.
"""

from datetime import date
from typing import Final

MONTHS_PER_YEAR: Final = 12


def first_day_of_month(day: date) -> date:
    """Return the first day of the month containing ``day``."""
    return day.replace(day=1)


def add_months(month: date, months: int) -> date:
    """Shift a month by ``months`` (may be negative), rolling the year over as needed.

    The day of ``month`` is ignored: the result is always the first day of the target
    month, so there is no "31st of February" ambiguity.
    """
    zero_based_index = month.year * MONTHS_PER_YEAR + (month.month - 1) + months
    year, zero_based_month = divmod(zero_based_index, MONTHS_PER_YEAR)
    return date(year, zero_based_month + 1, 1)


def months_between(start: date, end: date) -> int:
    """Number of whole calendar months from ``start``'s month to ``end``'s month.

    Days are ignored. Negative when ``end`` is before ``start``.
    """
    return (end.year - start.year) * MONTHS_PER_YEAR + (end.month - start.month)

