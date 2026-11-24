"""Endpoints to register financial movements (expenses, incomes, installments)."""

from fastapi import APIRouter, status

from api.dependencies import DbSession
from domain.schemas import (
    IncomeCreate,
    IncomeRead,
    InstallmentPurchaseCreate,
    InstallmentPurchaseRead,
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
