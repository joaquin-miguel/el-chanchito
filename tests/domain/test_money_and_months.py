from datetime import date
from decimal import Decimal

import pytest

from domain.money import from_cents, reject_float, round_to_cents, to_cents
from domain.months import add_months, first_day_of_month, months_between


class TestMoney:
    @pytest.mark.parametrize(
        ("amount", "expected"),
        [("0.005", "0.01"), ("0.004", "0.00"), ("2.675", "2.68"), ("-0.005", "-0.01")],
    )
    def test_round_to_cents_is_half_up(self, amount: str, expected: str) -> None:
        assert round_to_cents(Decimal(amount)) == Decimal(expected)

    def test_cents_round_trip(self) -> None:
        assert to_cents(Decimal("1234.56")) == 123456
        assert from_cents(123456) == Decimal("1234.56")
        assert from_cents(5) == Decimal("0.05")

    def test_to_cents_rejects_sub_cent_precision(self) -> None:
        with pytest.raises(ValueError, match="sub-cent"):
            to_cents(Decimal("0.001"))

    def test_reject_float(self) -> None:
        with pytest.raises(TypeError, match="float"):
            reject_float(0.1)
        assert reject_float(Decimal("0.1")) == Decimal("0.1")


class TestMonths:
    def test_first_day_of_month(self) -> None:
        assert first_day_of_month(date(2026, 2, 28)) == date(2026, 2, 1)

    @pytest.mark.parametrize(
        ("start", "shift", "expected"),
        [
            (date(2026, 1, 31), 1, date(2026, 2, 1)),
            (date(2026, 12, 1), 1, date(2027, 1, 1)),
            (date(2026, 11, 1), 14, date(2028, 1, 1)),
            (date(2026, 1, 1), -1, date(2025, 12, 1)),
            (date(2026, 3, 1), -27, date(2023, 12, 1)),
            (date(2026, 5, 1), 0, date(2026, 5, 1)),
        ],
    )
    def test_add_months(self, start: date, shift: int, expected: date) -> None:
        assert add_months(start, shift) == expected

    @pytest.mark.parametrize(
        ("start", "end", "expected"),
        [
            (date(2026, 11, 1), date(2026, 11, 30), 0),
            (date(2026, 11, 1), date(2027, 1, 1), 2),
            (date(2027, 1, 1), date(2026, 11, 1), -2),
        ],
    )
    def test_months_between(self, start: date, end: date, expected: int) -> None:
        assert months_between(start, end) == expected

