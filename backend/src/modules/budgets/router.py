"""FastAPI router for monthly spending caps and category budgets (`/api/v1/budgets`)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response, status
from sqlalchemy.orm import Session

from core.clock import MAX_CALENDAR_YEAR, MIN_CALENDAR_YEAR
from core.db import get_db
from modules.budgets import service
from modules.budgets.schemas import (
    BudgetConfigListResponse,
    BudgetConfigResponse,
    BudgetUpsertRequest,
    CategoryBudgetConfigResponse,
    MonthlyBudgetStatusResponse,
)

MIN_FILTER_MONTH = 1
MAX_FILTER_MONTH = 12
MIN_CATEGORY_ID = 1

budgets_router = APIRouter(prefix="/budgets", tags=["budgets"])


@budgets_router.get(
    "",
    response_model=BudgetConfigListResponse,
    summary="List active global and per-category monthly budgets",
)
def list_budgets(db: Annotated[Session, Depends(get_db)]) -> BudgetConfigListResponse:
    return BudgetConfigListResponse.model_validate(service.list_budgets(db))


@budgets_router.put(
    "/global",
    response_model=BudgetConfigResponse,
    summary="Create or update the global monthly spending cap",
)
def upsert_global_budget(
    payload: BudgetUpsertRequest,
    db: Annotated[Session, Depends(get_db)],
) -> BudgetConfigResponse:
    return BudgetConfigResponse.model_validate(
        service.upsert_global_budget(db, monto=payload.monto, moneda=payload.moneda)
    )


@budgets_router.delete(
    "/global",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove the global monthly spending cap",
)
def delete_global_budget(db: Annotated[Session, Depends(get_db)]) -> Response:
    service.delete_global_budget(db)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@budgets_router.put(
    "/categories/{categoria_id}",
    response_model=CategoryBudgetConfigResponse,
    summary="Create or update the monthly spending cap for an active category",
)
def upsert_category_budget(
    categoria_id: Annotated[int, Path(ge=MIN_CATEGORY_ID)],
    payload: BudgetUpsertRequest,
    db: Annotated[Session, Depends(get_db)],
) -> CategoryBudgetConfigResponse:
    return CategoryBudgetConfigResponse.model_validate(
        service.upsert_category_budget(
            db,
            categoria_id=categoria_id,
            monto=payload.monto,
            moneda=payload.moneda,
        )
    )


@budgets_router.delete(
    "/categories/{categoria_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove the monthly spending cap for a category",
)
def delete_category_budget(
    categoria_id: Annotated[int, Path(ge=MIN_CATEGORY_ID)],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    service.delete_category_budget(db, categoria_id=categoria_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@budgets_router.get(
    "/status",
    response_model=MonthlyBudgetStatusResponse,
    summary="Evaluate monthly spending caps, alert thresholds, and month-end projections",
)
def get_monthly_budget_status(
    db: Annotated[Session, Depends(get_db)],
    year: Annotated[int | None, Query(ge=MIN_CALENDAR_YEAR, le=MAX_CALENDAR_YEAR)] = None,
    month: Annotated[int | None, Query(ge=MIN_FILTER_MONTH, le=MAX_FILTER_MONTH)] = None,
) -> MonthlyBudgetStatusResponse:
    return MonthlyBudgetStatusResponse.model_validate(
        service.get_monthly_budget_status(db, year=year, month=month)
    )
