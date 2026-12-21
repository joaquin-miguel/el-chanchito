"""Pydantic v2 HTTP request/response schemas for incomes and variable expenses."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from core.clock import StrictCalendarDate
from core.money import MONEY_PRECISION, MONEY_SCALE, StrictMoneyDecimal
from modules.movements.models import (
    CONCEPT_MAX_LENGTH,
    IncomeType,
    MovementCurrency,
)


class IncomeCreateRequest(BaseModel):
    """Payload submitted to `POST /api/v1/movements/incomes`."""

    fecha: StrictCalendarDate | None = Field(
        default=None,
        description="Calendar date YYYY-MM-DD (defaults to today ART when omitted).",
    )
    concepto: str = Field(min_length=1, max_length=CONCEPT_MAX_LENGTH)
    tipo: IncomeType
    monto: StrictMoneyDecimal = Field(
        gt=0,
        max_digits=MONEY_PRECISION,
        decimal_places=MONEY_SCALE,
        description="Strictly positive amount as decimal string or integer (max 2 decimals).",
    )
    moneda: MovementCurrency = "ARS"


class IncomeUpdateRequest(BaseModel):
    """Partial update payload submitted to `PATCH /api/v1/movements/incomes/{id_ingreso}`."""

    fecha: StrictCalendarDate | None = None
    concepto: str | None = Field(default=None, min_length=1, max_length=CONCEPT_MAX_LENGTH)
    tipo: IncomeType | None = None
    monto: StrictMoneyDecimal | None = Field(
        default=None,
        gt=0,
        max_digits=MONEY_PRECISION,
        decimal_places=MONEY_SCALE,
    )
    moneda: MovementCurrency | None = None


class IncomeResponse(BaseModel):
    """Serialized income returned by `/api/v1/movements/incomes`."""

    model_config = ConfigDict(from_attributes=True)

    id_ingreso: int
    fecha: date
    concepto: str
    tipo: IncomeType
    monto: Decimal
    moneda: MovementCurrency


class VariableExpenseCreateRequest(BaseModel):
    """Payload submitted to `POST /api/v1/movements/expenses`."""

    fecha: StrictCalendarDate | None = Field(
        default=None,
        description="Calendar date YYYY-MM-DD (defaults to today ART when omitted).",
    )
    concepto: str | None = Field(default=None, max_length=CONCEPT_MAX_LENGTH)
    categoria_id: int = Field(ge=1)
    medio_pago_id: int | None = Field(default=None, ge=1)
    monto: StrictMoneyDecimal = Field(
        gt=0,
        max_digits=MONEY_PRECISION,
        decimal_places=MONEY_SCALE,
        description="Strictly positive amount as decimal string or integer (max 2 decimals).",
    )


class VariableExpenseUpdateRequest(BaseModel):
    """Partial update payload for `PATCH /api/v1/movements/expenses/{id_gasto_variable}`."""

    fecha: StrictCalendarDate | None = None
    concepto: str | None = Field(default=None, max_length=CONCEPT_MAX_LENGTH)
    categoria_id: int | None = Field(default=None, ge=1)
    medio_pago_id: int | None = Field(default=None, ge=1)
    monto: StrictMoneyDecimal | None = Field(
        default=None,
        gt=0,
        max_digits=MONEY_PRECISION,
        decimal_places=MONEY_SCALE,
    )


class VariableExpenseResponse(BaseModel):
    """Serialized variable expense returned by `/api/v1/movements/expenses`."""

    model_config = ConfigDict(from_attributes=True)

    id_gasto_variable: int
    fecha: date
    concepto: str | None
    categoria_id: int
    medio_pago_id: int | None
    monto: Decimal
