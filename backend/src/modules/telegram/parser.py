"""Pure Telegram message parser for quick financial capture and `/saldo` (zero DB/HTTP/float)."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

from core.errors import ValidationDomainError
from core.money import CurrencyCode, validate_positive_money

MIN_INSTALLMENT_COUNT = 1
MAX_INSTALLMENT_COUNT = 120
MAX_CONCEPT_LENGTH = 120

TelegramIncomeType = Literal["sueldo", "bono", "otro"]

_VALID_INCOME_TYPES: dict[str, TelegramIncomeType] = {
    "sueldo": "sueldo",
    "bono": "bono",
    "otro": "otro",
}
_INCOME_DEFAULT_CONCEPT: dict[TelegramIncomeType, str] = {
    "sueldo": "Sueldo",
    "bono": "Bono",
    "otro": "Ingreso",
}
# Accept only explicit currency codes (never natural nouns like "dolar"/"pesos") so concepts such
# as "+50000 venta dolares" are never silently misclassified as USD.
_CURRENCY_ALIASES: dict[str, CurrencyCode] = {
    "ars": "ARS",
    "usd": "USD",
    "u$s": "USD",
    "us$": "USD",
}

_INSTALLMENT_TOKEN_RE = re.compile(r"^(\d+)[cC]$")
_AR_THOUSANDS_ONLY_RE = re.compile(r"^[1-9]\d{0,2}(?:\.\d{3})+$")
_US_THOUSANDS_ONLY_RE = re.compile(r"^[1-9]\d{0,2}(?:,\d{3})+$")
_AR_MIXED_DECIMAL_RE = re.compile(r"^[1-9]\d{0,2}(?:\.\d{3})+,\d{1,2}$")
_US_MIXED_DECIMAL_RE = re.compile(r"^[1-9]\d{0,2}(?:,\d{3})+\.\d{1,2}$")
_PLAIN_DECIMAL_RE = re.compile(r"^\d+(?:[.,]\d{1,2})?$")


@dataclass(frozen=True, slots=True)
class CategoryOption:
    """Lightweight category descriptor injected from `categories.service`."""

    id: int
    nombre: str


@dataclass(frozen=True, slots=True)
class ParsedHelpCommand:
    """User requested usage instructions (`/start`, `/ayuda`, `/help`)."""

    kind: Literal["help"] = "help"


@dataclass(frozen=True, slots=True)
class ParsedBalanceCommand:
    """User requested the live current-month balance (`/saldo`)."""

    kind: Literal["balance"] = "balance"


@dataclass(frozen=True, slots=True)
class ParsedVariableExpense:
    """Quick variable expense (`2500 comida café` or `2500 café` without category)."""

    monto: Decimal
    categoria_id: int | None
    categoria_nombre: str | None
    concepto: str | None
    kind: Literal["variable_expense"] = "variable_expense"


@dataclass(frozen=True, slots=True)
class ParsedIncome:
    """Quick income entry (`+500000 sueldo`, `+1200 usd bono freelance`)."""

    monto: Decimal
    moneda: CurrencyCode
    tipo: TelegramIncomeType
    concepto: str
    kind: Literal["income"] = "income"


@dataclass(frozen=True, slots=True)
class ParsedInstallment:
    """Quick installment purchase (`85000 compras 6c zapatillas` or `85000 6c zapatillas`)."""

    monto_total: Decimal
    moneda: CurrencyCode
    cant_cuotas: int
    categoria_id: int | None
    categoria_nombre: str | None
    concepto: str | None
    kind: Literal["installment"] = "installment"


type ParsedTelegramInput = (
    ParsedHelpCommand
    | ParsedBalanceCommand
    | ParsedVariableExpense
    | ParsedIncome
    | ParsedInstallment
)


def _normalize_lookup(raw: str) -> str:
    """Lowercase, strip accents, and collapse whitespace for accent-insensitive matching."""
    decomposed = unicodedata.normalize("NFKD", raw)
    without_marks = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return " ".join(without_marks.lower().split())


def _normalize_amount_token(raw_token: str) -> str:
    """Normalize Argentine/US formatted positive numeric strings into canonical `Decimal` syntax."""
    cleaned = raw_token.strip()
    if cleaned.startswith("$"):
        cleaned = cleaned[1:].strip()

    if not cleaned:
        raise ValidationDomainError("Amount cannot be empty.", code="invalid_amount")

    if _AR_MIXED_DECIMAL_RE.fullmatch(cleaned):
        return cleaned.replace(".", "").replace(",", ".")
    if _US_MIXED_DECIMAL_RE.fullmatch(cleaned):
        return cleaned.replace(",", "")
    if _AR_THOUSANDS_ONLY_RE.fullmatch(cleaned):
        return cleaned.replace(".", "")
    if _US_THOUSANDS_ONLY_RE.fullmatch(cleaned):
        return cleaned.replace(",", "")
    if _PLAIN_DECIMAL_RE.fullmatch(cleaned):
        return cleaned.replace(",", ".")

    raise ValidationDomainError(
        f"Invalid amount '{raw_token}'. Use digits with optional 2 decimals (e.g. 2500,50).",
        code="invalid_amount",
    )


def parse_amount_token(raw_token: str) -> Decimal:
    """Parse a Telegram amount token into a strictly positive 2-decimal `Decimal`."""
    normalized = _normalize_amount_token(raw_token)
    return validate_positive_money(normalized, field_name="monto")


def _validate_optional_concept(tokens: Sequence[str]) -> str | None:
    """Join remaining tokens into a bounded optional concept string."""
    concept = " ".join(tokens).strip()
    if not concept:
        return None
    if len(concept) > MAX_CONCEPT_LENGTH:
        raise ValidationDomainError(
            f"Concept must be at most {MAX_CONCEPT_LENGTH} characters.",
            code="invalid_concept_length",
        )
    return concept


def _match_category_prefix(
    tokens: Sequence[str],
    categories: Sequence[CategoryOption],
) -> tuple[CategoryOption | None, list[str]]:
    """Match a category at the start of `tokens` (longest exact name first, then unique 1st word).

    Returns `(matched_category, remaining_tokens)` preserving original casing in remaining tokens.
    """
    if not tokens or not categories:
        return None, list(tokens)

    normalized_tokens = [_normalize_lookup(token) for token in tokens]
    prepared: list[tuple[CategoryOption, list[str]]] = [
        (cat, _normalize_lookup(cat.nombre).split())
        for cat in categories
        if _normalize_lookup(cat.nombre)
    ]

    # Try longest multi-word category names first so "Salidas y ocio" wins over shorter prefixes.
    for category, cat_words in sorted(prepared, key=lambda item: len(item[1]), reverse=True):
        word_count = len(cat_words)
        if len(normalized_tokens) >= word_count and normalized_tokens[:word_count] == cat_words:
            return category, list(tokens[word_count:])

    # Convenience for mobile: match the first word of a multi-word category (e.g. "salidas" ->
    # "Salidas y ocio") only when that first word uniquely identifies one category.
    first_token = normalized_tokens[0]
    first_word_matches = [
        category
        for category, cat_words in prepared
        if len(cat_words) > 1 and cat_words[0] == first_token
    ]
    if len(first_word_matches) == 1:
        return first_word_matches[0], list(tokens[1:])

    return None, list(tokens)


def _extract_leading_currency(tokens: Sequence[str]) -> tuple[CurrencyCode, list[str]]:
    """Extract an optional leading currency code right after the amount, defaulting to ARS.

    Only inspects position 0 so concepts like `+500000 venta usd` keep their ARS currency intact.
    """
    if not tokens:
        return "ARS", []

    first_currency = _CURRENCY_ALIASES.get(_normalize_lookup(tokens[0]))
    if first_currency is not None:
        return first_currency, list(tokens[1:])

    return "ARS", list(tokens)


def _extract_installment_count(tokens: Sequence[str]) -> tuple[int | None, list[str]]:
    """Find and validate an installment token (`6c`, `12C`), rejecting duplicates/out-of-range."""
    found_count: int | None = None
    remaining: list[str] = []

    for token in tokens:
        match = _INSTALLMENT_TOKEN_RE.fullmatch(token)
        if match is None:
            remaining.append(token)
            continue

        if found_count is not None:
            raise ValidationDomainError(
                "Only one installment count token (e.g. 6c) can be specified.",
                code="multiple_installment_tokens",
            )
        count = int(match.group(1))
        if count < MIN_INSTALLMENT_COUNT or count > MAX_INSTALLMENT_COUNT:
            raise ValidationDomainError(
                f"Installment count must be between {MIN_INSTALLMENT_COUNT} "
                f"and {MAX_INSTALLMENT_COUNT}.",
                code="invalid_installment_count",
            )
        found_count = count

    return found_count, remaining


def _parse_slash_command(command_token: str) -> ParsedHelpCommand | ParsedBalanceCommand:
    """Parse supported Telegram slash commands, stripping any `@botname` suffix."""
    base_command = command_token.split("@", maxsplit=1)[0].lower()
    if base_command == "/saldo":
        return ParsedBalanceCommand()
    if base_command in {"/start", "/ayuda", "/help"}:
        return ParsedHelpCommand()

    raise ValidationDomainError(
        f"Unknown command '{base_command}'.",
        code="unknown_command",
    )


def _parse_income_tokens(amount_token: str, rest_tokens: Sequence[str]) -> ParsedIncome:
    """Parse `+monto [usd|ars] [sueldo|bono|otro] [concepto]` into a `ParsedIncome`."""
    monto = parse_amount_token(amount_token[1:])
    moneda, remaining = _extract_leading_currency(rest_tokens)

    tipo: TelegramIncomeType = "otro"
    if remaining:
        matched_type = _VALID_INCOME_TYPES.get(_normalize_lookup(remaining[0]))
        if matched_type is not None:
            tipo = matched_type
            remaining = remaining[1:]

    concepto = _validate_optional_concept(remaining) or _INCOME_DEFAULT_CONCEPT[tipo]
    return ParsedIncome(monto=monto, moneda=moneda, tipo=tipo, concepto=concepto)


def parse_telegram_message(
    raw_text: str,
    *,
    categories: Sequence[CategoryOption] = (),
) -> ParsedTelegramInput:
    """Parse a raw Telegram text message into a strongly typed domain intent.

    Supported formats:
    - `/saldo` -> live current-month balance summary
    - `/start`, `/ayuda`, `/help` -> quick usage guide
    - `+500000 sueldo [concepto]` / `+1200 usd bono freelance` -> income
    - `85000 compras 6c zapatillas` / `85000 6c zapatillas` -> installment purchase
    - `2500 comida café` / `2500 café` -> variable expense (category optional -> inline buttons)
    """
    tokens = raw_text.strip().split()
    if not tokens:
        raise ValidationDomainError("Message cannot be blank.", code="empty_message")

    first = tokens[0]
    if first.startswith("/"):
        return _parse_slash_command(first)

    if first.startswith("+"):
        return _parse_income_tokens(first, tokens[1:])

    # Require a numeric-looking leading token so free-form chat text gets a clear format error.
    amount_candidate = first[1:] if first.startswith("$") else first
    if not amount_candidate or not (
        amount_candidate[0].isdigit() or amount_candidate.startswith("-")
    ):
        raise ValidationDomainError(
            "Message must start with an amount (e.g. '2500 comida café') or a command (/saldo).",
            code="invalid_message_format",
        )

    monto = parse_amount_token(first)
    moneda, rest_without_currency = _extract_leading_currency(tokens[1:])

    installment_count, remaining_for_category = _extract_installment_count(rest_without_currency)
    if installment_count is not None:
        matched_category, concept_tokens = _match_category_prefix(
            remaining_for_category,
            categories,
        )
        concepto = _validate_optional_concept(concept_tokens)
        return ParsedInstallment(
            monto_total=monto,
            moneda=moneda,
            cant_cuotas=installment_count,
            categoria_id=matched_category.id if matched_category is not None else None,
            categoria_nombre=matched_category.nombre if matched_category is not None else None,
            concepto=concepto,
        )

    # Variable expenses are strictly ARS; reject explicit USD to avoid silently saving as ARS.
    if moneda == "USD":
        raise ValidationDomainError(
            "Variable expenses only support ARS currency.",
            code="unsupported_variable_expense_currency",
        )

    matched_category, concept_tokens = _match_category_prefix(rest_without_currency, categories)
    concepto = _validate_optional_concept(concept_tokens)
    return ParsedVariableExpense(
        monto=monto,
        categoria_id=matched_category.id if matched_category is not None else None,
        categoria_nombre=matched_category.nombre if matched_category is not None else None,
        concepto=concepto,
    )
