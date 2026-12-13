"""FastAPI router for real-time SQL analytics (`/api/v1/analytics/*`)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from core.clock import MAX_CALENDAR_YEAR, MIN_CALENDAR_YEAR
from core.db import get_db
from modules.analytics import service
from modules.analytics.schemas import (
    CategoryBreakdownResponse,
    CommittedInstallmentsResponse,
    MonthlyEvolutionResponse,
    MonthlySummaryResponse,
)
from modules.analytics.service import (
    DEFAULT_COMMITTED_MONTHS,
    DEFAULT_EVOLUTION_MONTHS,
    MAX_COMMITTED_MONTHS,
    MAX_EVOLUTION_MONTHS,
    MIN_COMMITTED_MONTHS,
    MIN_EVOLUTION_MONTHS,
)

MIN_FILTER_MONTH = 1
MAX_FILTER_MONTH = 12

analytics_router = APIRouter(prefix="/analytics", tags=["analytics"])


@analytics_router.get(
    "/summary",
    response_model=MonthlySummaryResponse,
    summary="Live monthly summary (incomes, fixed/variable expenses, installments, and surplus)",
)
def get_monthly_summary(
    db: Annotated[Session, Depends(get_db)],
    year: Annotated[int | None, Query(ge=MIN_CALENDAR_YEAR, le=MAX_CALENDAR_YEAR)] = None,
    month: Annotated[int | None, Query(ge=MIN_FILTER_MONTH, le=MAX_FILTER_MONTH)] = None,
) -> MonthlySummaryResponse:
    return MonthlySummaryResponse.model_validate(
        service.get_monthly_summary(db, year=year, month=month)
    )


@analytics_router.get(
    "/evolution",
    response_model=MonthlyEvolutionResponse,
    summary="Contiguous monthly ARS/USD savings evolution series",
)
def get_monthly_evolution(
    db: Annotated[Session, Depends(get_db)],
    months: Annotated[
        int,
        Query(ge=MIN_EVOLUTION_MONTHS, le=MAX_EVOLUTION_MONTHS),
    ] = DEFAULT_EVOLUTION_MONTHS,
    year: Annotated[int | None, Query(ge=MIN_CALENDAR_YEAR, le=MAX_CALENDAR_YEAR)] = None,
    month: Annotated[int | None, Query(ge=MIN_FILTER_MONTH, le=MAX_FILTER_MONTH)] = None,
) -> MonthlyEvolutionResponse:
    return MonthlyEvolutionResponse.model_validate(
        service.get_monthly_evolution(db, months=months, year=year, month=month)
    )


@analytics_router.get(
    "/categories",
    response_model=CategoryBreakdownResponse,
    summary="Expenses grouped by category for a month (default ART) or year",
)
def get_category_breakdown(
    db: Annotated[Session, Depends(get_db)],
    year: Annotated[int | None, Query(ge=MIN_CALENDAR_YEAR, le=MAX_CALENDAR_YEAR)] = None,
    month: Annotated[int | None, Query(ge=MIN_FILTER_MONTH, le=MAX_FILTER_MONTH)] = None,
) -> CategoryBreakdownResponse:
    return CategoryBreakdownResponse.model_validate(
        service.get_category_breakdown(db, year=year, month=month)
    )


@analytics_router.get(
    "/committed-installments",
    response_model=CommittedInstallmentsResponse,
    summary="Projected future monthly installment commitments",
)
def get_committed_installments(
    db: Annotated[Session, Depends(get_db)],
    year: Annotated[int | None, Query(ge=MIN_CALENDAR_YEAR, le=MAX_CALENDAR_YEAR)] = None,
    month: Annotated[int | None, Query(ge=MIN_FILTER_MONTH, le=MAX_FILTER_MONTH)] = None,
    months: Annotated[
        int,
        Query(ge=MIN_COMMITTED_MONTHS, le=MAX_COMMITTED_MONTHS),
    ] = DEFAULT_COMMITTED_MONTHS,
    categoria_id: Annotated[int | None, Query(ge=1)] = None,
) -> CommittedInstallmentsResponse:
    return CommittedInstallmentsResponse.model_validate(
        service.get_committed_installments(
            db,
            year=year,
            month=month,
            months=months,
            categoria_id=categoria_id,
        )
    )
