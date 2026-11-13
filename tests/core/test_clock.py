from datetime import UTC, datetime, timedelta

import pytest

from core.clock import TIMEZONE, TIMEZONE_NAME, current_month, now, to_local, today


def test_timezone_is_buenos_aires() -> None:
    assert TIMEZONE_NAME == "America/Argentina/Buenos_Aires"
    assert now().utcoffset() == timedelta(hours=-3)


def test_today_and_current_month_are_consistent() -> None:
    assert current_month() == today().replace(day=1)


def test_to_local_converts_aware_datetimes() -> None:
    utc_midnight = datetime(2026, 11, 12, 0, 30, tzinfo=UTC)

    local = to_local(utc_midnight)

    # 00:30 UTC is still the previous day in Buenos Aires: the classic off-by-one bug.
    assert local.tzinfo is TIMEZONE
    assert (local.day, local.hour) == (11, 21)


def test_to_local_rejects_naive_datetimes() -> None:
    naive = datetime(2026, 11, 12, 0, 30)  # noqa: DTZ001 - deliberately naive

    with pytest.raises(ValueError, match="Naive"):
        to_local(naive)

