"""Pydantic v2 HTTP schemas for investments (`/api/v1/investments`)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from core.clock import StrictCalendarDate
from core.money import (
    EXCHANGE_RATE_PRECISION,
    EXCHANGE_RATE_SCALE,
    MONEY_PRECISION,
    MONEY_SCALE,
    StrictMoneyDecimal,
)
from modules.investments.models import InvestmentType


class InvestmentCreateRequest(BaseModel):
    """Payload submitted to `POST /api/v1/investments`."""

    fecha: StrictCalendarDate | None = Field(
        default=None,
        description="Calendar date YYYY-MM-DD (defaults to today ART when omitted).",
    )
    tipo: InvestmentType
    monto_ars: StrictMoneyDecimal = Field(
        gt=0,
        max_digits=MONEY_PRECISION,
        decimal_places=MONEY_SCALE,
    )
    monto_usd: StrictMoneyDecimal = Field(
        gt=0,
        max_digits=MONEY_PRECISION,
        decimal_places=MONEY_SCALE,
    )
    cotizacion: StrictMoneyDecimal | None = Field(
        default=None,
        gt=0,
        max_digits=EXCHANGE_RATE_PRECISION,
        decimal_places=EXCHANGE_RATE_SCALE,
        description="Optional implied ARS/USD rate (derived as monto_ars / monto_usd if omitted).",
    )


class InvestmentUpdateRequest(BaseModel):
    """Partial update payload submitted to `PATCH /api/v1/investments/{id_inversion}`."""

    fecha: StrictCalendarDate | None = None
    tipo: InvestmentType | None = None
    monto_ars: StrictMoneyDecimal | None = Field(
        default=None,
        gt=0,
        max_digits=MONEY_PRECISION,
        decimal_places=MONEY_SCALE,
    )
    monto_usd: StrictMoneyDecimal | None = Field(
        default=None,
        gt=0,
        max_digits=MONEY_PRECISION,
        decimal_places=MONEY_SCALE,
    )
    cotizacion: StrictMoneyDecimal | None = Field(
        default=None,
        gt=0,
        max_digits=EXCHANGE_RATE_PRECISION,
        decimal_places=EXCHANGE_RATE_SCALE,
    )


class InvestmentResponse(BaseModel):
    """Serialized investment operation returned by `/api/v1/investments`."""

    model_config = ConfigDict(from_attributes=True)

    id_inversion: int
    fecha: date
    tipo: InvestmentType
    monto_ars: Decimal
    monto_usd: Decimal
    cotizacion: Decimal
