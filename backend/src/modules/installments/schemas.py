"""Pydantic v2 HTTP request/response schemas for installments (`/api/v1/installments`)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from pydantic import BaseModel, Field

from core.clock import StrictCalendarDate
from core.money import MONEY_PRECISION, MONEY_SCALE, StrictMoneyDecimal
from modules.installments.domain import (
    MAX_INSTALLMENTS,
    MIN_INSTALLMENTS,
    RATE_PRECISION,
    RATE_SCALE,
    ZERO_RATE,
    FinancingMode,
    InstallmentStatus,
)
from modules.installments.models import CONCEPT_MAX_LENGTH, InstallmentCurrency


class InstallmentCreateRequest(BaseModel):
    """Payload submitted to `POST /api/v1/installments`."""

    concepto: str = Field(min_length=1, max_length=CONCEPT_MAX_LENGTH)
    categoria_id: int = Field(ge=1)
    medio_pago_id: int | None = Field(default=None, ge=1)
    monto_total: StrictMoneyDecimal = Field(
        gt=0,
        max_digits=MONEY_PRECISION,
        decimal_places=MONEY_SCALE,
        description="Cash/list purchase total as decimal string or integer (max 2 decimals).",
    )
    moneda: InstallmentCurrency = "ARS"
    cant_cuotas: int = Field(
        ge=MIN_INSTALLMENTS,
        le=MAX_INSTALLMENTS,
        description="Number of monthly installments (1 to 120).",
    )
    mes_primera_cuota: StrictCalendarDate = Field(
        description="First installment billing month normalized to day 1 (YYYY-MM-01).",
    )
    tasa_interes_pct: StrictMoneyDecimal = Field(
        default=ZERO_RATE,
        ge=0,
        max_digits=RATE_PRECISION,
        decimal_places=RATE_SCALE,
        description="Optional total surcharge percentage (0 to 999.9999, max 4 decimals).",
    )
    monto_cuota_real: StrictMoneyDecimal | None = Field(
        default=None,
        gt=0,
        max_digits=MONEY_PRECISION,
        decimal_places=MONEY_SCALE,
        description=(
            "Optional exact monthly installment from statement; takes precedence over interest."
        ),
    )
    fecha_compra: StrictCalendarDate | None = Field(
        default=None,
        description="Optional original purchase calendar date (YYYY-MM-DD).",
    )


class InstallmentUpdateRequest(BaseModel):
    """Partial update payload for `PATCH /api/v1/installments/{id_cuota}`."""

    concepto: str | None = Field(default=None, min_length=1, max_length=CONCEPT_MAX_LENGTH)
    categoria_id: int | None = Field(default=None, ge=1)
    medio_pago_id: int | None = Field(default=None, ge=1)
    monto_total: StrictMoneyDecimal | None = Field(
        default=None,
        gt=0,
        max_digits=MONEY_PRECISION,
        decimal_places=MONEY_SCALE,
    )
    moneda: InstallmentCurrency | None = None
    cant_cuotas: int | None = Field(default=None, ge=MIN_INSTALLMENTS, le=MAX_INSTALLMENTS)
    mes_primera_cuota: StrictCalendarDate | None = None
    tasa_interes_pct: StrictMoneyDecimal | None = Field(
        default=None,
        ge=0,
        max_digits=RATE_PRECISION,
        decimal_places=RATE_SCALE,
    )
    monto_cuota_real: StrictMoneyDecimal | None = Field(
        default=None,
        gt=0,
        max_digits=MONEY_PRECISION,
        decimal_places=MONEY_SCALE,
    )
    fecha_compra: StrictCalendarDate | None = None


class InstallmentResponse(BaseModel):
    """Installment purchase combined with its on-the-fly computed status for a reference month."""

    id_cuota: int
    concepto: str
    categoria_id: int
    medio_pago_id: int | None
    monto_total: Decimal
    moneda: InstallmentCurrency
    cant_cuotas: int
    mes_primera_cuota: date
    tasa_interes_pct: Decimal
    monto_cuota_real: Decimal | None
    fecha_compra: date | None

    reference_month: date
    status: InstallmentStatus
    financing_mode: FinancingMode
    total_financiado: Decimal
    recargo_total: Decimal
    mes_ultima_cuota: date
    cuota_actual: int | None
    monto_cuota_actual: Decimal | None
    cuotas_pagadas: int
    cuotas_restantes: int
    monto_pagado: Decimal
    monto_restante: Decimal


class InstallmentScheduleEntryResponse(BaseModel):
    """Single month entry in a purchase's full installment schedule."""

    numero_cuota: int
    mes: date
    monto: Decimal


class InstallmentDetailResponse(InstallmentResponse):
    """Installment purchase snapshot plus its complete month-by-month schedule."""

    cronograma: list[InstallmentScheduleEntryResponse]


class FutureCalendarMonthResponse(BaseModel):
    """Monthly aggregated installment commitments separated by currency."""

    mes: date
    total_ars: Decimal
    total_usd: Decimal
    cantidad_cuotas: int


class FutureCalendarResponse(BaseModel):
    """Projected future monthly installment commitments across a calendar horizon."""

    start_month: date
    months: int
    items: list[FutureCalendarMonthResponse]
