"""Seed AAA tests for T4.3 pure Telegram message parser (`modules/telegram/parser.py`)."""

from __future__ import annotations

from decimal import Decimal

import pytest

from core.errors import ValidationDomainError
from modules.telegram.parser import (
    CategoryOption,
    ParsedInstallment,
    ParsedVariableExpense,
    parse_telegram_message,
)

SAMPLE_CATEGORIES: tuple[CategoryOption, ...] = (
    CategoryOption(id=3, nombre="Comida"),
    CategoryOption(id=6, nombre="Salidas y ocio"),
    CategoryOption(id=8, nombre="Compras"),
    CategoryOption(id=9, nombre="Educación"),
)


def test_parse_telegram_message_installment_with_category_returns_parsed_installment() -> None:
    # Arrange: installment purchase syntax with total amount, category, installment count, concept.
    raw_message = "85000 compras 6c zapatillas"

    # Act: parse the raw message against the current category catalog.
    result = parse_telegram_message(raw_message, categories=SAMPLE_CATEGORIES)

    # Assert: exact Decimal total, matched category ID/name, installment count, and concept.
    assert result == ParsedInstallment(
        monto_total=Decimal("85000.00"),
        moneda="ARS",
        cant_cuotas=6,
        categoria_id=8,
        categoria_nombre="Compras",
        concepto="zapatillas",
    )


def test_parse_telegram_message_expense_without_category_leaves_category_none_for_buttons() -> None:
    # Arrange: variable expense using Argentine decimal comma and no matching category token.
    raw_message = "2500,50 café con leche"

    # Act: parse the message so the service layer knows whether to prompt inline category buttons.
    result = parse_telegram_message(raw_message, categories=SAMPLE_CATEGORIES)

    # Assert: amount is normalized to exact Decimal and missing category keeps `categoria_id=None`.
    assert result == ParsedVariableExpense(
        monto=Decimal("2500.50"),
        categoria_id=None,
        categoria_nombre=None,
        concepto="café con leche",
    )


def test_parse_telegram_message_non_positive_amount_raises_validation_error() -> None:
    # Arrange: zero amount must never pass parsing into persistence services.
    raw_message = "0 comida café"

    # Act & Assert: parser rejects non-positive monetary values with an explicit domain error.
    with pytest.raises(ValidationDomainError) as exc_info:
        parse_telegram_message(raw_message, categories=SAMPLE_CATEGORIES)

    assert exc_info.value.code == "invalid_amount"
