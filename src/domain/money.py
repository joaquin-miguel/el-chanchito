"""Money primitives.

Rules enforced here:
* Amounts are ``Decimal``; ``float`` is rejected outright because binary floating point
  cannot represent cents exactly.
* Amounts fit the database column ``NUMERIC(14, 2)``.
* Rounding to cents is always explicit and uses ``ROUND_HALF_UP``.
"""

from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated, Final

from pydantic import BeforeValidator, Field

CENT: Final = Decimal("0.01")
CENTS_PER_UNIT: Final = 100
HUNDRED: Final = Decimal(100)
ZERO: Final = Decimal(0)

MONEY_MAX_DIGITS: Final = 14
MONEY_DECIMAL_PLACES: Final = 2
RATE_MAX_DIGITS: Final = 12
RATE_DECIMAL_PLACES: Final = 4
PERCENT_MAX_DIGITS: Final = 7
PERCENT_DECIMAL_PLACES: Final = 4


def reject_float(value: object) -> object:
    """Pydantic ``BeforeValidator`` that forbids ``float`` inputs for exact quantities."""
    if isinstance(value, float):
        raise ValueError(
            "float is not allowed for exact quantities; use Decimal or a numeric string."
        )
    return value


Money = Annotated[
    Decimal,
    BeforeValidator(reject_float),
    Field(max_digits=MONEY_MAX_DIGITS, decimal_places=MONEY_DECIMAL_PLACES, allow_inf_nan=False),
]
"""A monetary amount with at most two decimals that fits ``NUMERIC(14, 2)``."""

PositiveMoney = Annotated[Money, Field(gt=ZERO)]
"""A strictly positive monetary amount (``> 0``)."""

PositiveExchangeRate = Annotated[
    Decimal,
    BeforeValidator(reject_float),
    Field(
        gt=ZERO,
        max_digits=RATE_MAX_DIGITS,
        decimal_places=RATE_DECIMAL_PLACES,
        allow_inf_nan=False,
    ),
]
"""A strictly positive exchange rate that fits ``NUMERIC(12, 4)``."""

Percentage = Annotated[
    Decimal,
    BeforeValidator(reject_float),
    Field(
        max_digits=PERCENT_MAX_DIGITS,
        decimal_places=PERCENT_DECIMAL_PLACES,
        allow_inf_nan=False,
    ),
]
"""A percentage (``12.5`` means 12.5 %) that fits ``NUMERIC(7, 4)``."""

NonNegativePercentage = Annotated[Percentage, Field(ge=ZERO)]
"""A percentage greater than or equal to zero (``>= 0``)."""


def round_to_cents(amount: Decimal) -> Decimal:
    """Round to two decimals using commercial rounding (half up)."""
    return amount.quantize(CENT, rounding=ROUND_HALF_UP)


def to_cents(amount: Decimal) -> int:
    """Convert an amount with at most two decimals into an exact integer of cents.

    Raises:
        ValueError: if the amount has sub-cent precision, to avoid silent rounding.
    """
    cents = amount * CENTS_PER_UNIT
    if cents != cents.to_integral_value():
        raise ValueError(f"Amount {amount} has sub-cent precision.")
    return int(cents)


def from_cents(cents: int) -> Decimal:
    """Convert an integer of cents into a two-decimal ``Decimal``."""
    return (Decimal(cents) / CENTS_PER_UNIT).quantize(CENT)
