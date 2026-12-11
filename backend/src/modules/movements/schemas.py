"""Pydantic v2 HTTP request/response schemas for incomes and variable expenses."""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field

from modules.movements.models import (
    CONCEPT_MAX_LENGTH,
    MONEY_PRECISION,
    MONEY_SCALE,
    IncomeType,
    MovementCurrency,
)

ISO_DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _parse_strict_calendar_date(value: object) -> object:
    """Accept only `YYYY-MM-DD` strings or pure `date` objects (rejecting UTC/naive datetimes)."""
    if value is None:
        return None
    # `datetime` is a subclass of `date` in Python; reject it so timezones are never stripped.
    if isinstance(value, datetime):
        raise ValueError("Provide a calendar date (YYYY-MM-DD), not a datetime.")
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        cleaned = value.strip()
        if not ISO_DATE_PATTERN.fullmatch(cleaned):
            raise ValueError("Date must follow exact YYYY-MM-DD format without time or timezone.")
        return date.fromisoformat(cleaned)
    raise ValueError("Date must follow exact YYYY-MM-DD format.")


StrictCalendarDate = Annotated[date, BeforeValidator(_parse_strict_calendar_date)]


class IncomeCreateRequest(BaseModel):
    """Payload submitted to `POST /api/v1/movements/incomes`."""

    fecha: StrictCalendarDate | None = Field(
        default=None,
        description="Calendar date YYYY-MM-DD (defaults to today ART when omitted).",
    )
    concepto: str = Field(min_length=1, max_length=CONCEPT_MAX_LENGTH)
    tipo: IncomeType
    monto: Decimal = Field(
        gt=0,
        max_digits=MONEY_PRECISION,
        decimal_places=MONEY_SCALE,
        description="Strictly positive amount with at most 2 decimal places.",
    )
    moneda: MovementCurrency = "ARS"


class IncomeUpdateRequest(BaseModel):
    """Partial update payload submitted to `PATCH /api/v1/movements/incomes/{id_ingreso}`."""

    fecha: StrictCalendarDate | None = None
    concepto: str | None = Field(default=None, min_length=1, max_length=CONCEPT_MAX_LENGTH)
    tipo: IncomeType | None = None
    monto: Decimal | None = Field(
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
    monto: Decimal = Field(
        gt=0,
        max_digits=MONEY_PRECISION,
        decimal_places=MONEY_SCALE,
        description="Strictly positive amount with at most 2 decimal places.",
    )


class VariableExpenseUpdateRequest(BaseModel):
    """Partial update payload for `PATCH /api/v1/movements/expenses/{id_gasto_variable}`."""

    fecha: StrictCalendarDate | None = None
    concepto: str | None = Field(default=None, max_length=CONCEPT_MAX_LENGTH)
    categoria_id: int | None = Field(default=None, ge=1)
    monto: Decimal | None = Field(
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
    monto: Decimal
