"""Pydantic v2 HTTP schemas for exchange rates (`/api/v1/rates`)."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from modules.rates.models import DollarRateType, RateCurrency, RateSource


class RateQuoteResponse(BaseModel):
    """Serialized USD quote returned by `/api/v1/rates` and `/api/v1/rates/current`."""

    model_config = ConfigDict(from_attributes=True)

    fecha: date
    moneda: RateCurrency
    tipo: DollarRateType
    compra: Decimal | None
    venta: Decimal
    fuente: str
    actualizado_en: datetime
    source: RateSource
    is_fallback: bool


class RatesOverviewResponse(BaseModel):
    """All supported USD quotes together with the active reference dollar preference."""

    model_config = ConfigDict(from_attributes=True)

    dolar_referencia: DollarRateType
    items: list[RateQuoteResponse]
