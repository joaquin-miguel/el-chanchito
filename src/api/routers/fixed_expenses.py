"""Endpoints to manage recurring fixed expenses and subscriptions (SCD Type 2)."""

from fastapi import APIRouter, status

from api.dependencies import DbSession
from domain.schemas import (
    FixedExpenseClose,
    FixedExpenseCreate,
    FixedExpenseRead,
    FixedExpenseUpdateAmount,
)
from services import fixed_expenses as fixed_service

router = APIRouter(prefix="/expenses/fixed", tags=["Gastos fijos"])

NOT_FOUND_RESPONSE: dict[int | str, dict[str, object]] = {
    status.HTTP_404_NOT_FOUND: {
        "description": "Gasto fijo o categoría no encontrados.",
    }
}


@router.get(
    "",
    response_model=list[FixedExpenseRead],
    summary="Listar gastos fijos vigentes",
    description=(
        "Devuelve las suscripciones y gastos fijos activos hoy (sin fecha de fin o con "
        "vigencia posterior o igual al día de hoy)."
    ),
)
def get_active_fixed_expenses(session: DbSession) -> list[FixedExpenseRead]:
    """List currently active fixed expenses."""
    return fixed_service.list_active_fixed_expenses(session)


@router.post(
    "",
    response_model=FixedExpenseRead,
    status_code=status.HTTP_201_CREATED,
    summary="Crear gasto fijo",
    description=(
        "Registra un gasto fijo o suscripción. Si no indicás fecha de fin, queda vigente "
        "indefinidamente hasta que lo actualices o lo des de baja."
    ),
    responses=NOT_FOUND_RESPONSE,
)
def create_fixed_expense(
    payload: FixedExpenseCreate,
    session: DbSession,
) -> FixedExpenseRead:
    """Create a fixed expense validity row."""
    return fixed_service.register_fixed_expense(session, payload)


@router.put(
    "/{fixed_expense_id}/amount",
    response_model=FixedExpenseRead,
    summary="Actualizar precio de un gasto fijo (SCD2)",
    description=(
        "Cierra la vigencia anterior el día previo a la fecha indicada y crea una fila nueva "
        "con el nuevo monto, sin alterar el historial de meses pasados."
    ),
    responses=NOT_FOUND_RESPONSE,
)
def update_fixed_expense_amount(
    fixed_expense_id: int,
    payload: FixedExpenseUpdateAmount,
    session: DbSession,
) -> FixedExpenseRead:
    """Version a fixed expense price change."""
    return fixed_service.update_fixed_expense_amount(session, fixed_expense_id, payload)


@router.patch(
    "/{fixed_expense_id}/close",
    response_model=FixedExpenseRead,
    summary="Dar de baja un gasto fijo",
    description="Cierra la vigencia del gasto fijo en la fecha indicada (conserva el historial).",
    responses=NOT_FOUND_RESPONSE,
)
def close_fixed_expense(
    fixed_expense_id: int,
    payload: FixedExpenseClose,
    session: DbSession,
) -> FixedExpenseRead:
    """Close an active fixed expense."""
    return fixed_service.close_fixed_expense(session, fixed_expense_id, payload)
