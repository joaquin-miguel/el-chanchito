"""Unit tests for Pydantic input schemas (no database required)."""

from datetime import date, datetime
from decimal import Decimal

import pytest
from pydantic import ValidationError

from core.clock import TIMEZONE, today
from domain.enums import Currency, IncomeType
from domain.schemas import (
    IncomeCreate,
    InstallmentPurchaseCreate,
    VariableExpenseCreate,
)

D = Decimal


class TestVariableExpenseCreate:
    def test_minimal_payload_uses_today_and_none_concept(self) -> None:
        expense = VariableExpenseCreate(amount=D("2500.00"), category="Comida")

        assert expense.amount == D("2500.00")
        assert expense.category == "Comida"
        assert expense.occurred_on == today()
        assert expense.concept is None

    def test_strips_whitespace_and_turns_blank_concept_into_none(self) -> None:
        expense = VariableExpenseCreate(amount=D("1200.50"), category="  Comida  ", concept="   ")

        assert expense.category == "Comida"
        assert expense.concept is None

    def test_rejects_too_long_concept(self) -> None:
        with pytest.raises(ValidationError, match="at most 200"):
            VariableExpenseCreate(amount=D("100"), category="Comida", concept="x" * 201)

    def test_rejects_float_amount(self) -> None:
        with pytest.raises(ValidationError, match="float is not allowed"):
            VariableExpenseCreate(amount=2500.5, category="Comida")  # type: ignore[arg-type]

    @pytest.mark.parametrize("amount", [D("0"), D("-10.00")])
    def test_rejects_non_positive_amount(self, amount: Decimal) -> None:
        with pytest.raises(ValidationError, match="greater than"):
            VariableExpenseCreate(amount=amount, category="Comida")

    def test_rejects_blank_category(self) -> None:
        with pytest.raises(ValidationError, match="at least 1 character"):
            VariableExpenseCreate(amount=D("100"), category="   ")

    def test_rejects_datetime_as_occurred_on(self) -> None:
        with pytest.raises(ValidationError, match="not a datetime"):
            VariableExpenseCreate(
                amount=D("100"),
                category="Comida",
                occurred_on=datetime(2026, 11, 24, 10, 0, tzinfo=TIMEZONE),
            )

    def test_rejects_unknown_fields(self) -> None:
        with pytest.raises(ValidationError, match="extra"):
            VariableExpenseCreate(amount=D("100"), category="Comida", medio_pago="tarjeta")  # type: ignore[call-arg]


class TestIncomeCreate:
    def test_defaults_to_ars_and_today(self) -> None:
        income = IncomeCreate(
            amount=D("850000.00"), concept="Sueldo noviembre", kind=IncomeType.SALARY
        )

        assert income.currency is Currency.ARS
        assert income.occurred_on == today()

    def test_accepts_usd_currency_and_string_enum(self) -> None:
        income = IncomeCreate(
            amount=D("500.00"),
            concept="Bono anual",
            kind=IncomeType.BONUS,
            currency=Currency.USD,
            occurred_on=date(2026, 11, 10),
        )

        assert income.currency is Currency.USD
        assert income.kind is IncomeType.BONUS

    def test_rejects_blank_concept(self) -> None:
        with pytest.raises(ValidationError, match="at least 1 character"):
            IncomeCreate(amount=D("100"), concept="   ", kind=IncomeType.OTHER)


class TestInstallmentPurchaseCreate:
    def test_normalizes_first_month_and_builds_plan(self) -> None:
        purchase = InstallmentPurchaseCreate(
            concept="Zapatillas",
            category="Compras",
            total_amount=D("85000.00"),
            installment_count=6,
            first_installment_month=date(2026, 12, 15),
            purchase_date=date(2026, 11, 20),
        )

        assert purchase.first_installment_month == date(2026, 12, 1)
        assert purchase.to_plan().financed_total == D("85000.00")

    def test_allows_purchase_date_inside_first_installment_month(self) -> None:
        purchase = InstallmentPurchaseCreate(
            concept="Monitor",
            category="Compras",
            total_amount=D("200000.00"),
            installment_count=3,
            first_installment_month=date(2026, 11, 1),
            purchase_date=date(2026, 11, 28),
        )

        assert purchase.purchase_date == date(2026, 11, 28)

    def test_rejects_purchase_date_after_first_installment_month(self) -> None:
        with pytest.raises(ValidationError, match="purchase_date"):
            InstallmentPurchaseCreate(
                concept="Monitor",
                category="Compras",
                total_amount=D("200000.00"),
                installment_count=3,
                first_installment_month=date(2026, 11, 1),
                purchase_date=date(2026, 12, 1),
            )

    def test_rejects_infeasible_plan_through_domain_rule(self) -> None:
        with pytest.raises(ValidationError, match="at least one cent"):
            InstallmentPurchaseCreate(
                concept="Caramelo",
                category="Otros",
                total_amount=D("0.02"),
                installment_count=3,
                first_installment_month=date(2026, 11, 1),
            )
