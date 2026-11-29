"""Live monthly summary endpoint."""

from typing import Annotated

from fastapi import APIRouter, Query

from api.dependencies import DbSession, parse_month_query
from domain.schemas import MonthlySummary
from services import summary as summary_service

router = APIRouter(prefix="/summary", tags=["Resumen"])


@router.get(
    "",
    response_model=MonthlySummary,
    summary="Consultar resumen del mes",
    description=(
        "Devuelve en vivo los ingresos (ARS y USD por separado), gastos fijos vigentes, "
        "gastos variables, cuotas del mes con su detalle y el sobrante en ARS. "
        "Si no se indica mes, consulta el mes actual."
    ),
)
def get_monthly_summary(
    session: DbSession,
    month: Annotated[
        str | None,
        Query(
            description="Mes a consultar (AAAA-MM o AAAA-MM-DD). Opcional: por defecto mes actual.",
            examples=["2026-11"],
        ),
    ] = None,
) -> MonthlySummary:
    """Return the live financial summary for ``month``."""
    return summary_service.get_monthly_summary(session, month=parse_month_query(month))
