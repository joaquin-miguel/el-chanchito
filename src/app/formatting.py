"""Pure formatting and input-normalization helpers for the Streamlit UI.

Zero ``float`` usage: every monetary amount and percentage is handled with ``Decimal``
or integers (even Streamlit's progress bar takes an ``int`` from 0 to 100).
"""

from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Final

from pydantic import BaseModel, ConfigDict

from domain.enums import QuoteCurrency, ReferenceDollarType
from domain.money import CENT, HUNDRED, ZERO
from domain.schemas import DEFAULT_BUDGET_RULE, BudgetRule, MonthlySummary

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

REFERENCE_DOLLAR_SHORT: Final[dict[ReferenceDollarType, str]] = {
    ReferenceDollarType.MEP: "MEP",
    ReferenceDollarType.OFICIAL: "Oficial",
}

REFERENCE_DOLLAR_LABELS: Final[dict[ReferenceDollarType, str]] = {
    ReferenceDollarType.MEP: "Dólar MEP",
    ReferenceDollarType.OFICIAL: "Dólar Oficial",
}

_CURRENCY_LABELS_ES: Final[dict[str, str]] = {
    "EUR": "Euro",
    "BRL": "Real brasileño",
    "CLP": "Peso chileno",
    "UYU": "Peso uruguayo",
}

TENTH: Final = Decimal("0.1")


class BudgetHealth(BaseModel):
    """Budget health evaluation for a monthly summary against a user's ``BudgetRule``.

    Rules (default 50 / 30 / 20):
    * Committed expenses (``fixed_expenses + installments``) > ``rule.committed_pct`` -> red.
    * Variable expenses > ``rule.variable_pct`` -> red.
    * Balance (savings) >= ``rule.savings_pct`` -> green.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    rule: BudgetRule
    committed_amount: Decimal
    committed_pct: Decimal | None
    variable_pct: Decimal | None
    savings_pct: Decimal | None
    committed_over_limit: bool
    variable_over_limit: bool
    savings_on_target: bool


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


def format_currency(amount: Decimal, currency: str) -> str:
    """Format an amount in any supported currency (ARS, USD, EUR, BRL, CLP, UYU)."""
    code = currency.strip().upper()
    if code == "ARS":
        return format_ars(amount)
    if code == "USD":
        return format_usd(amount)
    prefix = f"-{code}" if amount < ZERO else code
    return f"{prefix} {_format_number_es(amount)}"


def format_quote_label(currency: str, kind: str) -> str:
    """Human-friendly Spanish label for an exchange rate row."""
    if currency == QuoteCurrency.USD.value:
        try:
            return REFERENCE_DOLLAR_LABELS[ReferenceDollarType(kind)]
        except ValueError:
            return f"USD ({kind})"
    label = _CURRENCY_LABELS_ES.get(currency, currency)
    return f"{label} ({currency})"


def convert_ars_to_usd(amount_ars: Decimal, sell_rate: Decimal) -> Decimal | None:
    """Convert an ARS amount to USD dividing by ``sell_rate`` using exact ``Decimal`` math."""
    if sell_rate <= ZERO:
        return None
    return (amount_ars / sell_rate).quantize(CENT, rounding=ROUND_HALF_UP)


def convert_usd_to_ars(amount_usd: Decimal, sell_rate: Decimal) -> Decimal | None:
    """Convert a USD amount to ARS multiplying by ``sell_rate`` using exact ``Decimal`` math."""
    if sell_rate <= ZERO:
        return None
    return (amount_usd * sell_rate).quantize(CENT, rounding=ROUND_HALF_UP)


def consolidate_summary_with_usd(
    summary: MonthlySummary,
    sell_rate: Decimal,
) -> MonthlySummary:
    """Fold USD incomes, fixed expenses and installments into ARS totals using ``sell_rate``.

    Original USD fields (``income_usd``, ``fixed_expenses_usd``, ``installments_usd``)
    and ``installment_items`` are preserved so the UI can show transparent breakdowns.
    """
    if sell_rate <= ZERO:
        return summary

    inc_usd_ars = convert_usd_to_ars(summary.income_usd, sell_rate) or ZERO
    fix_usd_ars = convert_usd_to_ars(summary.fixed_expenses_usd, sell_rate) or ZERO
    inst_usd_ars = convert_usd_to_ars(summary.installments_usd, sell_rate) or ZERO

    income_ars = (summary.income_ars + inc_usd_ars).quantize(CENT)
    fixed_ars = (summary.fixed_expenses + fix_usd_ars).quantize(CENT)
    installments_ars = (summary.installments + inst_usd_ars).quantize(CENT)
    total_expenses = (fixed_ars + summary.variable_expenses + installments_ars).quantize(CENT)
    balance_ars = (income_ars - total_expenses).quantize(CENT)

    return summary.model_copy(
        update={
            "income_ars": income_ars,
            "fixed_expenses": fixed_ars,
            "installments": installments_ars,
            "total_expenses": total_expenses,
            "balance_ars": balance_ars,
        }
    )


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


def format_percent(value: Decimal) -> str:
    """Format a percentage in Spanish style (e.g. ``Decimal('31.5')`` -> ``'31,5 %'``)."""
    return f"{str(value).replace('.', ',')} %"


def evaluate_budget_health(
    summary: MonthlySummary,
    rule: BudgetRule = DEFAULT_BUDGET_RULE,
) -> BudgetHealth:
    """Evaluate ``summary`` against ``rule`` (neutral flags when ARS income is zero)."""
    committed = (summary.fixed_expenses + summary.installments).quantize(CENT)
    if summary.income_ars <= ZERO:
        return BudgetHealth(
            rule=rule,
            committed_amount=committed,
            committed_pct=None,
            variable_pct=None,
            savings_pct=None,
            committed_over_limit=False,
            variable_over_limit=False,
            savings_on_target=False,
        )

    committed_pct = usage_percentage(committed, summary.income_ars)
    variable_pct = usage_percentage(summary.variable_expenses, summary.income_ars)
    savings_pct = usage_percentage(summary.balance_ars, summary.income_ars)

    return BudgetHealth(
        rule=rule,
        committed_amount=committed,
        committed_pct=committed_pct,
        variable_pct=variable_pct,
        savings_pct=savings_pct,
        committed_over_limit=(
            committed_pct is not None and committed_pct > Decimal(rule.committed_pct)
        ),
        variable_over_limit=(
            variable_pct is not None and variable_pct > Decimal(rule.variable_pct)
        ),
        savings_on_target=(savings_pct is not None and savings_pct >= Decimal(rule.savings_pct)),
    )
