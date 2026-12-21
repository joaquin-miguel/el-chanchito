"""Pydantic v2 HTTP request/response schemas for fixed expenses (`/api/v1/fixed-expenses`)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from core.clock import StrictCalendarDate
from core.money import MONEY_PRECISION, MONEY_SCALE, StrictMoneyDecimal
from modules.fixed_expenses.models import CONCEPT_MAX_LENGTH, FixedExpenseCurrency


class FixedExpenseCreateRequest(BaseModel):
    """Payload submitted to `POST /api/v1/fixed-expenses`."""

    concepto: str = Field(min_length=1, max_length=CONCEPT_MAX_LENGTH)
    categoria_id: int = Field(ge=1)
    medio_pago_id: int | None = Field(default=None, ge=1)
    monto: StrictMoneyDecimal = Field(
        gt=0,
        max_digits=MONEY_PRECISION,
        decimal_places=MONEY_SCALE,
        description="Strictly positive amount as decimal string or integer (max 2 decimals).",
    )
    moneda: FixedExpenseCurrency = "ARS"
    vigente_desde: StrictCalendarDate | None = Field(
        default=None,
        description="Effective start date YYYY-MM-DD (defaults to today ART when omitted).",
    )
    vigente_hasta: StrictCalendarDate | None = Field(
        default=None,
        description="Optional inclusive end date YYYY-MM-DD (null means currently active).",
    )


class FixedExpenseVersionCreateRequest(BaseModel):
    """Payload for `POST /api/v1/fixed-expenses/{id_gasto_fijo}/versions` (atomic SCD2 change)."""

    monto: StrictMoneyDecimal = Field(
        gt=0,
        max_digits=MONEY_PRECISION,
        decimal_places=MONEY_SCALE,
        description="New strictly positive amount as decimal string or integer (max 2 decimals).",
    )
    vigente_desde: StrictCalendarDate | None = Field(
        default=None,
        description=(
            "Start date YYYY-MM-DD for the new version (defaults to today ART; must be strictly "
            "after the active version's vigente_desde)."
        ),
    )
    moneda: FixedExpenseCurrency | None = Field(
        default=None,
        description="Optional currency override (inherits active version's currency if omitted).",
    )
    categoria_id: int | None = Field(
        default=None,
        ge=1,
        description="Optional category override (inherits active version's category if omitted).",
    )
    medio_pago_id: int | None = Field(
        default=None,
        ge=1,
        description=(
            "Optional payment method override (inherits active version's payment method if "
            "omitted; send null explicitly to clear)."
        ),
    )


class FixedExpenseUpdateRequest(BaseModel):
    """Partial update payload for `PATCH /api/v1/fixed-expenses/{id_gasto_fijo}`."""

    concepto: str | None = Field(default=None, min_length=1, max_length=CONCEPT_MAX_LENGTH)
    categoria_id: int | None = Field(default=None, ge=1)
    medio_pago_id: int | None = Field(default=None, ge=1)
    monto: StrictMoneyDecimal | None = Field(
        default=None,
        gt=0,
        max_digits=MONEY_PRECISION,
        decimal_places=MONEY_SCALE,
    )
    moneda: FixedExpenseCurrency | None = None
    vigente_desde: StrictCalendarDate | None = None
    vigente_hasta: StrictCalendarDate | None = None


class FixedExpenseResponse(BaseModel):
    """Serialized fixed expense version returned by `/api/v1/fixed-expenses`."""

    model_config = ConfigDict(from_attributes=True)

    id_gasto_fijo: int
    concepto: str
    categoria_id: int
    medio_pago_id: int | None
    monto: Decimal
    moneda: FixedExpenseCurrency
    vigente_desde: date
    vigente_hasta: date | None


class FixedExpenseVersionResultResponse(BaseModel):
    """Response returned after atomically closing an active version and opening its successor."""

    previous_version: FixedExpenseResponse
    current_version: FixedExpenseResponse
