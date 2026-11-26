"""Pure formatting and input-normalization helpers for the Streamlit UI.

Zero ``float`` usage: every monetary amount and percentage is handled with ``Decimal``
or integers (even Streamlit's progress bar takes an ``int`` from 0 to 100).
"""

from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Final

from domain.money import CENT, HUNDRED, ZERO

MONTH_NAMES_ES: Final[tuple[str, ...]] = (
    "Enero",
    "Febrero",
    "Marzo",
    "Abril",
    "Mayo",
    "Junio",
    "Julio",
    "Agosto",
    "Septiembre",
    "Octubre",
    "Noviembre",
    "Diciembre",
)

TENTH: Final = Decimal("0.1")


def _format_number_es(amount: Decimal) -> str:
    """Format a non-negative Decimal with dot thousands and comma decimals (``1.234,56``)."""
    quantized = abs(amount).quantize(CENT, rounding=ROUND_HALF_UP)
    us_formatted = f"{quantized:,.2f}"
    return us_formatted.replace(",", "_").replace(".", ",").replace("_", ".")


def format_ars(amount: Decimal) -> str:
    """Format an ARS amount for Argentine display (e.g. ``$ 12.500,50`` or ``-$ 500,00``)."""
    prefix = "-$" if amount < ZERO else "$"
    return f"{prefix} {_format_number_es(amount)}"


def format_usd(amount: Decimal) -> str:
    """Format a USD amount for display (e.g. ``USD 250,00``)."""
    prefix = "-USD" if amount < ZERO else "USD"
    return f"{prefix} {_format_number_es(amount)}"


def format_month_label(month: date) -> str:
    """Format a calendar month in Spanish (e.g. ``Noviembre 2026``)."""
    return f"{MONTH_NAMES_ES[month.month - 1]} {month.year}"


def normalize_decimal_input(raw: str) -> str:
    """Normalize a user-entered numeric string for the API without ever using ``float``.

    Accepts Argentine formatting (``2500,50`` or ``1.250,50``), standard dot decimals
    (``2500.50``), integers (``2500``), and optional leading ``$`` or spaces.

    Raises:
        ValueError: if the input is empty or not a valid finite decimal number.
    """
    cleaned = raw.strip().lstrip("$").replace(" ", "")
    if not cleaned:
        raise ValueError("Ingresá un valor numérico.")

    if "," in cleaned and "." in cleaned:
        # Assume the last separator is the decimal mark: "1.250,50" -> "1250.50".
        if cleaned.rfind(",") > cleaned.rfind("."):
            cleaned = cleaned.replace(".", "").replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
    elif "," in cleaned:
        cleaned = cleaned.replace(",", ".")

    try:
        parsed = Decimal(cleaned)
    except InvalidOperation as error:
        raise ValueError(
            "El valor ingresado no es un número válido (ej. 2500 o 2500,50)."
        ) from error

    if not parsed.is_finite():
        raise ValueError("El valor debe ser un número finito.")

    return cleaned


def usage_percentage(expenses: Decimal, income: Decimal) -> Decimal | None:
    """Percentage of income spent (1 decimal place), or ``None`` when income is zero."""
    if income <= ZERO:
        return None
    return (expenses * HUNDRED / income).quantize(TENTH, rounding=ROUND_HALF_UP)


def progress_percent(usage_pct: Decimal | None) -> int:
    """Clamp ``usage_pct`` into ``0..100`` integer for ``st.progress`` (avoids ``float``)."""
    if usage_pct is None:
        return 0
    rounded = int(usage_pct.to_integral_value(rounding=ROUND_HALF_UP))
    return min(max(rounded, 0), 100)
