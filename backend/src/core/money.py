"""Exact monetary helpers built strictly on `Decimal` (floating-point is forbidden)."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Annotated, Literal

from pydantic import BeforeValidator

from core.errors import ValidationDomainError

MONEY_PRECISION = 14
MONEY_SCALE = 2
MONEY_QUANT = Decimal("0.01")
EXCHANGE_RATE_PRECISION = 12
EXCHANGE_RATE_SCALE = 4
RATE_QUANT = Decimal("0.0001")
ZERO_AMOUNT = Decimal("0.00")
ZERO_EXCHANGE_RATE = Decimal("0.0000")
MAX_MONEY_AMOUNT = Decimal("999999999999.99")
MAX_EXCHANGE_RATE = Decimal("99999999.9999")

type MoneyInput = Decimal | int | str
CurrencyCode = Literal["ARS", "USD"]
VALID_CURRENCIES: tuple[CurrencyCode, ...] = ("ARS", "USD")
DollarRateType = Literal["mep", "oficial"]
VALID_DOLLAR_RATE_TYPES: tuple[DollarRateType, ...] = ("mep", "oficial")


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


def parse_strict_money_decimal(value: object) -> object:
    """Reject IEEE-754 floats and bools at the HTTP boundary; accept Decimal, int, or str."""
    if value is None:
        return None
    if isinstance(value, (bool, float)):
        raise ValueError("Monetary values must be decimal strings or integers, never float.")
    return value


StrictMoneyDecimal = Annotated[Decimal, BeforeValidator(parse_strict_money_decimal)]


def validate_positive_money(raw_amount: MoneyInput, *, field_name: str = "monto") -> Decimal:
    """Validate a strictly positive `NUMERIC(14, 2)` amount, raising `ValidationDomainError`."""
    try:
        amount = ensure_positive_money(raw_amount, field_name=field_name)
    except (TypeError, ValueError) as exc:
        raise ValidationDomainError(str(exc), code="invalid_amount") from exc

    if amount > MAX_MONEY_AMOUNT:
        raise ValidationDomainError(
            f"Amount cannot exceed {MAX_MONEY_AMOUNT}.",
            code="amount_exceeds_limit",
        )
    return amount


def validate_positive_rate(raw_rate: MoneyInput, *, field_name: str = "cotizacion") -> Decimal:
    """Validate a strictly positive `NUMERIC(12, 4)` exchange rate."""
    try:
        rate = round_half_up(to_decimal(raw_rate), quant=RATE_QUANT)
    except (TypeError, ValueError) as exc:
        raise ValidationDomainError(str(exc), code="invalid_rate") from exc

    if rate <= ZERO_EXCHANGE_RATE:
        raise ValidationDomainError(
            f"'{field_name}' must be strictly greater than zero.",
            code="invalid_rate",
        )
    if rate > MAX_EXCHANGE_RATE:
        raise ValidationDomainError(
            f"Rate cannot exceed {MAX_EXCHANGE_RATE}.",
            code="rate_exceeds_limit",
        )
    return rate


def validate_currency(raw_currency: str) -> CurrencyCode:
    """Ensure a monetary currency code belongs to the supported ARS/USD domain set."""
    if raw_currency not in VALID_CURRENCIES:
        allowed = ", ".join(VALID_CURRENCIES)
        raise ValidationDomainError(
            f"Currency must be one of: {allowed}.",
            code="invalid_currency",
        )
    return raw_currency
