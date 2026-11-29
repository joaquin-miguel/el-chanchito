"""Endpoints for the Trips module (separate from personal monthly expenses)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from api.dependencies import DbSession
from api.routers.rates import get_dolarapi_client
from domain.schemas import (
    TripCreate,
    TripItemCreate,
    TripItemRead,
    TripItemStatusUpdate,
    TripRead,
    TripSummary,
)
from services import trips as trips_service
from services.dolarapi_client import DolarApiClient

router = APIRouter(prefix="/trips", tags=["Viajes"])


@router.get(
    "",
    response_model=list[TripRead],
    summary="Listar viajes",
    description="Devuelve todos los viajes ordenados por fecha de inicio descendente.",
)
def list_trips(session: DbSession) -> list[TripRead]:
    """List every persisted trip."""
    return trips_service.list_trips(session)


@router.post(
    "",
    response_model=TripRead,
    status_code=status.HTTP_201_CREATED,
    summary="Crear viaje",
    description="Crea un nuevo plan de viaje separado de los gastos personales mensuales.",
)
def create_trip(payload: TripCreate, session: DbSession) -> TripRead:
    """Create a new trip."""
    return trips_service.create_trip(session, payload)


@router.get(
    "/{trip_id}/summary",
    response_model=TripSummary,
    summary="Consultar resumen y plan de ahorro de un viaje",
    description=(
        "Convierte cada ítem a ARS usando el tipo de cambio manual o DolarAPI, "
        "agrupa por categoría y calcula el ahorro mensual necesario frente al sobrante actual."
    ),
)
def get_trip_summary(
    trip_id: int,
    session: DbSession,
    dolarapi_client: Annotated[DolarApiClient, Depends(get_dolarapi_client)],
) -> TripSummary:
    """Return full trip summary and savings plan."""
    return trips_service.get_trip_summary(session, trip_id, dolarapi_client=dolarapi_client)


@router.delete(
    "/{trip_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Eliminar viaje",
    description="Elimina un viaje y todos sus ítems asociados.",
)
def delete_trip(trip_id: int, session: DbSession) -> Response:
    """Delete a trip and its items."""
    trips_service.delete_trip(session, trip_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{trip_id}/items",
    response_model=TripItemRead,
    status_code=status.HTTP_201_CREATED,
    summary="Agregar ítem a un viaje",
    description="Agrega un gasto estimado, reservado o pagado en ARS, USD, EUR, BRL, CLP o UYU.",
)
def add_trip_item(
    trip_id: int,
    payload: TripItemCreate,
    session: DbSession,
    dolarapi_client: Annotated[DolarApiClient, Depends(get_dolarapi_client)],
) -> TripItemRead:
    """Add an item to a trip."""
    return trips_service.add_trip_item(session, trip_id, payload, dolarapi_client=dolarapi_client)


@router.patch(
    "/{trip_id}/items/{item_id}/status",
    response_model=TripItemRead,
    summary="Cambiar estado de un ítem",
    description="Actualiza el estado de un ítem entre `estimado`, `reservado` y `pagado`.",
)
def update_trip_item_status(
    trip_id: int,
    item_id: int,
    payload: TripItemStatusUpdate,
    session: DbSession,
    dolarapi_client: Annotated[DolarApiClient, Depends(get_dolarapi_client)],
) -> TripItemRead:
    """Transition an item's status."""
    return trips_service.update_trip_item_status(
        session, trip_id, item_id, payload, dolarapi_client=dolarapi_client
    )


@router.delete(
    "/{trip_id}/items/{item_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Eliminar ítem de un viaje",
    description="Elimina un ítem puntual de un viaje.",
)
def delete_trip_item(trip_id: int, item_id: int, session: DbSession) -> Response:
    """Delete one trip item."""
    trips_service.delete_trip_item(session, trip_id, item_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
