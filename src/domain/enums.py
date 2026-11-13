"""Closed vocabularies of the domain.

Values are the strings persisted in the database (and shown in the UI), hence in Spanish;
member names are identifiers, hence in English.
"""

from enum import StrEnum


class IncomeType(StrEnum):
    """Kind of income (``ingresos.tipo``)."""

    SALARY = "sueldo"
    BONUS = "bono"
    OTHER = "otro"


class Currency(StrEnum):
    """ISO 4217 currencies supported for incomes (``ingresos.moneda``)."""

    ARS = "ARS"
    USD = "USD"


class InvestmentType(StrEnum):
    """Kind of investment movement (``inversiones.tipo``)."""

    USD_PURCHASE = "compra_usd"
    USD_SALE = "venta_usd"
    OTHER = "otro"


DEFAULT_CATEGORIES: tuple[str, ...] = (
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
"""Initial expense categories (the brief caps them at 10)."""

