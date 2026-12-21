"""CLI to populate a demo el-chanchito database with 8 months of synthetic multi-currency data.

Safety guarantees:
- Refuses to run when `APP_ENV=production`.
- Runs in `--dry-run` mode by default and displays the redacted target `user@host/database`.
- Writes only with `--apply`, using the least-privilege `DATABASE_URL` (`chanchito_app`, DML only)
  inside one atomic transaction with `SET LOCAL TIME ZONE 'America/Argentina/Buenos_Aires'`.
- Aborts automatically if any transactional table or `cotizaciones` already has rows so a personal
  database can never be overwritten or duplicated by accident.
- Re-seeding an existing demo requires `--apply --reset --confirm-reset-demo` plus interactive
  confirmation, preserves `owner_account`, `refresh_sessions`, and `alembic_version`, and
  restores the canonical 10 active `categorias` and `configuracion` (`mep` + `40/40/20`).

Usage (from `backend/`):
    uv run python scripts/seed_demo.py --dry-run
    uv run python scripts/seed_demo.py --apply
    uv run python scripts/seed_demo.py --apply --reset --confirm-reset-demo
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

BACKEND_SRC = Path(__file__).resolve().parents[1] / "src"
if str(BACKEND_SRC) not in sys.path:
    sys.path.insert(0, str(BACKEND_SRC))

from sqlalchemy import text  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402
from sqlalchemy.exc import SQLAlchemyError  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from core.clock import APP_TIMEZONE_NAME, now_art, today_art  # noqa: E402
from core.config import get_settings  # noqa: E402
from core.db import get_session_factory  # noqa: E402
from core.money import CurrencyCode, DollarRateType, to_money  # noqa: E402
from core.months import add_months, first_day_of_month, month_bounds  # noqa: E402
from modules.budgets.models import CATEGORY_BUDGET_SCOPE, GLOBAL_BUDGET_SCOPE  # noqa: E402
from modules.movements.models import IncomeType  # noqa: E402
from modules.payment_methods.models import PaymentMethodType  # noqa: E402
from modules.rates.models import DOLARAPI_PROVIDER_NAME  # noqa: E402
from modules.settings.models import (  # noqa: E402
    DEFAULT_FIXED_EXPENSES_RULE_PCT,
    DEFAULT_REFERENCE_DOLLAR,
    DEFAULT_SAVINGS_RULE_PCT,
    DEFAULT_VARIABLE_EXPENSES_RULE_PCT,
    FIXED_EXPENSES_RULE_KEY,
    REFERENCE_DOLLAR_KEY,
    SAVINGS_RULE_KEY,
    VARIABLE_EXPENSES_RULE_KEY,
)
from modules.trips.domain import TripCurrency, TripItemStatus  # noqa: E402

DEMO_HISTORY_MONTHS = 8  # M-7 .. M0 (current month)

# Ordered child-first so `--reset` deletes cleanly without violating FK constraints.
DATA_TABLES: tuple[str, ...] = (
    "viaje_items",
    "viajes",
    "presupuestos",
    "gastos_variables",
    "gastos_fijos",
    "compras_cuotas",
    "medios_pago",
    "ingresos",
    "cotizaciones",
)

DEMO_SETTINGS: tuple[tuple[str, str], ...] = (
    (REFERENCE_DOLLAR_KEY, DEFAULT_REFERENCE_DOLLAR),
    (FIXED_EXPENSES_RULE_KEY, str(DEFAULT_FIXED_EXPENSES_RULE_PCT)),
    (VARIABLE_EXPENSES_RULE_KEY, str(DEFAULT_VARIABLE_EXPENSES_RULE_PCT)),
    (SAVINGS_RULE_KEY, str(DEFAULT_SAVINGS_RULE_PCT)),
)

REQUIRED_CATEGORIES: tuple[str, ...] = (
    "Vivienda",
    "Servicios",
    "Comida",
    "Transporte",
    "Salud",
    "Salidas y ocio",
    "Suscripciones",
    "Compras",
    "Educación",
    "Otros",
)


class SeedDemoError(RuntimeError):
    """Raised when safety guards or schema prerequisites block seeding."""


@dataclass(frozen=True, slots=True)
class DemoRateRow:
    fecha: date
    tipo: DollarRateType
    compra: Decimal
    venta: Decimal


@dataclass(frozen=True, slots=True)
class DemoIncomeRow:
    fecha: date
    concepto: str
    tipo: IncomeType
    monto: Decimal
    moneda: CurrencyCode


@dataclass(frozen=True, slots=True)
class DemoPaymentMethodRow:
    nombre: str
    tipo: PaymentMethodType
    ultimos_digitos: str | None
    dia_cierre: int | None
    dia_vencimiento: int | None


@dataclass(frozen=True, slots=True)
class DemoVariableExpenseRow:
    fecha: date
    concepto: str | None
    categoria: str
    monto: Decimal
    medio_pago: str | None = None


@dataclass(frozen=True, slots=True)
class DemoFixedExpenseRow:
    concepto: str
    categoria: str
    monto: Decimal
    moneda: CurrencyCode
    vigente_desde: date
    vigente_hasta: date | None
    medio_pago: str | None = None


@dataclass(frozen=True, slots=True)
class DemoInstallmentRow:
    concepto: str
    categoria: str
    monto_total: Decimal
    moneda: CurrencyCode
    cant_cuotas: int
    mes_primera_cuota: date
    tasa_interes_pct: Decimal
    monto_cuota_real: Decimal | None
    fecha_compra: date
    medio_pago: str | None = None


@dataclass(frozen=True, slots=True)
class DemoTripItemRow:
    categoria: str
    concepto: str
    monto: Decimal
    moneda: TripCurrency
    estado: TripItemStatus
    tipo_cambio_manual: Decimal | None


@dataclass(frozen=True, slots=True)
class DemoTripRow:
    nombre: str
    destino: str
    fecha_inicio: date
    fecha_fin: date
    notas: str | None
    items: tuple[DemoTripItemRow, ...]


@dataclass(frozen=True, slots=True)
class DemoBudgetRow:
    categoria: str | None
    monto: Decimal
    moneda: CurrencyCode


@dataclass(frozen=True, slots=True)
class DemoDataset:
    reference_date: date
    payment_methods: tuple[DemoPaymentMethodRow, ...]
    rates: tuple[DemoRateRow, ...]
    incomes: tuple[DemoIncomeRow, ...]
    variable_expenses: tuple[DemoVariableExpenseRow, ...]
    fixed_expenses: tuple[DemoFixedExpenseRow, ...]
    installments: tuple[DemoInstallmentRow, ...]
    trips: tuple[DemoTripRow, ...]
    budgets: tuple[DemoBudgetRow, ...]


def _last_day_of_month(month_start: date) -> date:
    _, next_month_start = month_bounds(month_start.year, month_start.month)
    return next_month_start - timedelta(days=1)


def _month_day(month_start: date, day: int, *, cap_date: date | None = None) -> date:
    """Return a valid calendar date inside `month_start`, optionally clamped to `cap_date`."""
    candidate = date(month_start.year, month_start.month, min(day, 28))
    if cap_date is not None and candidate > cap_date:
        return cap_date
    return candidate


def _build_rates(current_month: date, reference_date: date) -> tuple[DemoRateRow, ...]:
    monthly_quotes: tuple[tuple[int, str, str, str, str], ...] = (
        (-7, "1132.0000", "1140.0000", "995.0000", "1025.0000"),
        (-6, "1155.0000", "1163.0000", "1015.0000", "1045.0000"),
        (-5, "1178.0000", "1185.0000", "1035.0000", "1065.0000"),
        (-4, "1198.0000", "1205.0000", "1055.0000", "1085.0000"),
        (-3, "1222.0000", "1230.0000", "1075.0000", "1105.0000"),
        (-2, "1247.0000", "1255.0000", "1095.0000", "1125.0000"),
        (-1, "1272.0000", "1280.0000", "1115.0000", "1145.0000"),
        (0, "1302.0000", "1310.0000", "1135.0000", "1165.0000"),
    )
    rows: list[DemoRateRow] = []
    for offset, mep_buy, mep_sell, off_buy, off_sell in monthly_quotes:
        month_start = add_months(current_month, offset)
        snapshot_date = reference_date if offset == 0 else _last_day_of_month(month_start)
        rows.extend(
            (
                DemoRateRow(snapshot_date, "mep", Decimal(mep_buy), Decimal(mep_sell)),
                DemoRateRow(snapshot_date, "oficial", Decimal(off_buy), Decimal(off_sell)),
            )
        )
    return tuple(rows)


def _build_incomes(current_month: date, reference_date: date) -> tuple[DemoIncomeRow, ...]:
    freelance_by_offset: dict[int, Decimal] = {
        -6: Decimal("400.00"),
        -4: Decimal("450.00"),
        -2: Decimal("550.00"),
        0: Decimal("500.00"),
    }
    rows: list[DemoIncomeRow] = []
    for offset in range(-(DEMO_HISTORY_MONTHS - 1), 1):
        month_start = add_months(current_month, offset)
        is_current = offset == 0
        if offset <= -5:
            salary = Decimal("1950000.00")
        elif offset <= -3:
            salary = Decimal("2200000.00")
        else:
            salary = Decimal("2450000.00")

        rows.append(
            DemoIncomeRow(
                fecha=_month_day(month_start, 1),
                concepto="Sueldo mensual",
                tipo="sueldo",
                monto=salary,
                moneda="ARS",
            )
        )
        if offset == -3:
            rows.append(
                DemoIncomeRow(
                    fecha=_month_day(month_start, 15),
                    concepto="Bono por objetivos",
                    tipo="bono",
                    monto=Decimal("450000.00"),
                    moneda="ARS",
                )
            )
        if offset in freelance_by_offset and (not is_current or reference_date.day >= 5):
            rows.append(
                DemoIncomeRow(
                    fecha=_month_day(
                        month_start, 10, cap_date=reference_date if is_current else None
                    ),
                    concepto="Consultoría freelance",
                    tipo="otro",
                    monto=freelance_by_offset[offset],
                    moneda="USD",
                )
            )
    return tuple(rows)


def _build_payment_methods() -> tuple[DemoPaymentMethodRow, ...]:
    """Build synthetic demo cards and payment methods (personal DB migrations stay unseeded)."""
    return (
        DemoPaymentMethodRow("Visa Galicia", "credito", "4821", 24, 5),
        DemoPaymentMethodRow("Mastercard BBVA", "credito", "9034", 18, 2),
        DemoPaymentMethodRow("Débito Santander", "debito", "1176", None, None),
        DemoPaymentMethodRow("Transferencia bancaria", "transferencia", None, None, None),
        DemoPaymentMethodRow("Efectivo", "efectivo", None, None, None),
    )


def _build_fixed_expenses(current_month: date) -> tuple[DemoFixedExpenseRow, ...]:
    m7 = add_months(current_month, -7)
    m6 = add_months(current_month, -6)
    m4 = add_months(current_month, -4)
    m3 = add_months(current_month, -3)
    m1 = add_months(current_month, -1)
    one_day = timedelta(days=1)

    return (
        # Three SCD2 series demonstrating non-overlapping historical price adjustments.
        DemoFixedExpenseRow(
            "Alquiler departamento",
            "Vivienda",
            Decimal("540000.00"),
            "ARS",
            m7,
            m3 - one_day,
            "Transferencia bancaria",
        ),
        DemoFixedExpenseRow(
            "Alquiler departamento",
            "Vivienda",
            Decimal("660000.00"),
            "ARS",
            m3,
            None,
            "Transferencia bancaria",
        ),
        DemoFixedExpenseRow(
            "Expensas",
            "Vivienda",
            Decimal("115000.00"),
            "ARS",
            m7,
            m1 - one_day,
            "Transferencia bancaria",
        ),
        DemoFixedExpenseRow(
            "Expensas",
            "Vivienda",
            Decimal("145000.00"),
            "ARS",
            m1,
            None,
            "Transferencia bancaria",
        ),
        DemoFixedExpenseRow(
            "Prepaga",
            "Salud",
            Decimal("118000.00"),
            "ARS",
            m7,
            m4 - one_day,
            "Visa Galicia",
        ),
        DemoFixedExpenseRow(
            "Prepaga",
            "Salud",
            Decimal("135000.00"),
            "ARS",
            m4,
            None,
            "Visa Galicia",
        ),
        DemoFixedExpenseRow(
            "Internet fibra óptica",
            "Servicios",
            Decimal("42000.00"),
            "ARS",
            m7,
            None,
            "Mastercard BBVA",
        ),
        DemoFixedExpenseRow(
            "Gimnasio",
            "Salud",
            Decimal("48000.00"),
            "ARS",
            m6,
            None,
            "Débito Santander",
        ),
        DemoFixedExpenseRow(
            "Spotify + iCloud",
            "Suscripciones",
            Decimal("14.99"),
            "USD",
            m7,
            None,
            "Visa Galicia",
        ),
    )


def _build_installments(current_month: date) -> tuple[DemoInstallmentRow, ...]:
    m6 = add_months(current_month, -6)
    m3 = add_months(current_month, -3)
    m2 = add_months(current_month, -2)
    m1 = add_months(current_month, -1)

    return (
        # Completed purchase (finished in M-4).
        DemoInstallmentRow(
            "Auriculares Bluetooth",
            "Compras",
            Decimal("120000.00"),
            "ARS",
            3,
            m6,
            Decimal("0.0000"),
            None,
            m6 - timedelta(days=6),
            "Mastercard BBVA",
        ),
        # Active interest-free purchase with exact remainder-cent splitting (175000 / 6).
        DemoInstallmentRow(
            "Zapatillas running",
            "Compras",
            Decimal("175000.00"),
            "ARS",
            6,
            m2,
            Decimal("0.0000"),
            None,
            m2 - timedelta(days=4),
            "Visa Galicia",
        ),
        # Active purchase with percentage surcharge.
        DemoInstallmentRow(
            "Silla ergonómica",
            "Vivienda",
            Decimal("320000.00"),
            "ARS",
            12,
            m3,
            Decimal("18.0000"),
            None,
            m3 - timedelta(days=8),
            "Mastercard BBVA",
        ),
        # Active USD purchase using explicit statement installment (`monto_cuota_real`).
        DemoInstallmentRow(
            "Notebook trabajo",
            "Compras",
            Decimal("600.00"),
            "USD",
            6,
            m1,
            Decimal("0.0000"),
            Decimal("105.00"),
            m1 - timedelta(days=5),
            "Visa Galicia",
        ),
    )


def _build_variable_expenses(
    current_month: date, reference_date: date
) -> tuple[DemoVariableExpenseRow, ...]:
    base_entries: tuple[tuple[int, str | None, str, Decimal, str | None], ...] = (
        (1, "Supermercado semanal", "Comida", Decimal("112000.00"), "Débito Santander"),
        (3, "Carga SUBE y subte", "Transporte", Decimal("18500.00"), "Débito Santander"),
        (6, "Café y almuerzo oficina", "Comida", Decimal("19400.00"), "Efectivo"),
        (8, "Farmacia", "Salud", Decimal("27600.00"), "Visa Galicia"),
        (10, "Cena con amigos", "Salidas y ocio", Decimal("46500.00"), "Visa Galicia"),
        (12, "Supermercado quincenal", "Comida", Decimal("128500.00"), "Mastercard BBVA"),
        (14, "Luz y gas", "Servicios", Decimal("54200.00"), "Transferencia bancaria"),
        (16, None, "Transporte", Decimal("16000.00"), "Efectivo"),
        (19, "Curso online / libros", "Educación", Decimal("38000.00"), "Mastercard BBVA"),
        (22, "Verdulería y carnicería", "Comida", Decimal("74800.00"), "Efectivo"),
        (24, "Cine y helado", "Salidas y ocio", Decimal("32500.00"), "Visa Galicia"),
        # Deliberately left unassigned so the demo showcases the "Sin medio asignado" bucket.
        (26, "Regalo cumpleaños", "Otros", Decimal("35000.00"), None),
    )
    monthly_multipliers: dict[int, Decimal] = {
        -7: Decimal("0.86"),
        -6: Decimal("0.90"),
        -5: Decimal("0.93"),
        -4: Decimal("0.97"),
        -3: Decimal("1.04"),
        -2: Decimal("0.95"),
        -1: Decimal("1.06"),
        0: Decimal("1.00"),
    }

    rows: list[DemoVariableExpenseRow] = []
    for offset in range(-(DEMO_HISTORY_MONTHS - 1), 1):
        month_start = add_months(current_month, offset)
        factor = monthly_multipliers[offset]
        is_current = offset == 0

        for idx, (day, concept, category, base_amount, payment_method) in enumerate(base_entries):
            # Never emit future dates in M0; keep only the first 2 items early in the month
            # so expenses don't pile up artificially on day 1.
            if is_current and day > reference_date.day and idx >= 2:
                continue
            expense_date = _month_day(
                month_start, day, cap_date=reference_date if is_current else None
            )
            rows.append(
                DemoVariableExpenseRow(
                    fecha=expense_date,
                    concepto=concept,
                    categoria=category,
                    monto=to_money(base_amount * factor),
                    medio_pago=payment_method,
                )
            )
    return tuple(rows)


def _build_trips(current_month: date) -> tuple[DemoTripRow, ...]:
    bariloche_month = add_months(current_month, 4)
    bariloche_start = date(bariloche_month.year, bariloche_month.month, 12)
    europa_month = add_months(current_month, 10)
    europa_start = date(europa_month.year, europa_month.month, 5)
    eur_rate = Decimal("1420.0000")

    return (
        DemoTripRow(
            nombre="Escapada a Bariloche",
            destino="San Carlos de Bariloche",
            fecha_inicio=bariloche_start,
            fecha_fin=bariloche_start + timedelta(days=7),
            notas="Viaje de 7 noches en cabaña, combinando pagos en ARS y reservas en USD.",
            items=(
                DemoTripItemRow(
                    "Vuelos", "Aéreos ida y vuelta", Decimal("380000.00"), "ARS", "pagado", None
                ),
                DemoTripItemRow(
                    "Alojamiento", "Cabaña 7 noches", Decimal("720.00"), "USD", "reservado", None
                ),
                DemoTripItemRow(
                    "Transporte", "Alquiler de auto", Decimal("280.00"), "USD", "estimado", None
                ),
                DemoTripItemRow(
                    "Actividades",
                    "Excursiones lago y cerros",
                    Decimal("145000.00"),
                    "ARS",
                    "estimado",
                    None,
                ),
                DemoTripItemRow(
                    "Comida",
                    "Restaurantes y chocolates",
                    Decimal("220000.00"),
                    "ARS",
                    "estimado",
                    None,
                ),
            ),
        ),
        DemoTripRow(
            nombre="Europa en primavera",
            destino="Madrid y Roma",
            fecha_inicio=europa_start,
            fecha_fin=europa_start + timedelta(days=15),
            notas=(
                "Planificación multimoneda con ítems en USD (mercado) y EUR "
                "(tipo de cambio manual)."
            ),
            items=(
                DemoTripItemRow(
                    "Vuelos", "Pasaje internacional", Decimal("1150.00"), "USD", "reservado", None
                ),
                DemoTripItemRow(
                    "Alojamiento",
                    "Hoteles 14 noches",
                    Decimal("1680.00"),
                    "EUR",
                    "estimado",
                    eur_rate,
                ),
                DemoTripItemRow(
                    "Transporte",
                    "Trenes y traslados",
                    Decimal("340.00"),
                    "EUR",
                    "estimado",
                    eur_rate,
                ),
                DemoTripItemRow(
                    "Comida",
                    "Presupuesto diario comidas",
                    Decimal("750.00"),
                    "EUR",
                    "estimado",
                    eur_rate,
                ),
                DemoTripItemRow(
                    "Seguro", "Asistencia al viajero", Decimal("140.00"), "USD", "pagado", None
                ),
            ),
        ),
    )


def _build_budgets() -> tuple[DemoBudgetRow, ...]:
    """Build synthetic global and category caps covering ARS, USD, and alert thresholds."""
    return (
        DemoBudgetRow(None, Decimal("1850000.00"), "ARS"),
        DemoBudgetRow("Comida", Decimal("320000.00"), "ARS"),
        DemoBudgetRow("Salidas y ocio", Decimal("100000.00"), "ARS"),
        DemoBudgetRow("Compras", Decimal("150000.00"), "ARS"),
        DemoBudgetRow("Suscripciones", Decimal("20.00"), "USD"),
    )


def build_demo_dataset(reference_date: date | None = None) -> DemoDataset:
    """Build a deterministic 8-month synthetic dataset anchored on `reference_date` (ART)."""
    ref = reference_date if reference_date is not None else today_art()
    current_month = first_day_of_month(ref)
    return DemoDataset(
        reference_date=ref,
        payment_methods=_build_payment_methods(),
        rates=_build_rates(current_month, ref),
        incomes=_build_incomes(current_month, ref),
        variable_expenses=_build_variable_expenses(current_month, ref),
        fixed_expenses=_build_fixed_expenses(current_month),
        installments=_build_installments(current_month),
        trips=_build_trips(current_month),
        budgets=_build_budgets(),
    )


def _describe_target_db(database_url: str) -> str:
    parsed = make_url(database_url)
    host = parsed.host or "localhost"
    port = f":{parsed.port}" if parsed.port else ""
    return f"{parsed.username or '<unknown>'}@{host}{port}/{parsed.database or '<unknown>'}"


def _fetch_existing_counts(session: Session) -> dict[str, int]:
    return {
        table_name: int(
            session.execute(text(f"SELECT COUNT(*) FROM negocio.{table_name}")).scalar_one()
        )
        for table_name in DATA_TABLES
    }


def _fetch_category_map(session: Session) -> dict[str, int]:
    rows = session.execute(text("SELECT id_categoria, nombre FROM negocio.categorias")).all()
    by_lower: dict[str, int] = {str(nombre).strip().lower(): int(cat_id) for cat_id, nombre in rows}
    missing = [name for name in REQUIRED_CATEGORIES if name.lower() not in by_lower]
    if missing:
        raise SeedDemoError(
            "Target database is missing base categories (run `uv run alembic upgrade head` first): "
            f"{', '.join(missing)}."
        )
    return {name: by_lower[name.lower()] for name in REQUIRED_CATEGORIES}


def _reset_demo_tables(session: Session) -> None:
    for table_name in DATA_TABLES:
        session.execute(text(f"DELETE FROM negocio.{table_name}"))


def _reset_demo_categories(session: Session) -> None:
    """Restore the canonical 10 active base categories after transactional tables are wiped.

    Demo visitors can create, rename, or deactivate categories; restoring the catalog ensures
    periodic refreshes never fail when a base category was renamed or deactivated.
    """
    session.execute(text("DELETE FROM negocio.categorias"))
    session.execute(
        text("INSERT INTO negocio.categorias (nombre, activa) VALUES (:nombre, TRUE)"),
        [{"nombre": nombre} for nombre in REQUIRED_CATEGORIES],
    )


def _insert_dataset(
    session: Session,
    dataset: DemoDataset,
    category_ids: dict[str, int],
    *,
    timestamp: datetime,
) -> None:
    session.execute(
        text(
            "INSERT INTO negocio.configuracion (clave, valor, updated_at) "
            "VALUES (:clave, :valor, :updated_at) "
            "ON CONFLICT (clave) DO UPDATE "
            "SET valor = EXCLUDED.valor, updated_at = EXCLUDED.updated_at"
        ),
        [{"clave": k, "valor": v, "updated_at": timestamp} for k, v in DEMO_SETTINGS],
    )
    session.execute(
        text(
            "INSERT INTO negocio.cotizaciones "
            "(fecha, moneda, tipo, compra, venta, fuente, actualizado_en) "
            "VALUES (:fecha, 'USD', :tipo, :compra, :venta, :fuente, :actualizado_en) "
            "ON CONFLICT (fecha, moneda, tipo) DO UPDATE SET "
            "compra = EXCLUDED.compra, venta = EXCLUDED.venta, "
            "actualizado_en = EXCLUDED.actualizado_en"
        ),
        [
            {
                "fecha": r.fecha,
                "tipo": r.tipo,
                "compra": r.compra,
                "venta": r.venta,
                "fuente": DOLARAPI_PROVIDER_NAME,
                "actualizado_en": timestamp,
            }
            for r in dataset.rates
        ],
    )
    payment_method_ids: dict[str, int] = {}
    for pm in dataset.payment_methods:
        pm_id = int(
            session.execute(
                text(
                    "INSERT INTO negocio.medios_pago "
                    "(nombre, tipo, ultimos_digitos, dia_cierre, dia_vencimiento, activo) "
                    "VALUES (:nombre, :tipo, :ultimos_digitos, :dia_cierre, :dia_vencimiento, "
                    "TRUE) "
                    "RETURNING id_medio_pago"
                ),
                {
                    "nombre": pm.nombre,
                    "tipo": pm.tipo,
                    "ultimos_digitos": pm.ultimos_digitos,
                    "dia_cierre": pm.dia_cierre,
                    "dia_vencimiento": pm.dia_vencimiento,
                },
            ).scalar_one()
        )
        payment_method_ids[pm.nombre] = pm_id

    session.execute(
        text(
            "INSERT INTO negocio.ingresos (fecha, concepto, tipo, monto, moneda) "
            "VALUES (:fecha, :concepto, :tipo, :monto, :moneda)"
        ),
        [
            {
                "fecha": i.fecha,
                "concepto": i.concepto,
                "tipo": i.tipo,
                "monto": i.monto,
                "moneda": i.moneda,
            }
            for i in dataset.incomes
        ],
    )
    session.execute(
        text(
            "INSERT INTO negocio.gastos_variables "
            "(fecha, concepto, categoria_id, medio_pago_id, monto) "
            "VALUES (:fecha, :concepto, :categoria_id, :medio_pago_id, :monto)"
        ),
        [
            {
                "fecha": e.fecha,
                "concepto": e.concepto,
                "categoria_id": category_ids[e.categoria],
                "medio_pago_id": (
                    payment_method_ids[e.medio_pago] if e.medio_pago is not None else None
                ),
                "monto": e.monto,
            }
            for e in dataset.variable_expenses
        ],
    )
    session.execute(
        text(
            "INSERT INTO negocio.gastos_fijos "
            "(concepto, categoria_id, medio_pago_id, monto, moneda, vigente_desde, vigente_hasta) "
            "VALUES (:concepto, :categoria_id, :medio_pago_id, :monto, :moneda, "
            ":vigente_desde, :vigente_hasta)"
        ),
        [
            {
                "concepto": f.concepto,
                "categoria_id": category_ids[f.categoria],
                "medio_pago_id": (
                    payment_method_ids[f.medio_pago] if f.medio_pago is not None else None
                ),
                "monto": f.monto,
                "moneda": f.moneda,
                "vigente_desde": f.vigente_desde,
                "vigente_hasta": f.vigente_hasta,
            }
            for f in dataset.fixed_expenses
        ],
    )
    session.execute(
        text(
            "INSERT INTO negocio.compras_cuotas "
            "(concepto, categoria_id, medio_pago_id, monto_total, moneda, cant_cuotas, "
            "mes_primera_cuota, tasa_interes_pct, monto_cuota_real, fecha_compra) "
            "VALUES (:concepto, :categoria_id, :medio_pago_id, :monto_total, :moneda, "
            ":cant_cuotas, :mes_primera_cuota, :tasa_interes_pct, :monto_cuota_real, "
            ":fecha_compra)"
        ),
        [
            {
                "concepto": inst.concepto,
                "categoria_id": category_ids[inst.categoria],
                "medio_pago_id": (
                    payment_method_ids[inst.medio_pago] if inst.medio_pago is not None else None
                ),
                "monto_total": inst.monto_total,
                "moneda": inst.moneda,
                "cant_cuotas": inst.cant_cuotas,
                "mes_primera_cuota": inst.mes_primera_cuota,
                "tasa_interes_pct": inst.tasa_interes_pct,
                "monto_cuota_real": inst.monto_cuota_real,
                "fecha_compra": inst.fecha_compra,
            }
            for inst in dataset.installments
        ],
    )
    for trip in dataset.trips:
        trip_id = int(
            session.execute(
                text(
                    "INSERT INTO negocio.viajes (nombre, destino, fecha_inicio, fecha_fin, notas) "
                    "VALUES (:nombre, :destino, :fecha_inicio, :fecha_fin, :notas) "
                    "RETURNING id_viaje"
                ),
                {
                    "nombre": trip.nombre,
                    "destino": trip.destino,
                    "fecha_inicio": trip.fecha_inicio,
                    "fecha_fin": trip.fecha_fin,
                    "notas": trip.notas,
                },
            ).scalar_one()
        )
        session.execute(
            text(
                "INSERT INTO negocio.viaje_items "
                "(viaje_id, categoria, concepto, monto, moneda, estado, tipo_cambio_manual) "
                "VALUES (:viaje_id, :categoria, :concepto, :monto, :moneda, :estado, "
                ":tipo_cambio_manual)"
            ),
            [
                {
                    "viaje_id": trip_id,
                    "categoria": item.categoria,
                    "concepto": item.concepto,
                    "monto": item.monto,
                    "moneda": item.moneda,
                    "estado": item.estado,
                    "tipo_cambio_manual": item.tipo_cambio_manual,
                }
                for item in trip.items
            ],
        )
    session.execute(
        text(
            "INSERT INTO negocio.presupuestos "
            "(alcance, categoria_id, monto, moneda, updated_at) "
            "VALUES (:alcance, :categoria_id, :monto, :moneda, :updated_at)"
        ),
        [
            {
                "alcance": GLOBAL_BUDGET_SCOPE if b.categoria is None else CATEGORY_BUDGET_SCOPE,
                "categoria_id": None if b.categoria is None else category_ids[b.categoria],
                "monto": b.monto,
                "moneda": b.moneda,
                "updated_at": timestamp,
            }
            for b in dataset.budgets
        ],
    )


def build_parser() -> argparse.ArgumentParser:
    """Build the CLI parser with dry-run default and double-lock reset flags."""
    parser = argparse.ArgumentParser(
        prog="seed_demo.py",
        description="Populate a disposable el-chanchito demo DB with 8 months of synthetic data.",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate target DB and preview synthetic counts without writing (default).",
    )
    mode.add_argument(
        "--apply",
        action="store_true",
        help="Insert the synthetic 8-month demo dataset atomically into DATABASE_URL.",
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help=(
            "Delete existing transactional + rate rows before seeding "
            "(requires --confirm-reset-demo)."
        ),
    )
    parser.add_argument(
        "--confirm-reset-demo",
        action="store_true",
        help="Explicit second safety lock confirming target DATABASE_URL is a disposable demo DB.",
    )
    parser.add_argument(
        "--non-interactive",
        action="store_true",
        help=(
            "Skip TTY confirmation during --reset for CI/cron jobs "
            "(requires ALLOW_NON_INTERACTIVE_DEMO_RESET=true in environment)."
        ),
    )
    return parser


def _print_summary(dataset: DemoDataset, *, target_label: str, mode_label: str) -> None:
    trip_items_count = sum(len(trip.items) for trip in dataset.trips)
    print(f"[{mode_label}] Target DB: {target_label}")
    print(f"[{mode_label}] Reference date (ART): {dataset.reference_date.isoformat()}")
    print(
        f"[{mode_label}] Rows ({DEMO_HISTORY_MONTHS} months) -> "
        f"configuracion={len(DEMO_SETTINGS)}, "
        f"medios_pago={len(dataset.payment_methods)}, "
        f"cotizaciones={len(dataset.rates)}, "
        f"ingresos={len(dataset.incomes)}, "
        f"gastos_variables={len(dataset.variable_expenses)}, "
        f"gastos_fijos={len(dataset.fixed_expenses)}, "
        f"compras_cuotas={len(dataset.installments)}, "
        f"viajes={len(dataset.trips)}, "
        f"viaje_items={trip_items_count}, "
        f"presupuestos={len(dataset.budgets)}"
    )


NON_INTERACTIVE_RESET_ENV_VAR = "ALLOW_NON_INTERACTIVE_DEMO_RESET"


def _require_interactive_reset_confirmation(target_label: str) -> None:
    print(f"[WARNING] You are about to DELETE all demo financial rows on: {target_label}")
    confirmation = input("Type 'RESET DEMO' to continue: ").strip()
    if confirmation != "RESET DEMO":
        raise SeedDemoError("Reset aborted by interactive confirmation check.")


def run_cli(argv: Sequence[str] | None = None) -> int:
    """Validate safety guards and either preview (`--dry-run`) or apply (`--apply`) demo seed."""
    args = build_parser().parse_args(argv)
    apply_mode = bool(args.apply)
    reset_mode = bool(args.reset)
    confirm_reset = bool(args.confirm_reset_demo)
    non_interactive = bool(args.non_interactive)

    if confirm_reset and not reset_mode:
        raise SeedDemoError("--confirm-reset-demo can only be used together with --reset.")
    if non_interactive and not (apply_mode and reset_mode and confirm_reset):
        raise SeedDemoError(
            "--non-interactive requires --apply --reset --confirm-reset-demo together."
        )
    if reset_mode and not confirm_reset:
        raise SeedDemoError(
            "Refusing to reset without --confirm-reset-demo. "
            "Double-check DATABASE_URL points to your DEMO database before re-running."
        )
    if reset_mode and not apply_mode:
        raise SeedDemoError("--reset can only be combined with --apply.")
    if (
        non_interactive
        and os.environ.get(NON_INTERACTIVE_RESET_ENV_VAR, "").strip().lower() != "true"
    ):
        raise SeedDemoError(
            f"Refusing non-interactive reset without {NON_INTERACTIVE_RESET_ENV_VAR}=true."
        )

    settings = get_settings()
    if settings.app_env == "production":
        raise SeedDemoError(
            "Refusing to run seed_demo.py when APP_ENV=production. "
            "Use a local `.env.demo` with APP_ENV=development pointing to your DEMO database."
        )

    target_label = _describe_target_db(settings.database_url)
    dataset = build_demo_dataset()
    session_factory = get_session_factory()

    with session_factory() as session:
        session.execute(text(f"SET LOCAL TIME ZONE '{APP_TIMEZONE_NAME}'"))
        existing_counts = _fetch_existing_counts(session)
        non_empty = {table: count for table, count in existing_counts.items() if count > 0}

        if non_empty and not reset_mode:
            details = ", ".join(f"{table}={count}" for table, count in non_empty.items())
            session.rollback()
            raise SeedDemoError(
                f"Target database ({target_label}) is NOT empty ({details}). "
                "Aborting to protect existing data. To refresh an existing DEMO database from "
                "scratch, pass --apply --reset --confirm-reset-demo."
            )

        if not apply_mode:
            _fetch_category_map(session)
            session.rollback()
            _print_summary(dataset, target_label=target_label, mode_label="DRY-RUN")
            print("[OK] Target database is empty and ready. Re-run with --apply to insert rows.")
            return 0

        if reset_mode:
            if not non_interactive:
                _require_interactive_reset_confirmation(target_label)
            _reset_demo_tables(session)
            _reset_demo_categories(session)

        category_ids = _fetch_category_map(session)
        _insert_dataset(session, dataset, category_ids, timestamp=now_art())
        session.commit()

    _print_summary(dataset, target_label=target_label, mode_label="APPLIED")
    print("[OK] Synthetic 8-month demo dataset committed atomically.")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint mapping safety and database errors to non-zero exit codes."""
    try:
        return run_cli(argv)
    except (SeedDemoError, ValueError) as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return 1
    except SQLAlchemyError as exc:
        print(f"[FAIL] Database error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt, EOFError:
        print("\nAborted.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
