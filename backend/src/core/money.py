"""Exact monetary helpers built strictly on `Decimal` (floating-point is forbidden)."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

MONEY_QUANT = Decimal("0.01")
RATE_QUANT = Decimal("0.0001")
ZERO_AMOUNT = Decimal("0.00")

type MoneyInput = Decimal | int | str


def to_decimal(value: MoneyInput) -> Decimal:
    """Convert `Decimal`, `int`, or `str` into a finite `Decimal`, rejecting `float` and `bool`."""
    # `bool` is a subclass of `int` in Python, so reject both `bool` and `float` explicitly.
    if isinstance(value, (bool, float)):
        raise TypeError("float and bool are forbidden for monetary values; use Decimal, int, str.")

    try:
        parsed = value if isinstance(value, Decimal) else Decimal(str(value).strip())
    except InvalidOperation as exc:
        raise ValueError(f"Invalid decimal value: {value!r}") from exc

    if not parsed.is_finite():
        raise ValueError("Monetary values must be finite (NaN and Infinity are forbidden).")

    return parsed


def round_half_up(amount: Decimal, *, quant: Decimal = MONEY_QUANT) -> Decimal:
    """Round a finite `Decimal` using commercial `ROUND_HALF_UP` semantics."""
    validated = to_decimal(amount)
    return validated.quantize(quant, rounding=ROUND_HALF_UP)


def to_money(value: MoneyInput) -> Decimal:
    """Parse and round a monetary value to exact 2-decimal cents (`NUMERIC(14, 2)`)."""
    return round_half_up(to_decimal(value), quant=MONEY_QUANT)


def ensure_positive_money(value: MoneyInput, *, field_name: str = "amount") -> Decimal:
    """Parse a monetary value to 2 decimals and require it to be strictly greater than zero."""
    amount = to_money(value)
    if amount <= ZERO_AMOUNT:
        raise ValueError(f"'{field_name}' must be strictly greater than zero.")
    return amount
