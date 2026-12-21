"""FastAPI router for recurring fixed expenses (`/api/v1/fixed-expenses`)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response, status
from sqlalchemy.orm import Session

from core.clock import MAX_CALENDAR_YEAR, MIN_CALENDAR_YEAR
from core.db import get_db
from core.errors import UNSET
from modules.fixed_expenses import service
from modules.fixed_expenses.schemas import (
    FixedExpenseCreateRequest,
    FixedExpenseResponse,
    FixedExpenseUpdateRequest,
    FixedExpenseVersionCreateRequest,
    FixedExpenseVersionResultResponse,
)

MIN_FILTER_MONTH = 1
MAX_FILTER_MONTH = 12

fixed_expenses_router = APIRouter(prefix="/fixed-expenses", tags=["fixed-expenses"])


@fixed_expenses_router.get(
    "",
    response_model=list[FixedExpenseResponse],
    summary="List fixed expenses for a month (default ART month) or full SCD2 history",
)
def list_fixed_expenses(
    db: Annotated[Session, Depends(get_db)],
    year: Annotated[int | None, Query(ge=MIN_CALENDAR_YEAR, le=MAX_CALENDAR_YEAR)] = None,
    month: Annotated[int | None, Query(ge=MIN_FILTER_MONTH, le=MAX_FILTER_MONTH)] = None,
    categoria_id: Annotated[int | None, Query(ge=1)] = None,
    medio_pago_id: Annotated[int | None, Query(ge=1)] = None,
    sin_medio_pago: Annotated[
        bool,
        Query(description="Return only fixed expenses without an assigned payment method."),
    ] = False,
    include_history: Annotated[bool, Query()] = False,
) -> list[FixedExpenseResponse]:
    items = service.list_fixed_expenses(
        db,
        year=year,
        month=month,
        categoria_id=categoria_id,
        medio_pago_id=medio_pago_id,
        sin_medio_pago=sin_medio_pago,
        include_history=include_history,
    )
    return [FixedExpenseResponse.model_validate(item) for item in items]


@fixed_expenses_router.post(
    "",
    response_model=FixedExpenseResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new fixed expense version",
)
def create_fixed_expense(
    payload: FixedExpenseCreateRequest,
    db: Annotated[Session, Depends(get_db)],
) -> FixedExpenseResponse:
    fixed_expense = service.create_fixed_expense(
        db,
        concepto=payload.concepto,
        categoria_id=payload.categoria_id,
        medio_pago_id=payload.medio_pago_id,
        monto=payload.monto,
        moneda=payload.moneda,
        vigente_desde=payload.vigente_desde,
        vigente_hasta=payload.vigente_hasta,
    )
    return FixedExpenseResponse.model_validate(fixed_expense)


@fixed_expenses_router.post(
    "/{id_gasto_fijo}/versions",
    response_model=FixedExpenseVersionResultResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Atomically close an active fixed expense and open a new SCD2 version",
)
def create_fixed_expense_version(
    id_gasto_fijo: Annotated[int, Path(ge=1)],
    payload: FixedExpenseVersionCreateRequest,
    db: Annotated[Session, Depends(get_db)],
) -> FixedExpenseVersionResultResponse:
    provided = payload.model_fields_set
    previous_version, current_version = service.update_fixed_expense_amount(
        db,
        fixed_expense_id=id_gasto_fijo,
        monto=payload.monto,
        vigente_desde=payload.vigente_desde,
        moneda=payload.moneda,
        categoria_id=payload.categoria_id,
        medio_pago_id=payload.medio_pago_id if "medio_pago_id" in provided else UNSET,
    )
    return FixedExpenseVersionResultResponse(
        previous_version=FixedExpenseResponse.model_validate(previous_version),
        current_version=FixedExpenseResponse.model_validate(current_version),
    )


@fixed_expenses_router.patch(
    "/{id_gasto_fijo}",
    response_model=FixedExpenseResponse,
    summary="Partially update or close a specific fixed expense version",
)
def update_fixed_expense(
    id_gasto_fijo: Annotated[int, Path(ge=1)],
    payload: FixedExpenseUpdateRequest,
    db: Annotated[Session, Depends(get_db)],
) -> FixedExpenseResponse:
    provided = payload.model_fields_set
    fixed_expense = service.update_fixed_expense(
        db,
        fixed_expense_id=id_gasto_fijo,
        concepto=payload.concepto if "concepto" in provided else UNSET,
        categoria_id=payload.categoria_id if "categoria_id" in provided else UNSET,
        medio_pago_id=payload.medio_pago_id if "medio_pago_id" in provided else UNSET,
        monto=payload.monto if "monto" in provided else UNSET,
        moneda=payload.moneda if "moneda" in provided else UNSET,
        vigente_desde=payload.vigente_desde if "vigente_desde" in provided else UNSET,
        vigente_hasta=payload.vigente_hasta if "vigente_hasta" in provided else UNSET,
    )
    return FixedExpenseResponse.model_validate(fixed_expense)


@fixed_expenses_router.delete(
    "/{id_gasto_fijo}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a fixed expense version",
)
def delete_fixed_expense(
    id_gasto_fijo: Annotated[int, Path(ge=1)],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    service.delete_fixed_expense(db, fixed_expense_id=id_gasto_fijo)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
