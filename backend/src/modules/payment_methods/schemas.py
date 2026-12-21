"""Pydantic v2 HTTP schemas for payment methods (`/api/v1/payment-methods`)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from core.money import DollarRateType
from modules.payment_methods.models import (
    MAX_BILLING_DAY,
    MIN_BILLING_DAY,
    PAYMENT_METHOD_NAME_MAX_LENGTH,
    PaymentMethodType,
)

# Generous input cap lets the service trim surrounding whitespace before enforcing exact 4 digits.
RAW_LAST_DIGITS_MAX_LENGTH = 16


class PaymentMethodCreateRequest(BaseModel):
    """Payload submitted to `POST /api/v1/payment-methods`."""

    nombre: str = Field(
        min_length=1,
        max_length=PAYMENT_METHOD_NAME_MAX_LENGTH,
        description="Display name (unique case-insensitively, e.g. 'Visa Galicia').",
    )
    tipo: PaymentMethodType = Field(
        description="Payment method type: credito, debito, efectivo, or transferencia.",
    )
    ultimos_digitos: str | None = Field(
        default=None,
        max_length=RAW_LAST_DIGITS_MAX_LENGTH,
        description="Optional 4-digit card suffix (allowed only for credito/debito).",
    )
    dia_cierre: int | None = Field(
        default=None,
        ge=MIN_BILLING_DAY,
        le=MAX_BILLING_DAY,
        description="Optional informational statement closing day 1-31 (credit cards only).",
    )
    dia_vencimiento: int | None = Field(
        default=None,
        ge=MIN_BILLING_DAY,
        le=MAX_BILLING_DAY,
        description="Optional informational statement due day 1-31 (credit cards only).",
    )


class PaymentMethodUpdateRequest(BaseModel):
    """Partial update payload submitted to `PATCH /api/v1/payment-methods/{payment_method_id}`."""

    nombre: str | None = Field(
        default=None,
        min_length=1,
        max_length=PAYMENT_METHOD_NAME_MAX_LENGTH,
    )
    tipo: PaymentMethodType | None = None
    ultimos_digitos: str | None = Field(default=None, max_length=RAW_LAST_DIGITS_MAX_LENGTH)
    dia_cierre: int | None = Field(default=None, ge=MIN_BILLING_DAY, le=MAX_BILLING_DAY)
    dia_vencimiento: int | None = Field(default=None, ge=MIN_BILLING_DAY, le=MAX_BILLING_DAY)
    activo: bool | None = None


class PaymentMethodResponse(BaseModel):
    """Serialized payment method returned by `/api/v1/payment-methods`."""

    model_config = ConfigDict(from_attributes=True)

    id_medio_pago: int
    nombre: str
    tipo: PaymentMethodType
    ultimos_digitos: str | None
    dia_cierre: int | None
    dia_vencimiento: int | None
    activo: bool


class PaymentMethodSummaryItemResponse(BaseModel):
    """Monthly expense breakdown (variable + fixed + installments) for one payment method."""

    model_config = ConfigDict(from_attributes=True)

    id_medio_pago: int
    nombre: str
    tipo: PaymentMethodType
    ultimos_digitos: str | None
    dia_cierre: int | None
    dia_vencimiento: int | None
    activo: bool
    gastos_variables_ars: Decimal
    gastos_fijos_ars: Decimal
    gastos_fijos_usd: Decimal
    cuotas_ars: Decimal
    cuotas_usd: Decimal
    total_ars: Decimal
    total_usd: Decimal
    total_ars_eq: Decimal | None
    porcentaje: Decimal | None
    cantidad_variables: int
    cantidad_fijos: int
    cantidad_cuotas: int


class UnassignedPaymentSummaryResponse(BaseModel):
    """Monthly expenses not tagged with any payment method (`medio_pago_id IS NULL`)."""

    model_config = ConfigDict(from_attributes=True)

    gastos_variables_ars: Decimal
    gastos_fijos_ars: Decimal
    gastos_fijos_usd: Decimal
    cuotas_ars: Decimal
    cuotas_usd: Decimal
    total_ars: Decimal
    total_usd: Decimal
    total_ars_eq: Decimal | None
    porcentaje: Decimal | None
    cantidad_variables: int
    cantidad_fijos: int
    cantidad_cuotas: int


class PaymentMethodsSummaryResponse(BaseModel):
    """Monthly statement summary across all payment methods plus unassigned expenses."""

    model_config = ConfigDict(from_attributes=True)

    mes: date
    dolar_referencia: DollarRateType
    cotizacion_usd: Decimal | None
    total_ars: Decimal
    total_usd: Decimal
    total_ars_eq: Decimal | None
    items: list[PaymentMethodSummaryItemResponse]
    sin_asignar: UnassignedPaymentSummaryResponse


class PaymentMethodProjectionBreakdownResponse(BaseModel):
    """Projected fixed + installment commitments for one payment method (or unassigned)."""

    model_config = ConfigDict(from_attributes=True)

    medio_pago_id: int | None
    nombre: str | None
    tipo: PaymentMethodType | None
    ultimos_digitos: str | None
    gastos_fijos_ars: Decimal
    gastos_fijos_usd: Decimal
    cuotas_ars: Decimal
    cuotas_usd: Decimal
    total_ars: Decimal
    total_usd: Decimal
    total_ars_eq: Decimal | None
    cantidad_fijos: int
    cantidad_cuotas: int


class PaymentMethodProjectionMonthResponse(BaseModel):
    """Single month entry in the future payment-method statements projection."""

    model_config = ConfigDict(from_attributes=True)

    mes: date
    cotizacion_usd: Decimal | None
    gastos_fijos_ars: Decimal
    gastos_fijos_usd: Decimal
    cuotas_ars: Decimal
    cuotas_usd: Decimal
    total_ars: Decimal
    total_usd: Decimal
    total_ars_eq: Decimal | None
    cantidad_fijos: int
    cantidad_cuotas: int
    por_medio: list[PaymentMethodProjectionBreakdownResponse]


class PaymentMethodsProjectionResponse(BaseModel):
    """Contiguous future statement projection combining active fixed expenses and installments."""

    model_config = ConfigDict(from_attributes=True)

    start_month: date
    end_month: date
    months: int
    medio_pago_id: int | None
    sin_medio_pago: bool = False
    dolar_referencia: DollarRateType
    items: list[PaymentMethodProjectionMonthResponse]
