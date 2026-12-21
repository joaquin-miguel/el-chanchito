"""Pydantic v2 HTTP schemas for payment methods (`/api/v1/payment-methods`)."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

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
