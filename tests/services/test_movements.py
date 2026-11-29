"""Integration tests for movement registration use cases against PostgreSQL."""

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy.orm import Session

from core.exceptions import NotFoundError
from domain.enums import Currency, IncomeType
from domain.schemas import (
    IncomeCreate,
    InstallmentPurchaseCreate,
    MovementKind,
    VariableExpenseCreate,
)
from services.movements import (
    delete_income,
    delete_installment_purchase,
    delete_variable_expense,
    list_categories,
    list_movements_for_month,
    register_income,
    register_installment_purchase,
    register_variable_expense,
)

D = Decimal


class TestCategories:
    def test_lists_all_ten_seeded_categories(self, db_session: Session) -> None:
        categories = list_categories(db_session)

        assert len(categories) == 10
        assert "Comida" in {cat.name for cat in categories}


class TestRegisterVariableExpense:
    def test_registers_minimal_expense_and_resolves_category_case_insensitively(
        self, db_session: Session
    ) -> None:
        created = register_variable_expense(
            db_session,
            VariableExpenseCreate(
                amount=D("4500.50"),
                category="comida",
                occurred_on=date(2026, 11, 24),
            ),
        )

        assert created.id > 0
        assert created.category == "Comida"
        assert created.amount == D("4500.50")
        assert created.concept is None
        assert created.created_at.tzinfo is not None

    def test_registers_expense_with_concept(self, db_session: Session) -> None:
        created = register_variable_expense(
            db_session,
            VariableExpenseCreate(
                amount=D("2500.00"),
                category="Comida",
                occurred_on=date(2026, 11, 24),
                concept="Café con Pablo",
            ),
        )

        assert created.concept == "Café con Pablo"

    def test_raises_not_found_for_unknown_category(self, db_session: Session) -> None:
        with pytest.raises(NotFoundError, match="Inexistente"):
            register_variable_expense(
                db_session,
                VariableExpenseCreate(amount=D("1000.00"), category="Inexistente"),
            )


class TestRegisterIncome:
    def test_registers_ars_income(self, db_session: Session) -> None:
        created = register_income(
            db_session,
            IncomeCreate(
                amount=D("1200000.00"),
                concept="Sueldo noviembre",
                kind=IncomeType.SALARY,
                occurred_on=date(2026, 11, 1),
            ),
        )

        assert created.id > 0
        assert created.currency is Currency.ARS
        assert created.kind is IncomeType.SALARY
        assert created.amount == D("1200000.00")

    def test_registers_usd_income(self, db_session: Session) -> None:
        created = register_income(
            db_session,
            IncomeCreate(
                amount=D("350.00"),
                concept="Freelance",
                kind=IncomeType.OTHER,
                currency=Currency.USD,
                occurred_on=date(2026, 11, 15),
            ),
        )

        assert created.currency is Currency.USD
        assert created.amount == D("350.00")


class TestRegisterInstallmentPurchase:
    def test_registers_purchase_with_surcharge_and_returns_financed_total(
        self, db_session: Session
    ) -> None:
        created = register_installment_purchase(
            db_session,
            InstallmentPurchaseCreate(
                concept="Zapatillas",
                category="compras",
                total_amount=D("100000.00"),
                installment_count=6,
                first_installment_month=date(2026, 12, 1),
                interest_rate_pct=D("20"),
                purchase_date=date(2026, 11, 20),
            ),
        )

        assert created.id > 0
        assert created.category == "Compras"
        assert created.financed_total == D("120000.00")

    def test_registers_purchase_with_actual_installment_amount(self, db_session: Session) -> None:
        created = register_installment_purchase(
            db_session,
            InstallmentPurchaseCreate(
                concept="Notebook",
                category="Compras",
                total_amount=D("600000.00"),
                installment_count=3,
                first_installment_month=date(2026, 12, 1),
                actual_installment_amount=D("210000.00"),
            ),
        )

        assert created.financed_total == D("630000.00")

    def test_raises_not_found_for_unknown_category(self, db_session: Session) -> None:
        with pytest.raises(NotFoundError, match="Viajes"):
            register_installment_purchase(
                db_session,
                InstallmentPurchaseCreate(
                    concept="Pasaje",
                    category="Viajes",
                    total_amount=D("100000.00"),
                    installment_count=3,
                    first_installment_month=date(2026, 12, 1),
                ),
            )


class TestListAndDeleteMovements:
    def test_lists_month_movements_ordered_newest_first_and_deletes_each_kind(
        self, db_session: Session
    ) -> None:
        income = register_income(
            db_session,
            IncomeCreate(
                amount=D("900000.00"),
                concept="Sueldo",
                kind=IncomeType.SALARY,
                occurred_on=date(2026, 11, 1),
            ),
        )
        expense = register_variable_expense(
            db_session,
            VariableExpenseCreate(
                amount=D("3500.00"),
                category="Comida",
                concept="Café",
                occurred_on=date(2026, 11, 10),
            ),
        )
        purchase = register_installment_purchase(
            db_session,
            InstallmentPurchaseCreate(
                concept="Zapatillas",
                category="Compras",
                total_amount=D("90000.00"),
                installment_count=3,
                first_installment_month=date(2026, 12, 1),
                purchase_date=date(2026, 11, 20),
            ),
        )

        listed = list_movements_for_month(db_session, month=date(2026, 11, 1))

        assert [(item.kind, item.id) for item in listed] == [
            (MovementKind.INSTALLMENT_PURCHASE, purchase.id),
            (MovementKind.VARIABLE_EXPENSE, expense.id),
            (MovementKind.INCOME, income.id),
        ]

        delete_variable_expense(db_session, expense.id)
        delete_income(db_session, income.id)
        delete_installment_purchase(db_session, purchase.id)

        assert list_movements_for_month(db_session, month=date(2026, 11, 1)) == []

    def test_delete_raises_not_found_for_unknown_ids(self, db_session: Session) -> None:
        with pytest.raises(NotFoundError):
            delete_variable_expense(db_session, 999_999)
        with pytest.raises(NotFoundError):
            delete_income(db_session, 999_999)
        with pytest.raises(NotFoundError):
            delete_installment_purchase(db_session, 999_999)
