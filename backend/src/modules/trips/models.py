"""SQLAlchemy ORM models for isolated multi-currency trips (`viajes` and `viaje_items`)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Date,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from core.db import BUSINESS_SCHEMA, Base
from core.money import (
    EXCHANGE_RATE_PRECISION,
    EXCHANGE_RATE_SCALE,
    MONEY_PRECISION,
    MONEY_SCALE,
)
from modules.trips.domain import DEFAULT_TRIP_ITEM_STATUS

TRIP_NAME_MAX_LENGTH = 120
TRIP_DESTINATION_MAX_LENGTH = 120
TRIP_NOTES_MAX_LENGTH = 500
TRIP_ITEM_CATEGORY_MAX_LENGTH = 60
TRIP_ITEM_CONCEPT_MAX_LENGTH = 120
TRIP_CURRENCY_MAX_LENGTH = 3
TRIP_STATUS_MAX_LENGTH = 16


class Trip(Base):
    """Planned trip (`negocio.viajes`), completely isolated from personal spending tables."""

    __tablename__ = "viajes"
    __table_args__ = (
        CheckConstraint("btrim(nombre) <> ''", name="nombre_not_blank"),
        CheckConstraint("btrim(destino) <> ''", name="destino_not_blank"),
        CheckConstraint(
            "fecha_fin IS NULL OR fecha_fin >= fecha_inicio",
            name="valid_fechas",
        ),
        CheckConstraint("notas IS NULL OR btrim(notas) <> ''", name="notas_not_blank"),
        Index("ix_viajes_fecha_inicio", "fecha_inicio"),
    )

    id_viaje: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    nombre: Mapped[str] = mapped_column(String(TRIP_NAME_MAX_LENGTH), nullable=False)
    destino: Mapped[str] = mapped_column(String(TRIP_DESTINATION_MAX_LENGTH), nullable=False)
    fecha_inicio: Mapped[date] = mapped_column(Date, nullable=False)
    fecha_fin: Mapped[date | None] = mapped_column(Date, nullable=True, default=None)
    notas: Mapped[str | None] = mapped_column(
        String(TRIP_NOTES_MAX_LENGTH), nullable=True, default=None
    )


class TripItem(Base):
    """Budget item inside a trip (`negocio.viaje_items`) supporting 6 currencies and 3 states."""

    __tablename__ = "viaje_items"
    __table_args__ = (
        CheckConstraint("btrim(categoria) <> ''", name="categoria_not_blank"),
        CheckConstraint("btrim(concepto) <> ''", name="concepto_not_blank"),
        CheckConstraint("monto > 0", name="monto_positive"),
        CheckConstraint(
            "moneda IN ('ARS', 'USD', 'EUR', 'BRL', 'CLP', 'UYU')",
            name="valid_moneda",
        ),
        CheckConstraint(
            "estado IN ('estimado', 'reservado', 'pagado')",
            name="valid_estado",
        ),
        CheckConstraint(
            "tipo_cambio_manual IS NULL OR tipo_cambio_manual > 0",
            name="tipo_cambio_manual_positive",
        ),
        CheckConstraint(
            "moneda IN ('ARS', 'USD') OR tipo_cambio_manual IS NOT NULL",
            name="manual_rate_required_for_non_usd",
        ),
        CheckConstraint(
            "moneda <> 'ARS' OR tipo_cambio_manual IS NULL",
            name="no_manual_rate_for_ars",
        ),
        Index("ix_viaje_items_viaje_id", "viaje_id"),
    )

    id_viaje_item: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    viaje_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey(f"{BUSINESS_SCHEMA}.viajes.id_viaje", ondelete="CASCADE"),
        nullable=False,
    )
    categoria: Mapped[str] = mapped_column(String(TRIP_ITEM_CATEGORY_MAX_LENGTH), nullable=False)
    concepto: Mapped[str] = mapped_column(String(TRIP_ITEM_CONCEPT_MAX_LENGTH), nullable=False)
    monto: Mapped[Decimal] = mapped_column(Numeric(MONEY_PRECISION, MONEY_SCALE), nullable=False)
    moneda: Mapped[str] = mapped_column(String(TRIP_CURRENCY_MAX_LENGTH), nullable=False)
    estado: Mapped[str] = mapped_column(
        String(TRIP_STATUS_MAX_LENGTH),
        nullable=False,
        default=DEFAULT_TRIP_ITEM_STATUS,
        server_default=text(f"'{DEFAULT_TRIP_ITEM_STATUS}'"),
    )
    tipo_cambio_manual: Mapped[Decimal | None] = mapped_column(
        Numeric(EXCHANGE_RATE_PRECISION, EXCHANGE_RATE_SCALE),
        nullable=True,
        default=None,
    )
