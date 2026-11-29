"""Exchange rates endpoint (DolarAPI with short TTL cache and PostgreSQL fallback)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from api.dependencies import DbSession
from core.config import get_settings
from domain.schemas import RatesSnapshot
from services import exchange_rates as rates_service
from services.dolarapi_client import DolarApiClient

router = APIRouter(prefix="/rates", tags=["Cotizaciones"])


def get_dolarapi_client() -> DolarApiClient:
    """Dependency returning the DolarAPI HTTP client (overridable in tests)."""
    return DolarApiClient(base_url=get_settings().dolarapi_base_url)


@router.get(
    "",
    response_model=RatesSnapshot,
    summary="Consultar cotizaciones actuales",
    description=(
        "Devuelve cotizaciones de USD (MEP, Blue, Oficial, CCL, Tarjeta, Cripto) y "
        "monedas regionales (EUR, BRL, CLP, UYU) usando caché de 5 min, foto diaria en "
        "`negocio.cotizaciones` y fallback automático a la última foto si DolarAPI falla."
    ),
    responses={503: {"description": "DolarAPI no respondió y no existe histórico guardado."}},
)
def get_rates(
    session: DbSession,
    dolarapi_client: Annotated[DolarApiClient, Depends(get_dolarapi_client)],
    refresh: Annotated[
        bool,
        Query(description="Si es true, omite el caché en memoria y consulta DolarAPI ahora."),
    ] = False,
) -> RatesSnapshot:
    """Return live or fallback exchange rates."""
    return rates_service.get_rates_snapshot(session, client=dolarapi_client, force_refresh=refresh)
