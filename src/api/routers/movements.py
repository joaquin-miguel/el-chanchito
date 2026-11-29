"""Endpoints to register, list and delete financial movements."""

from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from api.dependencies import DbSession, parse_month_query
from domain.schemas import (
    IncomeCreate,
    IncomeRead,
    InstallmentPurchaseCreate,
    InstallmentPurchaseRead,
    MovementItem,
    VariableExpenseCreate,
    VariableExpenseRead,
)
from services import movements as movement_service

router = APIRouter(tags=["Movimientos"])

CATEGORY_NOT_FOUND_RESPONSE: dict[int | str, dict[str, object]] = {
    status.HTTP_404_NOT_FOUND: {
        "description": "La categoría indicada no existe en el catálogo.",
    }
}
MOVEMENT_NOT_FOUND_RESPONSE: dict[int | str, dict[str, object]] = {
    status.HTTP_404_NOT_FOUND: {
        "description": "El movimiento indicado no existe.",
    }
}


@router.get(
    "/movements",
    response_model=list[MovementItem],
    summary="Listar últimos movimientos del mes",
    description=(
        "Devuelve gastos variables, ingresos y compras en cuotas del mes seleccionado, "
        "ordenados del más reciente al más antiguo."
    ),
)
def get_movements(
    session: DbSession,
    month: Annotated[
        str | None,
        Query(
            description="Mes a consultar (AAAA-MM o AAAA-MM-DD). Opcional: por defecto mes actual.",
            examples=["2026-11"],
        ),
    ] = None,
    limit: Annotated[
        int,
        Query(ge=1, le=200, description="Cantidad máxima de movimientos a devolver."),
    ] = 20,
) -> list[MovementItem]:
    """List punctual movements for ``month``."""
    return movement_service.list_movements_for_month(
        session, month=parse_month_query(month), limit=limit
    )


@router.post(
    "/expenses/variable",
    response_model=VariableExpenseRead,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar gasto variable",
    description=(
        "Registra un gasto diario. Solo monto y categoría son obligatorios; "
        "la fecha toma el día de hoy (hora de Buenos Aires) y el concepto es opcional."
    ),
    responses=CATEGORY_NOT_FOUND_RESPONSE,
)
def create_variable_expense(
    payload: VariableExpenseCreate,
    session: DbSession,
) -> VariableExpenseRead:
    """Create a variable expense through the service layer."""
    return movement_service.register_variable_expense(session, payload)


@router.delete(
    "/expenses/variable/{expense_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Eliminar gasto variable",
    description="Elimina definitivamente un gasto variable por id.",
    responses=MOVEMENT_NOT_FOUND_RESPONSE,
)
def remove_variable_expense(expense_id: int, session: DbSession) -> Response:
    """Delete a variable expense."""
    movement_service.delete_variable_expense(session, expense_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/incomes",
    response_model=IncomeRead,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar ingreso",
    description="Registra un ingreso (sueldo, bono u otro) en ARS o USD.",
)
def create_income(
    payload: IncomeCreate,
    session: DbSession,
) -> IncomeRead:
    """Create an income movement through the service layer."""
    return movement_service.register_income(session, payload)


@router.delete(
    "/incomes/{income_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Eliminar ingreso",
    description="Elimina definitivamente un ingreso por id.",
    responses=MOVEMENT_NOT_FOUND_RESPONSE,
)
def remove_income(income_id: int, session: DbSession) -> Response:
    """Delete an income movement."""
    movement_service.delete_income(session, income_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/installments",
    response_model=InstallmentPurchaseRead,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar compra en cuotas",
    description=(
        "Registra una compra en cuotas sin interés, con recargo porcentual total "
        "o con monto real por cuota. El cronograma y el número de cuota se calculan "
        "automáticamente."
    ),
    responses=CATEGORY_NOT_FOUND_RESPONSE,
)
def create_installment_purchase(
    payload: InstallmentPurchaseCreate,
    session: DbSession,
) -> InstallmentPurchaseRead:
    """Create an installment purchase through the service layer."""
    return movement_service.register_installment_purchase(session, payload)


@router.delete(
    "/installments/{purchase_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Eliminar compra en cuotas",
    description="Elimina definitivamente una compra en cuotas completa (todas sus cuotas).",
    responses=MOVEMENT_NOT_FOUND_RESPONSE,
)
def remove_installment_purchase(purchase_id: int, session: DbSession) -> Response:
    """Delete an installment purchase."""
    movement_service.delete_installment_purchase(session, purchase_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
