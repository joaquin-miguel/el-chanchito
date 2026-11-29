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


class ReferenceDollarType(StrEnum):
    """USD quote variants tracked from DolarAPI and selectable as reference rate."""

    MEP = "mep"
    OFICIAL = "oficial"


class QuoteCurrency(StrEnum):
    """Currencies stored as daily snapshots in ``negocio.cotizaciones``."""

    USD = "USD"


class TripCategory(StrEnum):
    """Expense categories specific to the Trips module (separate from daily expenses)."""

    FLIGHTS = "Vuelos"
    BUS = "Bus"
    TRAIN = "Tren"
    LOCAL_TRANSPORT = "Transporte local"
    LODGING = "Alojamiento"
    FOOD = "Comida"
    EXCURSIONS = "Excursiones"
    ACTIVITIES = "Actividades"
    INSURANCE = "Seguro"
    SHOPPING = "Compras"
    OTHER = "Otros"


class TripCurrency(StrEnum):
    """Currencies supported for trip items (auto-converted via DolarAPI or manual rate)."""

    ARS = "ARS"
    USD = "USD"
    EUR = "EUR"
    BRL = "BRL"
    CLP = "CLP"
    UYU = "UYU"


class TripItemStatus(StrEnum):
    """Lifecycle status of a trip item (``viaje_items.estado``)."""

    ESTIMATED = "estimado"
    RESERVED = "reservado"
    PAID = "pagado"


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
