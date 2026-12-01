"""Pure unit tests for the Telegram message parser (zero Telegram, HTTP or DB dependencies)."""

from datetime import date
from decimal import Decimal

import pytest

from bot.parser import (
    BalanceCommand,
    HelpCommand,
    ParsedIncome,
    ParsedInstallmentPurchase,
    ParsedVariableExpense,
    ParseError,
    parse_message,
)
from domain.enums import Currency, IncomeType

D = Decimal


class TestVariableExpenseParsing:
    def test_parses_amount_shortcut_and_concept_as_decimal(self) -> None:
        result = parse_message("4.500,50 com empanadas al horno")
        assert result == ParsedVariableExpense(
            amount=D("4500.50"),
            category="Comida",
            concept="empanadas al horno",
        )

    def test_resolves_accent_insensitive_and_multiword_categories(self) -> None:
        assert parse_message("12000 educacion libro python") == ParsedVariableExpense(
            amount=D("12000"),
            category="Educación",
            concept="libro python",
        )
        assert parse_message("8500 salidas y ocio cine") == ParsedVariableExpense(
            amount=D("8500"),
            category="Salidas y ocio",
            concept="cine",
        )
        assert parse_message("3200 uber") == ParsedVariableExpense(
            amount=D("3200"),
            category="Transporte",
            concept=None,
        )

    def test_missing_category_returns_none_to_trigger_buttons(self) -> None:
        assert parse_message("4500 empanadas") == ParsedVariableExpense(
            amount=D("4500"),
            category=None,
            concept="empanadas",
        )
        assert parse_message("4500") == ParsedVariableExpense(
            amount=D("4500"),
            category=None,
            concept=None,
        )


class TestIncomeParsing:
    def test_parses_ars_and_usd_incomes_with_kind_detection(self) -> None:
        assert parse_message("+150000 sueldo") == ParsedIncome(
            amount=D("150000"),
            currency=Currency.ARS,
            kind=IncomeType.SALARY,
            concept="Sueldo",
        )
        assert parse_message("+200 usd bono q4") == ParsedIncome(
            amount=D("200"),
            currency=Currency.USD,
            kind=IncomeType.BONUS,
            concept="bono q4",
        )
        assert parse_message("+ 50000 venta bici") == ParsedIncome(
            amount=D("50000"),
            currency=Currency.ARS,
            kind=IncomeType.OTHER,
            concept="venta bici",
        )


class TestInstallmentParsing:
    def test_parses_installments_with_and_without_surcharge(self) -> None:
        assert parse_message("120000 6c compras zapatillas") == ParsedInstallmentPurchase(
            total_amount=D("120000"),
            installment_count=6,
            interest_rate_pct=D("0"),
            category="Compras",
            concept="zapatillas",
        )
        assert parse_message("120000 6c 20% compras tele") == ParsedInstallmentPurchase(
            total_amount=D("120000"),
            installment_count=6,
            interest_rate_pct=D("20"),
            category="Compras",
            concept="tele",
        )
        assert parse_message("90000 3c auriculares") == ParsedInstallmentPurchase(
            total_amount=D("90000"),
            installment_count=3,
            interest_rate_pct=D("0"),
            category=None,
            concept="auriculares",
        )
        assert parse_message("300 usd 3c compras auriculares") == ParsedInstallmentPurchase(
            total_amount=D("300"),
            installment_count=3,
            interest_rate_pct=D("0"),
            category="Compras",
            concept="auriculares",
            currency=Currency.USD,
        )

    @pytest.mark.parametrize("bad", ["120000 0c compras", "120000 121c compras", "120000 6c -5%"])
    def test_rejects_invalid_installment_count_or_rate(self, bad: str) -> None:
        with pytest.raises(ParseError):
            parse_message(bad)


class TestCommandsAndErrors:
    def test_parses_balance_and_help_commands(self) -> None:
        assert parse_message("/saldo") == BalanceCommand(month=None)
        assert parse_message("/saldo@chanchito_bot 2026-10") == BalanceCommand(
            month=date(2026, 10, 1)
        )
        assert parse_message("/ayuda") == HelpCommand()
        assert parse_message("/start") == HelpCommand()

    def test_unknown_command_reminds_edit_delete_are_web_only(self) -> None:
        with pytest.raises(ParseError, match="editar o eliminar"):
            parse_message("/borrar 12")

    @pytest.mark.parametrize(
        "bad", ["", "   ", "hola mundo", "0 comida", "-500 comida", "/saldo 99"]
    )
    def test_rejects_invalid_messages(self, bad: str) -> None:
        with pytest.raises(ParseError):
            parse_message(bad)
