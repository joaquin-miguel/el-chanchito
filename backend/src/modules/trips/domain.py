"""Pure multi-currency trip conversion and savings-plan engine (zero DB/HTTP coupling)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Literal

from core import clock
from core.errors import ValidationDomainError
from core.money import (
    ZERO_AMOUNT,
    MoneyInput,
    round_half_up,
    to_money,
    validate_positive_money,
    validate_positive_rate,
)
from core.months import first_day_of_month, months_between

TripCurrency = Literal["ARS", "USD", "EUR", "BRL", "CLP", "UYU"]
TripItemStatus = Literal["estimado", "reservado", "pagado"]
TripRateSource = Literal["native_ars", "manual", "market_usd", "unavailable"]

VALID_TRIP_CURRENCIES: tuple[TripCurrency, ...] = ("ARS", "USD", "EUR", "BRL", "CLP", "UYU")
MANUAL_RATE_REQUIRED_CURRENCIES: frozenset[TripCurrency] = frozenset({"EUR", "BRL", "CLP", "UYU"})
VALID_TRIP_ITEM_STATUSES: tuple[TripItemStatus, ...] = ("estimado", "reservado", "pagado")
DEFAULT_TRIP_ITEM_STATUS: TripItemStatus = "estimado"

NATIVE_ARS_RATE = Decimal("1.0000")
PERCENT_SCALE = Decimal("100")


def validate_trip_currency(raw_currency: str) -> TripCurrency:
    """Validate that a trip item currency belongs to the supported multi-currency set."""
    normalized = raw_currency.strip().upper()
    if normalized not in VALID_TRIP_CURRENCIES:
        allowed = ", ".join(VALID_TRIP_CURRENCIES)
        raise ValidationDomainError(
            f"Trip currency must be one of: {allowed}.",
            code="invalid_trip_currency",
        )
    return normalized


def validate_trip_item_status(raw_status: str) -> TripItemStatus:
    """Validate that a trip item status is `estimado`, `reservado`, or `pagado`."""
    normalized = raw_status.strip().lower()
    if normalized not in VALID_TRIP_ITEM_STATUSES:
        allowed = ", ".join(VALID_TRIP_ITEM_STATUSES)
        raise ValidationDomainError(
            f"Trip item status must be one of: {allowed}.",
            code="invalid_trip_item_status",
        )
    return normalized


def validate_item_exchange_rate(
    *,
    moneda: TripCurrency,
    tipo_cambio_manual: MoneyInput | None,
) -> Decimal | None:
    """Enforce currency-specific manual FX rules without coupling `trips` to non-USD feeds.

    - `ARS`: manual FX rate is forbidden (always 1:1).
    - `USD`: manual FX rate is optional (falls back to market USD quote when omitted).
    - `EUR / BRL / CLP / UYU`: manual FX rate (ARS per unit) is required.
    """
    if moneda == "ARS":
        if tipo_cambio_manual is not None:
            raise ValidationDomainError(
                "Field 'tipo_cambio_manual' must be omitted for ARS items.",
                code="unexpected_manual_rate",
            )
        return None

    if tipo_cambio_manual is None:
        if moneda in MANUAL_RATE_REQUIRED_CURRENCIES:
            raise ValidationDomainError(
                f"Field 'tipo_cambio_manual' is required for '{moneda}' items.",
                code="missing_manual_rate",
            )
        return None

    return validate_positive_rate(tipo_cambio_manual, field_name="tipo_cambio_manual")


def validate_trip_dates(
    *,
    fecha_inicio: date,
    fecha_fin: date | None,
) -> tuple[date, date | None]:
    """Validate pure calendar trip dates and enforce `fecha_fin >= fecha_inicio` when set."""
    validated_start = clock.validate_calendar_date(fecha_inicio, field_name="fecha_inicio")
    validated_end = (
        clock.validate_calendar_date(fecha_fin, field_name="fecha_fin")
        if fecha_fin is not None
        else None
    )
    if validated_end is not None and validated_end < validated_start:
        raise ValidationDomainError(
            "End date 'fecha_fin' cannot be earlier than 'fecha_inicio'.",
            code="invalid_trip_date_range",
        )
    return validated_start, validated_end


@dataclass(frozen=True, slots=True)
class TripItemValuationInput:
    """Pure validated item terms needed to value a trip item in ARS."""

    monto: Decimal
    moneda: TripCurrency
    estado: TripItemStatus
    tipo_cambio_manual: Decimal | None = None

    def __post_init__(self) -> None:
        validated_currency = validate_trip_currency(self.moneda)
        object.__setattr__(self, "monto", validate_positive_money(self.monto, field_name="monto"))
        object.__setattr__(self, "moneda", validated_currency)
        object.__setattr__(self, "estado", validate_trip_item_status(self.estado))
        object.__setattr__(
            self,
            "tipo_cambio_manual",
            validate_item_exchange_rate(
                moneda=validated_currency,
                tipo_cambio_manual=self.tipo_cambio_manual,
            ),
        )


@dataclass(frozen=True, slots=True)
class EvaluatedTripItem:
    """ARS valuation result for a single trip item with explicit rate provenance."""

    monto_ars: Decimal | None
    tipo_cambio_aplicado: Decimal | None
    fuente_tipo_cambio: TripRateSource


@dataclass(frozen=True, slots=True)
class TripSavingsPlan:
    """Computed ARS budget breakdown and monthly savings feasibility against current capacity."""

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


def evaluate_trip_item(
    item: TripItemValuationInput,
    *,
    usd_market_rate: Decimal | None,
) -> EvaluatedTripItem:
    """Convert one trip item to ARS, prioritizing `tipo_cambio_manual` over market USD rate."""
    if item.moneda == "ARS":
        return EvaluatedTripItem(
            monto_ars=item.monto,
            tipo_cambio_aplicado=NATIVE_ARS_RATE,
            fuente_tipo_cambio="native_ars",
        )

    if item.tipo_cambio_manual is not None:
        return EvaluatedTripItem(
            monto_ars=round_half_up(item.monto * item.tipo_cambio_manual),
            tipo_cambio_aplicado=item.tipo_cambio_manual,
            fuente_tipo_cambio="manual",
        )

    if item.moneda == "USD" and usd_market_rate is not None:
        validated_market = validate_positive_rate(usd_market_rate, field_name="usd_market_rate")
        return EvaluatedTripItem(
            monto_ars=round_half_up(item.monto * validated_market),
            tipo_cambio_aplicado=validated_market,
            fuente_tipo_cambio="market_usd",
        )

    return EvaluatedTripItem(
        monto_ars=None,
        tipo_cambio_aplicado=None,
        fuente_tipo_cambio="unavailable",
    )


def build_trip_savings_plan(
    items: Sequence[TripItemValuationInput],
    *,
    fecha_inicio: date,
    today: date,
    usd_market_rate: Decimal | None,
    capacidad_ahorro_mensual_ars: Decimal | None,
) -> tuple[list[EvaluatedTripItem], TripSavingsPlan]:
    """Evaluate all items and cross required monthly savings with current savings capacity."""
    validated_start = clock.validate_calendar_date(fecha_inicio, field_name="fecha_inicio")
    validated_today = clock.validate_calendar_date(today, field_name="today")
    capacity = (
        to_money(capacidad_ahorro_mensual_ars) if capacidad_ahorro_mensual_ars is not None else None
    )

    evaluated = [evaluate_trip_item(item, usd_market_rate=usd_market_rate) for item in items]
    meses_restantes = max(
        0,
        months_between(first_day_of_month(validated_today), first_day_of_month(validated_start)),
    )
    items_sin_cotizacion = sum(1 for result in evaluated if result.monto_ars is None)

    # Stay honest if any USD item lacks both manual FX and live/fallback market rate.
    if items_sin_cotizacion > 0:
        return evaluated, TripSavingsPlan(
            total_ars=None,
            pagado_ars=None,
            reservado_ars=None,
            estimado_ars=None,
            pendiente_ars=None,
            progreso_pct=None,
            meses_restantes=meses_restantes,
            ahorro_mensual_necesario_ars=None,
            capacidad_ahorro_mensual_ars=capacity,
            diferencia_mensual_ars=None,
            porcentaje_capacidad_usada=None,
            es_alcanzable=None,
            items_sin_cotizacion=items_sin_cotizacion,
        )

    totals_by_status: dict[TripItemStatus, Decimal] = {
        "pagado": ZERO_AMOUNT,
        "reservado": ZERO_AMOUNT,
        "estimado": ZERO_AMOUNT,
    }
    for item, result in zip(items, evaluated, strict=True):
        if result.monto_ars is not None:
            totals_by_status[item.estado] = to_money(
                totals_by_status[item.estado] + result.monto_ars
            )

    pagado_ars = totals_by_status["pagado"]
    reservado_ars = totals_by_status["reservado"]
    estimado_ars = totals_by_status["estimado"]
    pendiente_ars = to_money(reservado_ars + estimado_ars)
    total_ars = to_money(pagado_ars + pendiente_ars)

    progreso_pct = (
        round_half_up((pagado_ars * PERCENT_SCALE) / total_ars)
        if total_ars > ZERO_AMOUNT
        else ZERO_AMOUNT
    )

    if pendiente_ars == ZERO_AMOUNT:
        ahorro_mensual_necesario_ars = ZERO_AMOUNT
    elif meses_restantes == 0:
        # Departure month reached or passed: the entire remaining balance is needed immediately.
        ahorro_mensual_necesario_ars = pendiente_ars
    else:
        ahorro_mensual_necesario_ars = round_half_up(pendiente_ars / Decimal(meses_restantes))

    diferencia_mensual_ars = (
        to_money(capacity - ahorro_mensual_necesario_ars) if capacity is not None else None
    )
    if pendiente_ars == ZERO_AMOUNT:
        es_alcanzable: bool | None = True
        porcentaje_capacidad_usada: Decimal | None = ZERO_AMOUNT
    elif capacity is None:
        es_alcanzable = None
        porcentaje_capacidad_usada = None
    else:
        es_alcanzable = capacity >= ahorro_mensual_necesario_ars
        porcentaje_capacidad_usada = (
            round_half_up((ahorro_mensual_necesario_ars * PERCENT_SCALE) / capacity)
            if capacity > ZERO_AMOUNT
            else None
        )

    return evaluated, TripSavingsPlan(
        total_ars=total_ars,
        pagado_ars=pagado_ars,
        reservado_ars=reservado_ars,
        estimado_ars=estimado_ars,
        pendiente_ars=pendiente_ars,
        progreso_pct=progreso_pct,
        meses_restantes=meses_restantes,
        ahorro_mensual_necesario_ars=ahorro_mensual_necesario_ars,
        capacidad_ahorro_mensual_ars=capacity,
        diferencia_mensual_ars=diferencia_mensual_ars,
        porcentaje_capacidad_usada=porcentaje_capacidad_usada,
        es_alcanzable=es_alcanzable,
        items_sin_cotizacion=0,
    )
