"""Pure message parser for the Telegram bot (zero Telegram, HTTP or DB dependencies).

Supported syntax (strictly ``Decimal``, never ``float``):
* Variable expense: ``4500 comida empanadas``, ``4500 com``, ``4500 empanadas`` (asks category)
* Income: ``+150000 sueldo``, ``+200 usd bono``, ``+50000 venta bici``
* Installments: ``120000 6c compras zapatillas``, ``120000 6c 20% compras tele``
* Commands: ``/saldo`` (or ``/saldo YYYY-MM``), ``/start``, ``/ayuda``
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Final

from pydantic import TypeAdapter, ValidationError

from bot.shortcuts import DEFAULT_SHORTCUT_LOOKUP, extract_category_and_concept, normalize_token
from core.exceptions import ElChanchitoError
from domain.enums import Currency, IncomeType
from domain.installments import MAX_INSTALLMENT_COUNT, MIN_INSTALLMENT_COUNT
from domain.money import ZERO, NonNegativePercentage, PositiveMoney

_POSITIVE_MONEY_ADAPTER: Final = TypeAdapter(PositiveMoney)
_NON_NEGATIVE_PCT_ADAPTER: Final = TypeAdapter(NonNegativePercentage)

_INSTALLMENT_TOKEN_RE: Final = re.compile(r"^(\d+)[cC]$")
_YEAR_MONTH_RE: Final = re.compile(r"^(\d{4})-(\d{2})$")

_USD_TOKENS: Final[frozenset[str]] = frozenset({"usd", "u$s", "us$", "dolar", "dolares"})
_ARS_TOKENS: Final[frozenset[str]] = frozenset({"ars", "peso", "pesos"})

_INCOME_KIND_TOKENS: Final[dict[str, tuple[IncomeType, str]]] = {
    "sueldo": (IncomeType.SALARY, "Sueldo"),
    "salario": (IncomeType.SALARY, "Sueldo"),
    "haberes": (IncomeType.SALARY, "Sueldo"),
    "bono": (IncomeType.BONUS, "Bono"),
    "aguinaldo": (IncomeType.BONUS, "Aguinaldo"),
    "sac": (IncomeType.BONUS, "Aguinaldo"),
    "premio": (IncomeType.BONUS, "Premio"),
    "otro": (IncomeType.OTHER, "Ingreso"),
    "extra": (IncomeType.OTHER, "Ingreso extra"),
}


class ParseError(ElChanchitoError):
    """Raised when an incoming Telegram message cannot be parsed into a valid intent."""


@dataclass(frozen=True)
class HelpCommand:
    """Show concise usage examples."""


@dataclass(frozen=True)
class BalanceCommand:
    """Query the live monthly summary (current month when ``month`` is ``None``)."""

    month: date | None = None


@dataclass(frozen=True)
class ParsedVariableExpense:
    """Variable expense ready to post (or awaiting category button if ``category`` is ``None``)."""

    amount: Decimal
    category: str | None
    concept: str | None


@dataclass(frozen=True)
class ParsedIncome:
    """Income movement ready to post."""

    amount: Decimal
    currency: Currency
    kind: IncomeType
    concept: str


@dataclass(frozen=True)
class ParsedInstallmentPurchase:
    """Installment purchase ready to post (or awaiting category button if ``category`` is None)."""

    total_amount: Decimal
    installment_count: int
    interest_rate_pct: Decimal
    category: str | None
    concept: str | None
    currency: Currency = Currency.ARS


type ParsedMessage = (
    HelpCommand | BalanceCommand | ParsedVariableExpense | ParsedIncome | ParsedInstallmentPurchase
)


def _parse_decimal_token(raw: str) -> Decimal:
    """Parse an Argentine or dot-decimal numeric string directly into ``Decimal``."""
    cleaned = raw.strip().lstrip("$").replace(" ", "")
    if not cleaned:
        raise ParseError("Falta un monto numérico válido.")

    if "," in cleaned and "." in cleaned:
        if cleaned.rfind(",") > cleaned.rfind("."):
            cleaned = cleaned.replace(".", "").replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
    elif "," in cleaned:
        cleaned = cleaned.replace(",", ".")

    try:
        value = Decimal(cleaned)
    except InvalidOperation as error:
        raise ParseError(f"No entendí el monto '{raw}'. Ejemplos: 4500 o 4500,50.") from error

    if not value.is_finite():
        raise ParseError(f"El monto '{raw}' no es un número finito.")
    return value


def _parse_positive_amount(raw: str) -> Decimal:
    value = _parse_decimal_token(raw)
    try:
        return _POSITIVE_MONEY_ADAPTER.validate_python(value)
    except ValidationError as error:
        raise ParseError(
            "El monto debe ser mayor a cero, con hasta 2 decimales y dentro del límite permitido."
        ) from error


def _parse_percentage_token(raw: str) -> Decimal:
    value = _parse_decimal_token(raw[:-1])
    try:
        return _NON_NEGATIVE_PCT_ADAPTER.validate_python(value)
    except ValidationError as error:
        raise ParseError(
            "El porcentaje de recargo debe ser >= 0 % y válido (ej. 15% o 20,5%)."
        ) from error


def _parse_command(tokens: list[str]) -> HelpCommand | BalanceCommand:
    command = tokens[0].split("@", maxsplit=1)[0].lower()
    args = tokens[1:]

    if command in {"/start", "/ayuda", "/help"}:
        return HelpCommand()

    if command == "/saldo":
        if not args:
            return BalanceCommand(month=None)
        if len(args) != 1:
            raise ParseError("Usá `/saldo` o `/saldo YYYY-MM` (ej. `/saldo 2026-10`).")
        match = _YEAR_MONTH_RE.match(args[0])
        if match is None:
            raise ParseError(
                "Formato de mes inválido. Usá `/saldo YYYY-MM` (ej. `/saldo 2026-10`)."
            )
        year, month_num = int(match.group(1)), int(match.group(2))
        try:
            parsed_month = date(year, month_num, 1)
        except ValueError as error:
            raise ParseError("Mes fuera de rango. Usá un mes entre 01 y 12.") from error
        return BalanceCommand(month=parsed_month)

    raise ParseError(
        f"Comando '{command}' no reconocido. Usá /saldo o /ayuda. "
        "Para editar o eliminar movimientos, hacelo desde la web."
    )


def _parse_income(tokens: list[str]) -> ParsedIncome:
    first = tokens[0][1:]
    if first:
        amount_token = first
        rest = tokens[1:]
    else:
        if len(tokens) < 2:
            raise ParseError("Falta el monto del ingreso. Ejemplo: `+150000 sueldo`.")
        amount_token = tokens[1]
        rest = tokens[2:]

    amount = _parse_positive_amount(amount_token)
    currency = Currency.ARS

    if rest:
        norm_curr = normalize_token(rest[0])
        if norm_curr in _USD_TOKENS:
            currency = Currency.USD
            rest = rest[1:]
        elif norm_curr in _ARS_TOKENS:
            currency = Currency.ARS
            rest = rest[1:]

    if not rest:
        return ParsedIncome(
            amount=amount,
            currency=currency,
            kind=IncomeType.OTHER,
            concept="Ingreso",
        )

    first_norm = normalize_token(rest[0])
    if first_norm in _INCOME_KIND_TOKENS:
        kind, default_label = _INCOME_KIND_TOKENS[first_norm]
        concept = " ".join(rest).strip() if len(rest) > 1 else default_label
    else:
        kind = IncomeType.OTHER
        concept = " ".join(rest).strip()

    return ParsedIncome(amount=amount, currency=currency, kind=kind, concept=concept)


def parse_message(
    text: str,
    *,
    shortcuts: Mapping[str, str] = DEFAULT_SHORTCUT_LOOKUP,
) -> ParsedMessage:
    """Parse a raw Telegram text message into a strongly typed domain intent."""
    stripped = text.strip()
    if not stripped:
        raise ParseError("Mensaje vacío. Escribí /ayuda para ver ejemplos.")

    tokens = stripped.split()
    if tokens[0].startswith("/"):
        return _parse_command(tokens)

    if tokens[0].startswith("+"):
        return _parse_income(tokens)

    try:
        amount = _parse_positive_amount(tokens[0])
    except ParseError as error:
        raise ParseError(
            "No pude leer el monto al inicio del mensaje. "
            "Ejemplos: `4500 com empanadas`, `+150000 sueldo`, `120000 6c compras zapatillas`, "
            "`/saldo`."
        ) from error

    rest = tokens[1:]
    installment_currency = Currency.ARS
    inst_rest = rest
    if len(rest) >= 2 and _INSTALLMENT_TOKEN_RE.match(rest[1]) is not None:
        first_curr = normalize_token(rest[0])
        if first_curr in _USD_TOKENS:
            installment_currency = Currency.USD
            inst_rest = rest[1:]
        elif first_curr in _ARS_TOKENS:
            inst_rest = rest[1:]

    if inst_rest:
        inst_match = _INSTALLMENT_TOKEN_RE.match(inst_rest[0])
        if inst_match is not None:
            installment_count = int(inst_match.group(1))
            if not (MIN_INSTALLMENT_COUNT <= installment_count <= MAX_INSTALLMENT_COUNT):
                raise ParseError(
                    f"La cantidad de cuotas debe estar entre {MIN_INSTALLMENT_COUNT} "
                    f"y {MAX_INSTALLMENT_COUNT}."
                )
            after_count = inst_rest[1:]
            interest_rate_pct = ZERO
            if after_count and after_count[0].endswith("%"):
                interest_rate_pct = _parse_percentage_token(after_count[0])
                after_count = after_count[1:]

            category, concept = extract_category_and_concept(after_count, shortcuts=shortcuts)
            return ParsedInstallmentPurchase(
                total_amount=amount,
                installment_count=installment_count,
                interest_rate_pct=interest_rate_pct,
                category=category,
                concept=concept,
                currency=installment_currency,
            )

    category, concept = extract_category_and_concept(rest, shortcuts=shortcuts)
    return ParsedVariableExpense(amount=amount, category=category, concept=concept)
