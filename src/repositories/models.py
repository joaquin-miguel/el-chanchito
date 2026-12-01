"""ORM mapping of the operational schema ``negocio``.

Python attributes are in English (project convention); table and column names are in
Spanish, as defined in the project brief, so the database stays readable for analysts and
dbt models. Monetary columns are ``NUMERIC(14, 2)``; there is no ``Float`` anywhere.
"""

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import (
    CHAR,
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Identity,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column

from core.db import Base
from domain.enums import (
    Currency,
    IncomeType,
    InvestmentType,
    TripCategory,
    TripCurrency,
    TripItemStatus,
)
from domain.installments import MAX_INSTALLMENT_COUNT, MIN_INSTALLMENT_COUNT

CONCEPT_LENGTH = 200
CATEGORY_NAME_LENGTH = 50
EXCHANGE_RATE_TYPE = Numeric(12, 4)
PERCENT_TYPE = Numeric(7, 4)


def _in_values(column: str, enum: type[StrEnum]) -> str:
    values = ", ".join(f"'{member.value}'" for member in enum)
    return f"{column} IN ({values})"


def _created_at() -> Mapped[datetime]:
    return mapped_column("creado_en", DateTime(timezone=True), server_default=func.now())


class Category(Base):
    """Expense category (``categorias``)."""

    __tablename__ = "categorias"

    id: Mapped[int] = mapped_column(SmallInteger, Identity(always=True), primary_key=True)
    name: Mapped[str] = mapped_column("nombre", String(CATEGORY_NAME_LENGTH), unique=True)
    created_at: Mapped[datetime] = _created_at()


class Income(Base):
    """Income movement (``ingresos``)."""

    __tablename__ = "ingresos"
    __table_args__ = (
        CheckConstraint("monto > 0", name="monto_positivo"),
        CheckConstraint(_in_values("tipo", IncomeType), name="tipo_valido"),
        CheckConstraint(_in_values("moneda", Currency), name="moneda_valida"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    occurred_on: Mapped[date] = mapped_column("fecha", Date, index=True)
    concept: Mapped[str] = mapped_column("concepto", String(CONCEPT_LENGTH))
    kind: Mapped[str] = mapped_column("tipo", String(20))
    amount: Mapped[Decimal] = mapped_column("monto")
    currency: Mapped[str] = mapped_column(
        "moneda", CHAR(3), server_default=text(f"'{Currency.ARS.value}'")
    )
    created_at: Mapped[datetime] = _created_at()


class FixedExpense(Base):
    """Fixed expense with a validity range (``gastos_fijos``).

    Each amount change is a new row; ranges of the same concept must not overlap.
    ``vigente_hasta`` is inclusive and ``NULL`` means "still in force".
    """

    __tablename__ = "gastos_fijos"
    __table_args__ = (
        CheckConstraint("monto > 0", name="monto_positivo"),
        CheckConstraint(_in_values("moneda", Currency), name="moneda_valida"),
        CheckConstraint(
            "vigente_hasta IS NULL OR vigente_hasta >= vigente_desde", name="vigencia_valida"
        ),
        ExcludeConstraint(
            ("concepto", "="),
            (text("daterange(vigente_desde, vigente_hasta, '[]')"), "&&"),
            name="ex_gastos_fijos_vigencia_sin_solapamiento",
            using="gist",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    concept: Mapped[str] = mapped_column("concepto", String(CONCEPT_LENGTH))
    category_id: Mapped[int] = mapped_column(
        "categoria_id",
        SmallInteger,
        ForeignKey(Category.id, ondelete="RESTRICT"),
        index=True,
    )
    amount: Mapped[Decimal] = mapped_column("monto")
    currency: Mapped[str] = mapped_column(
        "moneda", CHAR(3), server_default=text(f"'{Currency.ARS.value}'")
    )
    valid_from: Mapped[date] = mapped_column("vigente_desde", Date)
    valid_to: Mapped[date | None] = mapped_column("vigente_hasta", Date)
    created_at: Mapped[datetime] = _created_at()


class VariableExpense(Base):
    """Day-to-day expense (``gastos_variables``)."""

    __tablename__ = "gastos_variables"
    __table_args__ = (CheckConstraint("monto > 0", name="monto_positivo"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    occurred_on: Mapped[date] = mapped_column("fecha", Date, index=True)
    concept: Mapped[str | None] = mapped_column("concepto", String(CONCEPT_LENGTH))
    category_id: Mapped[int] = mapped_column(
        "categoria_id",
        SmallInteger,
        ForeignKey(Category.id, ondelete="RESTRICT"),
        index=True,
    )
    amount: Mapped[Decimal] = mapped_column("monto")
    created_at: Mapped[datetime] = _created_at()


class InstallmentPurchase(Base):
    """Purchase paid in installments (``compras_cuotas``).

    Only the plan is stored; the schedule and the current installment number are computed
    by ``domain.installments``.
    """

    __tablename__ = "compras_cuotas"
    __table_args__ = (
        CheckConstraint("monto_total > 0", name="monto_total_positivo"),
        CheckConstraint(_in_values("moneda", Currency), name="moneda_valida"),
        CheckConstraint(
            f"cant_cuotas BETWEEN {MIN_INSTALLMENT_COUNT} AND {MAX_INSTALLMENT_COUNT}",
            name="cant_cuotas_rango",
        ),
        CheckConstraint(
            "EXTRACT(DAY FROM mes_primera_cuota) = 1", name="mes_primera_cuota_dia_uno"
        ),
        CheckConstraint("tasa_interes_pct >= 0", name="tasa_interes_no_negativa"),
        CheckConstraint(
            "monto_cuota_real IS NULL OR monto_cuota_real > 0", name="monto_cuota_real_positivo"
        ),
        CheckConstraint(
            "fecha_compra IS NULL OR fecha_compra < mes_primera_cuota + INTERVAL '1 month'",
            name="fecha_compra_no_posterior",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    concept: Mapped[str] = mapped_column("concepto", String(CONCEPT_LENGTH))
    category_id: Mapped[int] = mapped_column(
        "categoria_id",
        SmallInteger,
        ForeignKey(Category.id, ondelete="RESTRICT"),
        index=True,
    )
    total_amount: Mapped[Decimal] = mapped_column("monto_total")
    currency: Mapped[str] = mapped_column(
        "moneda", CHAR(3), server_default=text(f"'{Currency.ARS.value}'")
    )
    installment_count: Mapped[int] = mapped_column("cant_cuotas", SmallInteger)
    first_installment_month: Mapped[date] = mapped_column("mes_primera_cuota", Date, index=True)
    interest_rate_pct: Mapped[Decimal] = mapped_column(
        "tasa_interes_pct", PERCENT_TYPE, server_default=text("0")
    )
    actual_installment_amount: Mapped[Decimal | None] = mapped_column("monto_cuota_real")
    purchase_date: Mapped[date | None] = mapped_column("fecha_compra", Date)
    created_at: Mapped[datetime] = _created_at()


class Investment(Base):
    """Investment movement, e.g. buying dollars (``inversiones``)."""

    __tablename__ = "inversiones"
    __table_args__ = (
        CheckConstraint(_in_values("tipo", InvestmentType), name="tipo_valido"),
        CheckConstraint("monto_ars > 0", name="monto_ars_positivo"),
        CheckConstraint("monto_usd > 0", name="monto_usd_positivo"),
        CheckConstraint("cotizacion > 0", name="cotizacion_positiva"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    occurred_on: Mapped[date] = mapped_column("fecha", Date, index=True)
    kind: Mapped[str] = mapped_column("tipo", String(30))
    amount_ars: Mapped[Decimal] = mapped_column("monto_ars")
    amount_usd: Mapped[Decimal] = mapped_column("monto_usd")
    exchange_rate: Mapped[Decimal] = mapped_column("cotizacion", EXCHANGE_RATE_TYPE)
    created_at: Mapped[datetime] = _created_at()


class Setting(Base):
    """User preference stored as key/value (``configuracion``). Secrets live in ``.env``."""

    __tablename__ = "configuracion"

    key: Mapped[str] = mapped_column("clave", String(100), primary_key=True)
    value: Mapped[str] = mapped_column("valor", Text)
    description: Mapped[str | None] = mapped_column("descripcion", Text)
    updated_at: Mapped[datetime] = mapped_column(
        "actualizado_en", DateTime(timezone=True), server_default=func.now()
    )


class ExchangeRate(Base):
    """Daily exchange rate snapshot per currency and variant (``cotizaciones``).

    One row per ``(fecha, moneda, tipo)`` keeps storage bounded while building a daily
    historical series and serving as a resilient fallback when DolarAPI is unreachable.
    """

    __tablename__ = "cotizaciones"
    __table_args__ = (
        UniqueConstraint("fecha", "moneda", "tipo"),
        CheckConstraint("compra IS NULL OR compra > 0", name="compra_positiva"),
        CheckConstraint("venta > 0", name="venta_positiva"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    quoted_on: Mapped[date] = mapped_column("fecha", Date, index=True)
    currency: Mapped[str] = mapped_column("moneda", CHAR(3))
    kind: Mapped[str] = mapped_column("tipo", String(30))
    buy: Mapped[Decimal | None] = mapped_column("compra", EXCHANGE_RATE_TYPE)
    sell: Mapped[Decimal] = mapped_column("venta", EXCHANGE_RATE_TYPE)
    source: Mapped[str] = mapped_column("fuente", String(30), server_default=text("'dolarapi'"))
    updated_at: Mapped[datetime] = mapped_column(
        "actualizado_en", DateTime(timezone=True), server_default=func.now()
    )


class Trip(Base):
    """Planned or completed trip kept separate from monthly personal expenses (``viajes``)."""

    __tablename__ = "viajes"
    __table_args__ = (
        CheckConstraint(
            "fecha_fin IS NULL OR fecha_fin >= fecha_inicio",
            name="fechas_validas",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    name: Mapped[str] = mapped_column("nombre", String(120))
    destination: Mapped[str] = mapped_column("destino", String(120))
    start_date: Mapped[date] = mapped_column("fecha_inicio", Date, index=True)
    end_date: Mapped[date | None] = mapped_column("fecha_fin", Date)
    notes: Mapped[str | None] = mapped_column("notas", String(500))
    created_at: Mapped[datetime] = _created_at()


class TripItem(Base):
    """Budget or expense item belonging to a ``Trip`` (``viaje_items``)."""

    __tablename__ = "viaje_items"
    __table_args__ = (
        CheckConstraint("monto > 0", name="monto_positivo"),
        CheckConstraint(_in_values("categoria", TripCategory), name="categoria_valida"),
        CheckConstraint(_in_values("moneda", TripCurrency), name="moneda_valida"),
        CheckConstraint(_in_values("estado", TripItemStatus), name="estado_valido"),
        CheckConstraint(
            "tipo_cambio_manual IS NULL OR tipo_cambio_manual > 0",
            name="tipo_cambio_manual_positivo",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    trip_id: Mapped[int] = mapped_column(
        "viaje_id",
        BigInteger,
        ForeignKey(Trip.id, ondelete="CASCADE"),
        index=True,
    )
    category: Mapped[str] = mapped_column("categoria", String(30))
    concept: Mapped[str] = mapped_column("concepto", String(CONCEPT_LENGTH))
    amount: Mapped[Decimal] = mapped_column("monto")
    currency: Mapped[str] = mapped_column("moneda", CHAR(3))
    status: Mapped[str] = mapped_column(
        "estado", String(15), server_default=text(f"'{TripItemStatus.ESTIMATED.value}'")
    )
    manual_exchange_rate: Mapped[Decimal | None] = mapped_column(
        "tipo_cambio_manual", EXCHANGE_RATE_TYPE
    )
    created_at: Mapped[datetime] = _created_at()


class MonthlyExpenseHistory(Base):
    """Historical monthly total expenses imported from prior spreadsheets.

    Kept separate from granular operational tables so flat historical totals enrich
    monthly expense trend analysis without distorting category breakdowns or savings.
    """

    __tablename__ = "historico_gastos_mensuales"
    __table_args__ = (
        CheckConstraint("EXTRACT(DAY FROM mes) = 1", name="mes_dia_uno"),
        CheckConstraint("gasto_total > 0", name="gasto_total_positivo"),
    )

    month: Mapped[date] = mapped_column("mes", Date, primary_key=True)
    total_expense: Mapped[Decimal] = mapped_column("gasto_total")
    source: Mapped[str] = mapped_column("fuente", String(30), server_default=text("'excel'"))
    created_at: Mapped[datetime] = _created_at()
