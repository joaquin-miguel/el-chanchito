"""FastAPI router for incomes and variable expenses (`/api/v1/movements/*`)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response, status
from sqlalchemy.orm import Session

from core.db import get_db
from core.errors import UNSET
from modules.movements import service
from modules.movements.models import MAX_MOVEMENT_YEAR, MIN_MOVEMENT_YEAR
from modules.movements.schemas import (
    IncomeCreateRequest,
    IncomeResponse,
    IncomeUpdateRequest,
    VariableExpenseCreateRequest,
    VariableExpenseResponse,
    VariableExpenseUpdateRequest,
)

MIN_FILTER_MONTH = 1
MAX_FILTER_MONTH = 12

movements_router = APIRouter(prefix="/movements", tags=["movements"])


@movements_router.get(
    "/incomes",
    response_model=list[IncomeResponse],
    summary="List incomes for a calendar month (defaults to the current ART month)",
)
def list_incomes(
    db: Annotated[Session, Depends(get_db)],
    year: Annotated[int | None, Query(ge=MIN_MOVEMENT_YEAR, le=MAX_MOVEMENT_YEAR)] = None,
    month: Annotated[int | None, Query(ge=MIN_FILTER_MONTH, le=MAX_FILTER_MONTH)] = None,
) -> list[IncomeResponse]:
    incomes = service.list_incomes(db, year=year, month=month)
    return [IncomeResponse.model_validate(income) for income in incomes]


@movements_router.post(
    "/incomes",
    response_model=IncomeResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new income movement",
)
def create_income(
    payload: IncomeCreateRequest,
    db: Annotated[Session, Depends(get_db)],
) -> IncomeResponse:
    income = service.create_income(
        db,
        fecha=payload.fecha,
        concepto=payload.concepto,
        tipo=payload.tipo,
        monto=payload.monto,
        moneda=payload.moneda,
    )
    return IncomeResponse.model_validate(income)


@movements_router.patch(
    "/incomes/{id_ingreso}",
    response_model=IncomeResponse,
    summary="Partially update an existing income movement",
)
def update_income(
    id_ingreso: Annotated[int, Path(ge=1)],
    payload: IncomeUpdateRequest,
    db: Annotated[Session, Depends(get_db)],
) -> IncomeResponse:
    provided = payload.model_fields_set
    income = service.update_income(
        db,
        income_id=id_ingreso,
        fecha=payload.fecha if "fecha" in provided else UNSET,
        concepto=payload.concepto if "concepto" in provided else UNSET,
        tipo=payload.tipo if "tipo" in provided else UNSET,
        monto=payload.monto if "monto" in provided else UNSET,
        moneda=payload.moneda if "moneda" in provided else UNSET,
    )
    return IncomeResponse.model_validate(income)


@movements_router.delete(
    "/incomes/{id_ingreso}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an income movement",
)
def delete_income(
    id_ingreso: Annotated[int, Path(ge=1)],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    service.delete_income(db, income_id=id_ingreso)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@movements_router.get(
    "/expenses",
    response_model=list[VariableExpenseResponse],
    summary="List variable expenses for a calendar month (defaults to the current ART month)",
)
def list_variable_expenses(
    db: Annotated[Session, Depends(get_db)],
    year: Annotated[int | None, Query(ge=MIN_MOVEMENT_YEAR, le=MAX_MOVEMENT_YEAR)] = None,
    month: Annotated[int | None, Query(ge=MIN_FILTER_MONTH, le=MAX_FILTER_MONTH)] = None,
    categoria_id: Annotated[int | None, Query(ge=1)] = None,
    medio_pago_id: Annotated[int | None, Query(ge=1)] = None,
    sin_medio_pago: Annotated[
        bool,
        Query(description="Return only expenses without an assigned payment method."),
    ] = False,
) -> list[VariableExpenseResponse]:
    expenses = service.list_variable_expenses(
        db,
        year=year,
        month=month,
        categoria_id=categoria_id,
        medio_pago_id=medio_pago_id,
        sin_medio_pago=sin_medio_pago,
    )
    return [VariableExpenseResponse.model_validate(expense) for expense in expenses]


@movements_router.post(
    "/expenses",
    response_model=VariableExpenseResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new variable expense (minimal input: monto + categoria_id)",
)
def create_variable_expense(
    payload: VariableExpenseCreateRequest,
    db: Annotated[Session, Depends(get_db)],
) -> VariableExpenseResponse:
    expense = service.create_variable_expense(
        db,
        fecha=payload.fecha,
        concepto=payload.concepto,
        categoria_id=payload.categoria_id,
        medio_pago_id=payload.medio_pago_id,
        monto=payload.monto,
    )
    return VariableExpenseResponse.model_validate(expense)


@movements_router.patch(
    "/expenses/{id_gasto_variable}",
    response_model=VariableExpenseResponse,
    summary="Partially update an existing variable expense",
)
def update_variable_expense(
    id_gasto_variable: Annotated[int, Path(ge=1)],
    payload: VariableExpenseUpdateRequest,
    db: Annotated[Session, Depends(get_db)],
) -> VariableExpenseResponse:
    provided = payload.model_fields_set
    expense = service.update_variable_expense(
        db,
        expense_id=id_gasto_variable,
        fecha=payload.fecha if "fecha" in provided else UNSET,
        concepto=payload.concepto if "concepto" in provided else UNSET,
        categoria_id=payload.categoria_id if "categoria_id" in provided else UNSET,
        medio_pago_id=payload.medio_pago_id if "medio_pago_id" in provided else UNSET,
        monto=payload.monto if "monto" in provided else UNSET,
    )
    return VariableExpenseResponse.model_validate(expense)


@movements_router.delete(
    "/expenses/{id_gasto_variable}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a variable expense",
)
def delete_variable_expense(
    id_gasto_variable: Annotated[int, Path(ge=1)],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    service.delete_variable_expense(db, expense_id=id_gasto_variable)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
