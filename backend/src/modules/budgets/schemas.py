"""Pydantic v2 HTTP request/response schemas for budgets (`/api/v1/budgets`)."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from core.money import (
    MONEY_PRECISION,
    MONEY_SCALE,
    CurrencyCode,
    DollarRateType,
    StrictMoneyDecimal,
)
from modules.budgets.domain import BudgetAlertStatus
from modules.budgets.models import DEFAULT_BUDGET_CURRENCY


class BudgetUpsertRequest(BaseModel):
    """Payload submitted to `PUT /api/v1/budgets/global` or `/categories/{categoria_id}`."""

    monto: StrictMoneyDecimal = Field(
        gt=0,
        max_digits=MONEY_PRECISION,
        decimal_places=MONEY_SCALE,
        description="Strictly positive monthly cap as decimal string or integer (max 2 decimals).",
    )
    moneda: CurrencyCode = Field(
        default=DEFAULT_BUDGET_CURRENCY,
        description="Currency of the spending cap (`ARS` by default, or `USD`).",
    )


class BudgetConfigResponse(BaseModel):
    """Persisted global monthly spending cap configuration."""

    model_config = ConfigDict(from_attributes=True)

    id_presupuesto: int
    monto: Decimal
    moneda: CurrencyCode
    updated_at: datetime


class CategoryBudgetConfigResponse(BaseModel):
    """Persisted monthly spending cap configuration for a single expense category."""

    model_config = ConfigDict(from_attributes=True)

    id_presupuesto: int
    categoria_id: int
    categoria_nombre: str
    categoria_activa: bool
    monto: Decimal
    moneda: CurrencyCode
    updated_at: datetime


class BudgetConfigListResponse(BaseModel):
    """Complete active budget configuration (optional global cap + per-category caps)."""

    model_config = ConfigDict(from_attributes=True)

    global_budget: BudgetConfigResponse | None
    category_budgets: list[CategoryBudgetConfigResponse]


class GlobalBudgetStatusResponse(BaseModel):
    """Live monthly progress, projection, and daily allowance for the global spending cap."""

    model_config = ConfigDict(from_attributes=True)

    id_presupuesto: int
    monto_tope: Decimal
    moneda: CurrencyCode
    tope_ars_eq: Decimal | None
    tope_usd_eq: Decimal | None
    gastado_ars: Decimal
    gastado_usd: Decimal
    gastado_ars_eq: Decimal | None
    comprometido_ars_eq: Decimal | None
    variables_ars: Decimal
    restante_ars_eq: Decimal | None
    porcentaje_usado: Decimal | None
    estado: BudgetAlertStatus
    proyeccion_cierre_ars_eq: Decimal | None
    proyeccion_porcentaje: Decimal | None
    proyeccion_excede_tope: bool | None
    margen_diario_ars_eq: Decimal | None


class CategoryBudgetStatusResponse(GlobalBudgetStatusResponse):
    """Live monthly progress and projection for one budgeted expense category."""

    categoria_id: int
    categoria_nombre: str
    categoria_activa: bool


class MonthlyBudgetStatusResponse(BaseModel):
    """Complete live budget status for a calendar month (global cap + budgeted categories)."""

    model_config = ConfigDict(from_attributes=True)

    mes: date
    es_mes_actual: bool
    dias_mes: int
    dias_transcurridos: int
    dias_restantes: int
    dolar_referencia: DollarRateType
    cotizacion_usd: Decimal | None
    global_status: GlobalBudgetStatusResponse | None
    categories: list[CategoryBudgetStatusResponse]
    suma_presupuestos_categorias_ars_eq: Decimal | None
