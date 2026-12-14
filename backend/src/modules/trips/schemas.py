"""Pydantic v2 HTTP schemas for multi-currency trips (`/api/v1/trips/*`)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from core.clock import StrictCalendarDate
from core.money import (
    EXCHANGE_RATE_PRECISION,
    EXCHANGE_RATE_SCALE,
    MONEY_PRECISION,
    MONEY_SCALE,
    DollarRateType,
    StrictMoneyDecimal,
)
from modules.trips.domain import (
    DEFAULT_TRIP_ITEM_STATUS,
    TripCurrency,
    TripItemStatus,
    TripRateSource,
)
from modules.trips.models import (
    TRIP_DESTINATION_MAX_LENGTH,
    TRIP_ITEM_CATEGORY_MAX_LENGTH,
    TRIP_ITEM_CONCEPT_MAX_LENGTH,
    TRIP_NAME_MAX_LENGTH,
    TRIP_NOTES_MAX_LENGTH,
)

PositiveMoney = Annotated[
    StrictMoneyDecimal,
    Field(gt=0, max_digits=MONEY_PRECISION, decimal_places=MONEY_SCALE),
]
PositiveRate = Annotated[
    StrictMoneyDecimal,
    Field(gt=0, max_digits=EXCHANGE_RATE_PRECISION, decimal_places=EXCHANGE_RATE_SCALE),
]


class TripCreateRequest(BaseModel):
    """Payload submitted to `POST /api/v1/trips`."""

    nombre: str = Field(min_length=1, max_length=TRIP_NAME_MAX_LENGTH)
    destino: str = Field(min_length=1, max_length=TRIP_DESTINATION_MAX_LENGTH)
    fecha_inicio: StrictCalendarDate
    fecha_fin: StrictCalendarDate | None = None
    notas: str | None = Field(default=None, max_length=TRIP_NOTES_MAX_LENGTH)


class TripUpdateRequest(BaseModel):
    """Partial update payload for `PATCH /api/v1/trips/{id_viaje}`."""

    nombre: str | None = Field(default=None, min_length=1, max_length=TRIP_NAME_MAX_LENGTH)
    destino: str | None = Field(default=None, min_length=1, max_length=TRIP_DESTINATION_MAX_LENGTH)
    fecha_inicio: StrictCalendarDate | None = None
    fecha_fin: StrictCalendarDate | None = None
    notas: str | None = Field(default=None, max_length=TRIP_NOTES_MAX_LENGTH)


class TripItemCreateRequest(BaseModel):
    """Payload submitted to `POST /api/v1/trips/{id_viaje}/items`."""

    categoria: str = Field(min_length=1, max_length=TRIP_ITEM_CATEGORY_MAX_LENGTH)
    concepto: str = Field(min_length=1, max_length=TRIP_ITEM_CONCEPT_MAX_LENGTH)
    monto: PositiveMoney
    moneda: TripCurrency = "USD"
    estado: TripItemStatus = DEFAULT_TRIP_ITEM_STATUS
    tipo_cambio_manual: PositiveRate | None = Field(
        default=None,
        description=(
            "ARS per 1 unit of foreign currency. Required for EUR/BRL/CLP/UYU, optional override "
            "for USD, and omitted for ARS."
        ),
    )


class TripItemUpdateRequest(BaseModel):
    """Partial update payload for `PATCH /api/v1/trips/{id_viaje}/items/{id_viaje_item}`."""

    categoria: str | None = Field(
        default=None, min_length=1, max_length=TRIP_ITEM_CATEGORY_MAX_LENGTH
    )
    concepto: str | None = Field(
        default=None, min_length=1, max_length=TRIP_ITEM_CONCEPT_MAX_LENGTH
    )
    monto: PositiveMoney | None = None
    moneda: TripCurrency | None = None
    estado: TripItemStatus | None = None
    tipo_cambio_manual: PositiveRate | None = None


class TripItemResponse(BaseModel):
    """Budget item enriched with its ARS valuation and applied exchange-rate provenance."""

    id_viaje_item: int
    viaje_id: int
    categoria: str
    concepto: str
    monto: Decimal
    moneda: TripCurrency
    estado: TripItemStatus
    tipo_cambio_manual: Decimal | None
    monto_ars: Decimal | None
    tipo_cambio_aplicado: Decimal | None
    fuente_tipo_cambio: TripRateSource


class TripSavingsPlanResponse(BaseModel):
    """Multi-currency ARS budget totals and monthly savings feasibility against current capacity."""

    model_config = ConfigDict(from_attributes=True)

    total_ars: Decimal | None
    pagado_ars: Decimal | None
    reservado_ars: Decimal | None
    estimado_ars: Decimal | None
    pendiente_ars: Decimal | None
    progreso_pct: Decimal | None
    meses_restantes: int
    ahorro_mensual_necesario_ars: Decimal | None
    capacidad_ahorro_mensual_ars: Decimal | None
    diferencia_mensual_ars: Decimal | None
    porcentaje_capacidad_usada: Decimal | None
    es_alcanzable: bool | None
    items_sin_cotizacion: int


class TripSummaryResponse(BaseModel):
    """Trip metadata paired with its live savings plan."""

    id_viaje: int
    nombre: str
    destino: str
    fecha_inicio: date
    fecha_fin: date | None
    notas: str | None
    cantidad_items: int
    dolar_referencia: DollarRateType
    cotizacion_usd: Decimal | None
    plan: TripSavingsPlanResponse


class TripDetailResponse(TripSummaryResponse):
    """Full trip summary plus every evaluated multi-currency item."""

    items: list[TripItemResponse]
