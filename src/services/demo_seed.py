"""Synthetic demo dataset loader for portfolio showcases and clean-clone onboarding.

Generates 6 months of realistic Argentine personal finance data relative to the current
month (incomes in ARS/USD, SCD Type 2 fixed expenses, variable expenses across all 10
categories, installment plans across all 3 pricing modes, exchange rate snapshots and a
multi-currency trip). Never uses ``float`` and refuses to overwrite non-empty databases
unless ``allow_non_empty=True`` is passed explicitly.
"""

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Final

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from core.clock import current_month, now, today
from core.exceptions import DomainError
from domain.enums import Currency, IncomeType, TripCategory, TripCurrency, TripItemStatus
from domain.months import add_months, first_day_of_month
from domain.schemas import (
    DEFAULT_BUDGET_RULE,
    FixedExpenseClose,
    FixedExpenseCreate,
    FixedExpenseUpdateAmount,
    IncomeCreate,
    InstallmentPurchaseCreate,
    TripCreate,
    TripItemCreate,
    VariableExpenseCreate,
)
from repositories import exchange_rates as rates_repo
from repositories import trips as trips_repo
from repositories.models import (
    ExchangeRate,
    FixedExpense,
    Income,
    InstallmentPurchase,
    Investment,
    MonthlyExpenseHistory,
    Trip,
    TripItem,
    VariableExpense,
)
from services import fixed_expenses as fixed_service
from services import movements as movements_service
from services import settings as settings_service
from services import trips as trips_service

D = Decimal

# Realistic monthly variable expense templates: (day_of_month, category, amount, concept).
_MONTHLY_VARIABLES: Final[tuple[tuple[int, str, str, str], ...]] = (
    (1, "Comida", "82500.00", "Supermercado quincenal"),
    (6, "Transporte", "24000.00", "Carga SUBE y traslados"),
    (9, "Comida", "31200.00", "Verdulería y carnicería"),
    (12, "Salidas y ocio", "46500.00", "Cena con amigos"),
    (15, "Salud", "19800.00", "Farmacia"),
    (18, "Comida", "78900.00", "Compra supermercado"),
    (21, "Salidas y ocio", "28500.00", "Cine y helado"),
    (24, "Compras", "35000.00", "Artículos para el hogar"),
    (26, "Educación", "22000.00", "Libro técnico"),
    (27, "Otros", "16500.00", "Regalo cumpleaños"),
)

# Mild month-to-month multiplier (exact Decimal) so charts show natural variation.
_MONTH_FACTORS: Final[tuple[Decimal, ...]] = (
    D("0.92"),
    D("0.96"),
    D("1.04"),
    D("0.98"),
    D("1.03"),
    D("1.00"),
)


@dataclass(frozen=True)
class DemoSeedSummary:
    """Counts of synthetic records created by ``seed_demo_data``."""

    incomes: int
    fixed_expense_rows: int
    variable_expenses: int
    installment_purchases: int
    exchange_rates: int
    trips: int
    trip_items: int


def _database_has_user_data(session: Session) -> bool:
    for model in (Income, FixedExpense, VariableExpense, InstallmentPurchase, Trip):
        count = session.scalar(select(func.count(model.id))) or 0
        if count > 0:
            return True
    return False


def _month_day(month: date, day: int) -> date:
    """Return ``day`` inside ``month``, clamped to the month's last calendar day."""
    last_day = (add_months(month, 1) - timedelta(days=1)).day
    return date(month.year, month.month, min(day, last_day))


def seed_demo_data(
    session: Session,
    *,
    reference_month: date | None = None,
    allow_non_empty: bool = False,
) -> DemoSeedSummary:
    """Populate 6 months of synthetic demo data relative to ``reference_month``.

    Raises:
        DomainError: if the database already contains operational records and
            ``allow_non_empty`` is ``False`` (prevents overwriting personal data).
    """
    if not allow_non_empty and _database_has_user_data(session):
        raise DomainError(
            "La base ya contiene datos cargados. Para proteger tus registros reales, "
            "el seed de ejemplo solo corre sobre una base vacía (o con --allow-non-empty)."
        )

    base = first_day_of_month(reference_month or current_month())
    months = [add_months(base, offset) for offset in range(-5, 1)]
    first_month = months[0]
    today_date = today()

    # 1. Incomes (6 monthly salaries with a raise + 1 bonus + 2 USD freelance incomes)
    incomes_count = 0
    for idx, month in enumerate(months):
        salary = D("1450000.00") if idx < 3 else D("1650000.00")
        movements_service.register_income(
            session,
            IncomeCreate(
                amount=salary,
                concept="Sueldo mensual (demo)",
                kind=IncomeType.SALARY,
                currency=Currency.ARS,
                occurred_on=_month_day(month, 2),
            ),
        )
        incomes_count += 1

    movements_service.register_income(
        session,
        IncomeCreate(
            amount=D("750000.00"),
            concept="Bono semestral (demo)",
            kind=IncomeType.BONUS,
            currency=Currency.ARS,
            occurred_on=_month_day(months[3], 15),
        ),
    )
    movements_service.register_income(
        session,
        IncomeCreate(
            amount=D("250.00"),
            concept="Proyecto freelance (demo)",
            kind=IncomeType.OTHER,
            currency=Currency.USD,
            occurred_on=_month_day(months[2], 18),
        ),
    )
    movements_service.register_income(
        session,
        IncomeCreate(
            amount=D("300.00"),
            concept="Consultoría datos (demo)",
            kind=IncomeType.OTHER,
            currency=Currency.USD,
            occurred_on=_month_day(months[5], 10),
        ),
    )
    incomes_count += 3

    # 2. Fixed expenses with real SCD Type 2 history (price increases + closed subscription)
    rent = fixed_service.register_fixed_expense(
        session,
        FixedExpenseCreate(
            concept="Alquiler (demo)",
            category="Vivienda",
            amount=D("380000.00"),
            valid_from=first_month,
        ),
    )
    fixed_service.update_fixed_expense_amount(
        session,
        rent.id,
        FixedExpenseUpdateAmount(new_amount=D("430000.00"), effective_from=months[3]),
    )

    internet = fixed_service.register_fixed_expense(
        session,
        FixedExpenseCreate(
            concept="Internet fibra (demo)",
            category="Servicios",
            amount=D("32000.00"),
            valid_from=first_month,
        ),
    )
    fixed_service.update_fixed_expense_amount(
        session,
        internet.id,
        FixedExpenseUpdateAmount(new_amount=D("38500.00"), effective_from=months[4]),
    )

    fixed_service.register_fixed_expense(
        session,
        FixedExpenseCreate(
            concept="Streaming y nube (demo)",
            category="Suscripciones",
            amount=D("18500.00"),
            valid_from=first_month,
        ),
    )

    fixed_service.register_fixed_expense(
        session,
        FixedExpenseCreate(
            concept="Cloud y suscripciones USD (demo)",
            category="Suscripciones",
            amount=D("12.00"),
            currency=Currency.USD,
            valid_from=first_month,
        ),
    )

    gym = fixed_service.register_fixed_expense(
        session,
        FixedExpenseCreate(
            concept="Gimnasio barrio (demo)",
            category="Salud",
            amount=D("42000.00"),
            valid_from=first_month,
        ),
    )
    fixed_service.close_fixed_expense(
        session,
        gym.id,
        FixedExpenseClose(valid_to=months[4] - timedelta(days=1)),
    )
    fixed_rows_count = 7

    # 3. Installment purchases showcasing all 3 pricing modes + USD card plan
    installment_payloads = (
        InstallmentPurchaseCreate(
            concept="Notebook trabajo (demo)",
            category="Compras",
            total_amount=D("960000.00"),
            installment_count=6,
            first_installment_month=months[2],
            purchase_date=_month_day(months[1], 22),
        ),
        InstallmentPurchaseCreate(
            concept="Zapatillas running (demo)",
            category="Compras",
            total_amount=D("180000.00"),
            installment_count=3,
            first_installment_month=months[4],
            interest_rate_pct=D("15"),
            purchase_date=_month_day(months[4], 5),
        ),
        InstallmentPurchaseCreate(
            concept='Monitor 27" (demo)',
            category="Educación",
            total_amount=D("420000.00"),
            installment_count=6,
            first_installment_month=months[5],
            actual_installment_amount=D("74500.00"),
            purchase_date=_month_day(months[5], 3),
        ),
        InstallmentPurchaseCreate(
            concept="Auriculares wireless USD (demo)",
            category="Compras",
            total_amount=D("120.00"),
            currency=Currency.USD,
            installment_count=3,
            first_installment_month=months[4],
            purchase_date=_month_day(months[4], 8),
        ),
    )
    for inst_payload in installment_payloads:
        movements_service.register_installment_purchase(session, inst_payload)

    # 4. Variable expenses across all 6 months
    variable_count = 0
    for idx, month in enumerate(months):
        factor = _MONTH_FACTORS[idx]
        for day, category, raw_amount, concept in _MONTHLY_VARIABLES:
            # Skip future days inside the current month so "Inicio" looks realistic today.
            occurred = _month_day(month, day)
            if month == base and occurred > today_date:
                continue
            adjusted = (D(raw_amount) * factor).quantize(D("0.01"))
            movements_service.register_variable_expense(
                session,
                VariableExpenseCreate(
                    amount=adjusted,
                    category=category,
                    occurred_on=occurred,
                    concept=concept,
                ),
            )
            variable_count += 1

    # 5. Baseline exchange rate snapshots (so demo works even without live internet)
    stamp = now()
    sample_quotes = [
        (today_date, "USD", "mep", D("1645.0000"), D("1660.0000"), "demo", stamp),
        (today_date, "USD", "oficial", D("1575.0000"), D("1625.0000"), "demo", stamp),
        (today_date, "EUR", "oficial", D("1740.0000"), D("1760.0000"), "demo", stamp),
        (today_date, "BRL", "oficial", D("285.0000"), D("290.0000"), "demo", stamp),
        (today_date, "CLP", "oficial", D("1.6500"), D("1.7000"), "demo", stamp),
        (today_date, "UYU", "oficial", D("37.5000"), D("39.0000"), "demo", stamp),
    ]
    rates_repo.upsert_daily_snapshots(session, sample_quotes)

    # 6. Multi-currency trip starting 4 months ahead
    trip_start = add_months(base, 4).replace(day=12)
    trip = trips_service.create_trip(
        session,
        TripCreate(
            name="Europa 2027 (demo)",
            destination="Madrid y Roma",
            start_date=trip_start,
            end_date=trip_start + timedelta(days=12),
            notes="Viaje de ejemplo para mostrar presupuestos multimoneda.",
        ),
    )
    trip_items = (
        TripItemCreate(
            category=TripCategory.FLIGHTS,
            concept="Aéreo ida y vuelta",
            amount=D("950.00"),
            currency=TripCurrency.USD,
            status=TripItemStatus.PAID,
        ),
        TripItemCreate(
            category=TripCategory.LODGING,
            concept="Hotel y Airbnb 12 noches",
            amount=D("840.00"),
            currency=TripCurrency.EUR,
            status=TripItemStatus.RESERVED,
        ),
        TripItemCreate(
            category=TripCategory.TRAIN,
            concept="Trenes interurbanos",
            amount=D("160.00"),
            currency=TripCurrency.EUR,
            status=TripItemStatus.ESTIMATED,
        ),
        TripItemCreate(
            category=TripCategory.ACTIVITIES,
            concept="Entradas museos (Prado y Coliseo)",
            amount=D("95.00"),
            currency=TripCurrency.EUR,
            status=TripItemStatus.ESTIMATED,
        ),
        TripItemCreate(
            category=TripCategory.LOCAL_TRANSPORT,
            concept="Metro y traslados aeropuerto",
            amount=D("90000.00"),
            currency=TripCurrency.ARS,
            status=TripItemStatus.ESTIMATED,
        ),
        TripItemCreate(
            category=TripCategory.FOOD,
            concept="Comidas estimadas del viaje",
            amount=D("420.00"),
            currency=TripCurrency.EUR,
            status=TripItemStatus.ESTIMATED,
        ),
    )
    for item_payload in trip_items:
        trips_repo.create_item(
            session,
            trip_id=trip.id,
            category=item_payload.category.value,
            concept=item_payload.concept,
            amount=item_payload.amount,
            currency=item_payload.currency.value,
            status=item_payload.status.value,
            manual_exchange_rate=item_payload.manual_exchange_rate,
        )

    return DemoSeedSummary(
        incomes=incomes_count,
        fixed_expense_rows=fixed_rows_count,
        variable_expenses=variable_count,
        installment_purchases=len(installment_payloads),
        exchange_rates=len(sample_quotes),
        trips=1,
        trip_items=len(trip_items),
    )


def reset_demo_data(
    session: Session,
    *,
    reference_month: date | None = None,
) -> DemoSeedSummary:
    """Atomically wipe transactional tables, restore default settings, and re-seed demo data.

    Intended ONLY for public portfolio demo environments (guarded by CLI locks in
    ``scripts/reset_demo.py`` so it can never be invoked accidentally on personal data).
    """
    for model in (
        TripItem,
        Trip,
        InstallmentPurchase,
        VariableExpense,
        FixedExpense,
        Income,
        Investment,
        MonthlyExpenseHistory,
        ExchangeRate,
    ):
        session.execute(delete(model))

    settings_service.update_budget_rule(session, DEFAULT_BUDGET_RULE)
    settings_service.update_reference_rate_type(session, settings_service.DEFAULT_REFERENCE_RATE)
    session.flush()

    return seed_demo_data(session, reference_month=reference_month, allow_non_empty=True)
