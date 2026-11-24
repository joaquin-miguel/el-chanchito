"""Live monthly summary endpoint."""

import re
from datetime import date
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status

from api.dependencies import DbSession
from domain.schemas import MonthlySummary
from services import summary as summary_service

router = APIRouter(prefix="/summary", tags=["Resumen"])

_YEAR_MONTH_PATTERN = re.compile(r"^\d{4}-\d{2}$")


def _parse_month(raw: str | None) -> date | None:
    """Parse ``YYYY-MM`` or ``YYYY-MM-DD`` query input into a calendar ``date``."""
    if raw is None:
        return None
    normalized = f"{raw}-01" if _YEAR_MONTH_PATTERN.match(raw) else raw
    try:
        return date.fromisoformat(normalized)
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="El parámetro 'month' debe tener formato AAAA-MM (ej. 2026-11) o AAAA-MM-DD.",
        ) from error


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
    return summary_service.get_monthly_summary(session, month=_parse_month(month))
