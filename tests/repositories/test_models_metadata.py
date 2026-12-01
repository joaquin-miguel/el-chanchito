"""Static guards over the ORM metadata (no database needed)."""

from sqlalchemy import DateTime, Float, Numeric

from core.db import OPERATIONAL_SCHEMA, Base
from domain.enums import DEFAULT_CATEGORIES
from repositories import models  # noqa: F401  # registers tables

EXPECTED_TABLES = {
    f"{OPERATIONAL_SCHEMA}.{name}"
    for name in (
        "categorias",
        "ingresos",
        "gastos_fijos",
        "gastos_variables",
        "compras_cuotas",
        "inversiones",
        "configuracion",
        "cotizaciones",
        "viajes",
        "viaje_items",
        "historico_gastos_mensuales",
    )
}
MONEY_COLUMNS = {
    "monto",
    "monto_total",
    "monto_cuota_real",
    "monto_ars",
    "monto_usd",
    "gasto_total",
}


def test_expected_tables_are_mapped() -> None:
    assert set(Base.metadata.tables) == EXPECTED_TABLES


def test_no_float_columns_anywhere() -> None:
    float_columns = [
        f"{table.name}.{column.name}"
        for table in Base.metadata.tables.values()
        for column in table.columns
        if isinstance(column.type, Float)
    ]

    assert float_columns == []


def test_money_columns_are_numeric_14_2_returning_decimal() -> None:
    for table in Base.metadata.tables.values():
        for column in table.columns:
            if column.name in MONEY_COLUMNS:
                assert isinstance(column.type, Numeric), column
                assert (column.type.precision, column.type.scale) == (14, 2), column
                assert column.type.asdecimal, column


def test_timestamps_are_timezone_aware() -> None:
    for table in Base.metadata.tables.values():
        for column in table.columns:
            if isinstance(column.type, DateTime):
                assert column.type.timezone, column


def test_category_seed_respects_brief_limit() -> None:
    assert len(DEFAULT_CATEGORIES) == 10
    assert len(set(DEFAULT_CATEGORIES)) == len(DEFAULT_CATEGORIES)
