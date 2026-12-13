"""Pydantic v2 HTTP response schemas for analytics (`/api/v1/analytics/*`)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from core.money import DollarRateType


class MonthlySummaryResponse(BaseModel):
    """Live cashflow summary for a single calendar month."""

    model_config = ConfigDict(from_attributes=True)

    mes: date
    dolar_referencia: DollarRateType
    cotizacion_usd: Decimal | None
    ingresos_ars: Decimal
    ingresos_usd: Decimal
    gastos_fijos_ars: Decimal
    gastos_fijos_usd: Decimal
    gastos_variables_ars: Decimal
    cuotas_ars: Decimal
    cuotas_usd: Decimal
    total_egresos_ars: Decimal
    total_egresos_usd: Decimal
    sobrante_ars: Decimal
    sobrante_usd: Decimal
    total_ingresos_ars_eq: Decimal | None
    total_egresos_ars_eq: Decimal | None
    sobrante_ars_eq: Decimal | None
    sobrante_usd_eq: Decimal | None


class MonthlyEvolutionPointResponse(BaseModel):
    """Single monthly point in the ARS/USD savings evolution series."""

    model_config = ConfigDict(from_attributes=True)

    mes: date
    ingresos_ars: Decimal
    ingresos_usd: Decimal
    egresos_ars: Decimal
    egresos_usd: Decimal
    ahorro_ars: Decimal
    ahorro_usd: Decimal
    cotizacion_usd: Decimal | None
    ahorro_ars_eq: Decimal | None
    ahorro_usd_eq: Decimal | None


class MonthlyEvolutionResponse(BaseModel):
    """Contiguous monthly ARS/USD savings evolution series."""

    model_config = ConfigDict(from_attributes=True)

    start_month: date
    end_month: date
    months: int
    dolar_referencia: DollarRateType
    items: list[MonthlyEvolutionPointResponse]


class CategoryExpenseItemResponse(BaseModel):
    """Expense totals and share percentage for one category."""

    model_config = ConfigDict(from_attributes=True)

    categoria_id: int
    categoria_nombre: str
    gastos_variables_ars: Decimal
    gastos_fijos_ars: Decimal
    gastos_fijos_usd: Decimal
    cuotas_ars: Decimal
    cuotas_usd: Decimal
    total_ars: Decimal
    total_usd: Decimal
    total_ars_eq: Decimal | None
    porcentaje: Decimal


class CategoryBreakdownResponse(BaseModel):
    """Expenses grouped by category for a month or year range."""

    model_config = ConfigDict(from_attributes=True)

    start_month: date
    end_month: date
    dolar_referencia: DollarRateType
    cotizacion_usd: Decimal | None
    total_ars: Decimal
    total_usd: Decimal
    total_ars_eq: Decimal | None
    items: list[CategoryExpenseItemResponse]


class CommittedInstallmentMonthResponse(BaseModel):
    """Monthly committed installment totals in ARS, USD, and consolidated ARS."""

    model_config = ConfigDict(from_attributes=True)

    mes: date
    total_ars: Decimal
    total_usd: Decimal
    total_ars_eq: Decimal | None
    cantidad_cuotas: int


class CommittedInstallmentsResponse(BaseModel):
    """Projected future monthly installment commitments across a calendar horizon."""

    model_config = ConfigDict(from_attributes=True)

    start_month: date
    months: int
    dolar_referencia: DollarRateType
    cotizacion_usd: Decimal | None
    total_ars: Decimal
    total_usd: Decimal
    total_ars_eq: Decimal | None
    items: list[CommittedInstallmentMonthResponse]
