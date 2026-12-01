"""Analytics endpoints reading precalculated dbt marts from ``analytics.*``."""

from typing import Annotated

from fastapi import APIRouter, Query

from api.dependencies import DbSession, parse_month_query
from domain.schemas import (
    CategoryExpenseRow,
    CommittedInstallmentRow,
    MonthlyExpenseHistoryRow,
    SavingsEvolutionRow,
)
from services import analytics as analytics_service

router = APIRouter(prefix="/analytics", tags=["Análisis (dbt)"])

ANALYTICS_NOT_READY_RESPONSE: dict[int | str, dict[str, object]] = {
    503: {
        "description": "Los marts de dbt todavía no fueron generados (`dbt build`).",
    }
}


@router.get(
    "/savings-evolution",
    response_model=list[SavingsEvolutionRow],
    summary="Evolución mensual de ahorro",
    description=(
        "Lee `analytics.mart_capacidad_ahorro` (construido por dbt) con ingresos, egresos "
        "y capacidad de ahorro mes a mes. Opcionalmente filtrable por año."
    ),
    responses=ANALYTICS_NOT_READY_RESPONSE,
)
def get_savings_evolution(
    session: DbSession,
    year: Annotated[
        int | None,
        Query(ge=2000, le=2100, description="Año a filtrar (opcional; sin filtro trae todos)."),
    ] = None,
) -> list[SavingsEvolutionRow]:
    """Return monthly savings evolution."""
    return analytics_service.get_savings_evolution(session, year=year)


@router.get(
    "/expenses-by-category",
    response_model=list[CategoryExpenseRow],
    summary="Gastos por categoría",
    description=(
        "Lee `analytics.mart_movimientos_mensuales` agrupando egresos por categoría, "
        "ordenados de mayor a menor. Filtrable por año y/o mes."
    ),
    responses=ANALYTICS_NOT_READY_RESPONSE,
)
def get_expenses_by_category(
    session: DbSession,
    year: Annotated[
        int | None,
        Query(ge=2000, le=2100, description="Año a filtrar (opcional)."),
    ] = None,
    month: Annotated[
        str | None,
        Query(description="Mes puntual a filtrar (AAAA-MM o AAAA-MM-DD, opcional)."),
    ] = None,
) -> list[CategoryExpenseRow]:
    """Return total expenses per category."""
    return analytics_service.get_expenses_by_category(
        session, year=year, month=parse_month_query(month)
    )


@router.get(
    "/committed-installments",
    response_model=list[CommittedInstallmentRow],
    summary="Cuotas comprometidas por mes",
    description=(
        "Lee `analytics.mart_cuotas_comprometidas` con la cantidad de cuotas y el monto "
        "total comprometido en tarjeta mes a mes."
    ),
    responses=ANALYTICS_NOT_READY_RESPONSE,
)
def get_committed_installments(session: DbSession) -> list[CommittedInstallmentRow]:
    """Return the committed installments schedule."""
    return analytics_service.get_committed_installments(session)


@router.get(
    "/monthly-expenses-history",
    response_model=list[MonthlyExpenseHistoryRow],
    summary="Evolución histórica de gasto mensual",
    description=(
        "Lee `analytics.mart_gasto_mensual_historico` combinando los meses registrados en la "
        "app con los totales históricos importados desde planillas, más promedio móvil 3M y MoM %."
    ),
    responses=ANALYTICS_NOT_READY_RESPONSE,
)
def get_monthly_expenses_history(
    session: DbSession,
    year: Annotated[
        int | None,
        Query(ge=2000, le=2100, description="Año a filtrar (opcional)."),
    ] = None,
    include_excel: Annotated[
        bool,
        Query(description="Si es false, devuelve únicamente meses registrados en la app."),
    ] = True,
) -> list[MonthlyExpenseHistoryRow]:
    """Return unified monthly expenses history."""
    return analytics_service.get_monthly_expenses_history(
        session, year=year, include_excel=include_excel
    )
