"""User configuration endpoints (preferences persisted in ``negocio.configuracion``)."""

from fastapi import APIRouter

from api.dependencies import DbSession
from domain.schemas import BudgetRule, ReferenceRateSetting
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


@router.get(
    "/reference-rate",
    response_model=ReferenceRateSetting,
    summary="Consultar cotización de referencia",
    description="Devuelve la variante de dólar elegida para valuar el ahorro (MEP por defecto).",
)
def get_reference_rate(session: DbSession) -> ReferenceRateSetting:
    """Return the configured USD reference rate variant."""
    return ReferenceRateSetting(reference_type=settings_service.get_reference_rate_type(session))


@router.put(
    "/reference-rate",
    response_model=ReferenceRateSetting,
    summary="Cambiar cotización de referencia",
    description="Actualiza en `negocio.configuracion` la variante de dólar de referencia.",
)
def update_reference_rate(
    payload: ReferenceRateSetting,
    session: DbSession,
) -> ReferenceRateSetting:
    """Persist a new USD reference rate variant."""
    saved = settings_service.update_reference_rate_type(session, payload.reference_type)
    return ReferenceRateSetting(reference_type=saved)
