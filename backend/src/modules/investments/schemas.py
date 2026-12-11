"""Pydantic v2 HTTP schemas for investments (`/api/v1/investments`)."""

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
    StrictMoneyDecimal,
)
from modules.investments.models import InvestmentType

PositiveMoney = Annotated[
    StrictMoneyDecimal, Field(gt=0, max_digits=MONEY_PRECISION, decimal_places=MONEY_SCALE)
]
PositiveRate = Annotated[
    StrictMoneyDecimal,
    Field(gt=0, max_digits=EXCHANGE_RATE_PRECISION, decimal_places=EXCHANGE_RATE_SCALE),
]


class InvestmentCreateRequest(BaseModel):
    fecha: StrictCalendarDate | None = None
    tipo: InvestmentType
    monto_ars: PositiveMoney
    monto_usd: PositiveMoney
    cotizacion: PositiveRate | None = None


class InvestmentUpdateRequest(BaseModel):
    fecha: StrictCalendarDate | None = None
    tipo: InvestmentType | None = None
    monto_ars: PositiveMoney | None = None
    monto_usd: PositiveMoney | None = None
    cotizacion: PositiveRate | None = None


class InvestmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id_inversion: int
    fecha: date
    tipo: InvestmentType
    monto_ars: Decimal
    monto_usd: Decimal
    cotizacion: Decimal
