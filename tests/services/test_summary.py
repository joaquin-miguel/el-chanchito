"""Integration tests for the live monthly summary use case against PostgreSQL."""

from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from domain.enums import Currency, IncomeType
from domain.schemas import (
    IncomeCreate,
    InstallmentPurchaseCreate,
    VariableExpenseCreate,
)
from repositories import categories as category_repo
from repositories.models import FixedExpense
from services.movements import (
    register_income,
    register_installment_purchase,
    register_variable_expense,
)
from services.summary import get_monthly_summary

D = Decimal


def _add_fixed_expense(
    session: Session,
    *,
    concept: str,
    category_name: str,
    amount: Decimal,
    valid_from: date,
    valid_to: date | None = None,
) -> None:
    category = category_repo.get_by_name(session, category_name)
    assert category is not None
    session.add(
        FixedExpense(
            concept=concept,
            category_id=category.id,
            amount=amount,
            valid_from=valid_from,
            valid_to=valid_to,
        )
    )
    session.flush()


class TestMonthlySummary:
    def test_empty_month_returns_all_zeros(self, db_session: Session) -> None:
        summary = get_monthly_summary(db_session, month=date(2026, 11, 15))

        assert summary.month == date(2026, 11, 1)
        assert summary.income_ars == D("0.00")
        assert summary.income_usd == D("0.00")
        assert summary.fixed_expenses == D("0.00")
        assert summary.variable_expenses == D("0.00")
        assert summary.installments == D("0.00")
        assert summary.total_expenses == D("0.00")
        assert summary.balance_ars == D("0.00")
        assert summary.installment_items == ()

    def test_aggregates_incomes_fixed_variables_and_installments(self, db_session: Session) -> None:
        # Incomes: 1.000.000 ARS + 200 USD in Nov 2026; Oct income must be ignored.
        register_income(
            db_session,
            IncomeCreate(
                amount=D("900000.00"),
                concept="Sueldo",
                kind=IncomeType.SALARY,
                occurred_on=date(2026, 11, 1),
            ),
        )
        register_income(
            db_session,
            IncomeCreate(
                amount=D("100000.00"),
                concept="Bono",
                kind=IncomeType.BONUS,
                occurred_on=date(2026, 11, 30),
            ),
        )
        register_income(
            db_session,
            IncomeCreate(
                amount=D("200.00"),
                concept="Freelance USD",
                kind=IncomeType.OTHER,
                currency=Currency.USD,
                occurred_on=date(2026, 11, 10),
            ),
        )
        register_income(
            db_session,
            IncomeCreate(
                amount=D("500000.00"),
                concept="Sueldo octubre",
                kind=IncomeType.SALARY,
                occurred_on=date(2026, 10, 31),
            ),
        )

        # Fixed expenses: Alquiler (open-ended) + Internet (ends Nov 30).
        # Expired gym (Oct) and future insurance (Dec) must be ignored.
        _add_fixed_expense(
            db_session,
            concept="Alquiler",
            category_name="Vivienda",
            amount=D("300000.00"),
            valid_from=date(2026, 1, 1),
            valid_to=None,
        )
        _add_fixed_expense(
            db_session,
            concept="Internet",
            category_name="Servicios",
            amount=D("25000.00"),
            valid_from=date(2026, 6, 1),
            valid_to=date(2026, 11, 30),
        )
        _add_fixed_expense(
            db_session,
            concept="Gimnasio",
            category_name="Salud",
            amount=D("20000.00"),
            valid_from=date(2026, 1, 1),
            valid_to=date(2026, 10, 31),
        )
        _add_fixed_expense(
            db_session,
            concept="Seguro futuro",
            category_name="Otros",
            amount=D("15000.00"),
            valid_from=date(2026, 12, 1),
            valid_to=None,
        )

        # Variable expenses: two in Nov (12.500), one in Dec (ignored).
        register_variable_expense(
            db_session,
            VariableExpenseCreate(
                amount=D("7500.00"), category="Comida", occurred_on=date(2026, 11, 5)
            ),
        )
        register_variable_expense(
            db_session,
            VariableExpenseCreate(
                amount=D("5000.00"), category="Transporte", occurred_on=date(2026, 11, 20)
            ),
        )
        register_variable_expense(
            db_session,
            VariableExpenseCreate(
                amount=D("9999.00"), category="Comida", occurred_on=date(2026, 12, 1)
            ),
        )

        # Installments:
        # 1) Active in Nov: 100.00 in 3 interest-free starting Nov -> cuota 1/3 = 33.34
        # 2) Active in Nov (started Oct): 120.00 in 2 starting Oct -> cuota 2/2 = 60.00
        # 3) Already finished (Aug..Oct): ignored
        # 4) Starts in Dec: ignored
        register_installment_purchase(
            db_session,
            InstallmentPurchaseCreate(
                concept="Auriculares",
                category="Compras",
                total_amount=D("100.00"),
                installment_count=3,
                first_installment_month=date(2026, 11, 1),
            ),
        )
        register_installment_purchase(
            db_session,
            InstallmentPurchaseCreate(
                concept="Teclado",
                category="Compras",
                total_amount=D("120.00"),
                installment_count=2,
                first_installment_month=date(2026, 10, 1),
            ),
        )
        register_installment_purchase(
            db_session,
            InstallmentPurchaseCreate(
                concept="Compra vieja",
                category="Otros",
                total_amount=D("300.00"),
                installment_count=3,
                first_installment_month=date(2026, 8, 1),
            ),
        )
        register_installment_purchase(
            db_session,
            InstallmentPurchaseCreate(
                concept="Compra futura",
                category="Otros",
                total_amount=D("600.00"),
                installment_count=6,
                first_installment_month=date(2026, 12, 1),
            ),
        )

        summary = get_monthly_summary(db_session, month=date(2026, 11, 1))

        assert summary.income_ars == D("1000000.00")
        assert summary.income_usd == D("200.00")
        assert summary.fixed_expenses == D("325000.00")
        assert summary.variable_expenses == D("12500.00")
        assert summary.installments == D("93.34")
        assert summary.total_expenses == D("337593.34")
        assert summary.balance_ars == D("662406.66")
        assert [(item.concept, item.label, item.amount) for item in summary.installment_items] == [
            ("Teclado", "2/2", D("60.00")),
            ("Auriculares", "1/3", D("33.34")),
        ]

    def test_fixed_expense_changed_mid_month_is_not_double_counted(
        self, db_session: Session
    ) -> None:
        _add_fixed_expense(
            db_session,
            concept="Alquiler",
            category_name="Vivienda",
            amount=D("300000.00"),
            valid_from=date(2026, 1, 1),
            valid_to=date(2026, 6, 14),
        )
        _add_fixed_expense(
            db_session,
            concept="Alquiler",
            category_name="Vivienda",
            amount=D("350000.00"),
            valid_from=date(2026, 6, 15),
            valid_to=None,
        )

        may_summary = get_monthly_summary(db_session, month=date(2026, 5, 1))
        june_summary = get_monthly_summary(db_session, month=date(2026, 6, 1))

        assert may_summary.fixed_expenses == D("300000.00")
        assert june_summary.fixed_expenses == D("350000.00")

    def test_installment_crossing_year_boundary_appears_in_january(
        self, db_session: Session
    ) -> None:
        register_installment_purchase(
            db_session,
            InstallmentPurchaseCreate(
                concept="Silla",
                category="Compras",
                total_amount=D("100.00"),
                installment_count=3,
                first_installment_month=date(2026, 11, 1),
            ),
        )

        jan_summary = get_monthly_summary(db_session, month=date(2027, 1, 1))

        assert jan_summary.installments == D("33.33")
        assert len(jan_summary.installment_items) == 1
        assert jan_summary.installment_items[0].label == "3/3"

    def test_usd_fixed_and_installment_expenses_stay_separated_from_ars(
        self, db_session: Session
    ) -> None:
        register_income(
            db_session,
            IncomeCreate(
                amount=D("500000.00"),
                concept="Sueldo",
                kind=IncomeType.SALARY,
                occurred_on=date(2026, 11, 1),
            ),
        )
        category = category_repo.get_by_name(db_session, "Suscripciones")
        assert category is not None
        db_session.add(
            FixedExpense(
                concept="ChatGPT Plus",
                category_id=category.id,
                amount=D("20.00"),
                currency="USD",
                valid_from=date(2026, 1, 1),
            )
        )
        db_session.flush()

        register_installment_purchase(
            db_session,
            InstallmentPurchaseCreate(
                concept="Vuelo USD",
                category="Compras",
                total_amount=D("300.00"),
                currency=Currency.USD,
                installment_count=3,
                first_installment_month=date(2026, 11, 1),
            ),
        )

        summary = get_monthly_summary(db_session, month=date(2026, 11, 1))
        assert summary.fixed_expenses == D("0.00")
        assert summary.fixed_expenses_usd == D("20.00")
        assert summary.installments == D("0.00")
        assert summary.installments_usd == D("100.00")
        assert summary.total_expenses == D("0.00")
        assert summary.balance_ars == D("500000.00")
        assert summary.installment_items[0].currency is Currency.USD
