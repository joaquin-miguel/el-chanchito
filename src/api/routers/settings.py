"""User configuration endpoints (preferences persisted in ``negocio.configuracion``)."""

from fastapi import APIRouter

from api.dependencies import DbSession
from domain.schemas import BudgetRule
from services import settings as settings_service

router = APIRouter(prefix="/settings", tags=["Configuración"])


@router.get(
    "/budget-rule",
    response_model=BudgetRule,
    summary="Consultar regla de presupuesto",
    description=(
        "Devuelve los porcentajes configurados para Fijos + Cuotas, Variables y Ahorro "
        "(50 / 30 / 20 por defecto)."
    ),
)
def get_budget_rule(session: DbSession) -> BudgetRule:
    """Return the current budget allocation rule."""
    return settings_service.get_budget_rule(session)


@router.put(
    "/budget-rule",
    response_model=BudgetRule,
    summary="Actualizar regla de presupuesto",
    description=(
        "Guarda porcentajes personalizados para Fijos + Cuotas, Variables y Ahorro. "
        "Los tres valores enteros deben sumar exactamente 100 %."
    ),
)
def update_budget_rule(payload: BudgetRule, session: DbSession) -> BudgetRule:
    """Persist a new budget allocation rule."""
    return settings_service.update_budget_rule(session, payload)
