"""FastAPI router for isolated multi-currency trips (`/api/v1/trips/*`)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Response, status
from sqlalchemy.orm import Session

from core.db import get_db
from core.errors import UNSET
from modules.trips import service
from modules.trips.schemas import (
    TripCreateRequest,
    TripDetailResponse,
    TripItemCreateRequest,
    TripItemResponse,
    TripItemUpdateRequest,
    TripSavingsPlanResponse,
    TripSummaryResponse,
    TripUpdateRequest,
)

trips_router = APIRouter(prefix="/trips", tags=["trips"])


def _serialize_trip_summary(view: service.TripSummaryView) -> TripSummaryResponse:
    trip = view.trip
    return TripSummaryResponse(
        id_viaje=trip.id_viaje,
        nombre=trip.nombre,
        destino=trip.destino,
        fecha_inicio=trip.fecha_inicio,
        fecha_fin=trip.fecha_fin,
        notas=trip.notas,
        cantidad_items=view.cantidad_items,
        dolar_referencia=view.dolar_referencia,
        cotizacion_usd=view.cotizacion_usd,
        plan=TripSavingsPlanResponse.model_validate(view.plan),
    )


def _serialize_trip_item(view: service.TripItemView) -> TripItemResponse:
    item = view.item
    val = view.valuation
    return TripItemResponse(
        id_viaje_item=item.id_viaje_item,
        viaje_id=item.viaje_id,
        categoria=item.categoria,
        concepto=item.concepto,
        monto=item.monto,
        moneda=view.moneda,
        estado=view.estado,
        tipo_cambio_manual=item.tipo_cambio_manual,
        monto_ars=val.monto_ars,
        tipo_cambio_aplicado=val.tipo_cambio_aplicado,
        fuente_tipo_cambio=val.fuente_tipo_cambio,
    )


@trips_router.get(
    "",
    response_model=list[TripSummaryResponse],
    summary="List all planned trips with live ARS savings plans",
)
def list_trips(db: Annotated[Session, Depends(get_db)]) -> list[TripSummaryResponse]:
    return [_serialize_trip_summary(view) for view in service.list_trips(db)]


@trips_router.post(
    "",
    response_model=TripSummaryResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new planned trip",
)
def create_trip(
    payload: TripCreateRequest,
    db: Annotated[Session, Depends(get_db)],
) -> TripSummaryResponse:
    view = service.create_trip(
        db,
        nombre=payload.nombre,
        destino=payload.destino,
        fecha_inicio=payload.fecha_inicio,
        fecha_fin=payload.fecha_fin,
        notas=payload.notas,
    )
    return _serialize_trip_summary(view)


@trips_router.get(
    "/{id_viaje}",
    response_model=TripDetailResponse,
    summary="Get a trip with its savings plan and evaluated multi-currency items",
)
def get_trip_detail(
    id_viaje: Annotated[int, Path(ge=1)],
    db: Annotated[Session, Depends(get_db)],
) -> TripDetailResponse:
    detail = service.get_trip_detail(db, trip_id=id_viaje)
    trip = detail.summary.trip
    return TripDetailResponse(
        id_viaje=trip.id_viaje,
        nombre=trip.nombre,
        destino=trip.destino,
        fecha_inicio=trip.fecha_inicio,
        fecha_fin=trip.fecha_fin,
        notas=trip.notas,
        cantidad_items=detail.summary.cantidad_items,
        dolar_referencia=detail.summary.dolar_referencia,
        cotizacion_usd=detail.summary.cotizacion_usd,
        plan=TripSavingsPlanResponse.model_validate(detail.summary.plan),
        items=[_serialize_trip_item(item_view) for item_view in detail.items],
    )


@trips_router.patch(
    "/{id_viaje}",
    response_model=TripSummaryResponse,
    summary="Partially update a planned trip",
)
def update_trip(
    id_viaje: Annotated[int, Path(ge=1)],
    payload: TripUpdateRequest,
    db: Annotated[Session, Depends(get_db)],
) -> TripSummaryResponse:
    provided = payload.model_fields_set
    view = service.update_trip(
        db,
        trip_id=id_viaje,
        nombre=payload.nombre if "nombre" in provided else UNSET,
        destino=payload.destino if "destino" in provided else UNSET,
        fecha_inicio=payload.fecha_inicio if "fecha_inicio" in provided else UNSET,
        fecha_fin=payload.fecha_fin if "fecha_fin" in provided else UNSET,
        notas=payload.notas if "notas" in provided else UNSET,
    )
    return _serialize_trip_summary(view)


@trips_router.delete(
    "/{id_viaje}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a planned trip and all its items",
)
def delete_trip(
    id_viaje: Annotated[int, Path(ge=1)],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    service.delete_trip(db, trip_id=id_viaje)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@trips_router.post(
    "/{id_viaje}/items",
    response_model=TripItemResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add a multi-currency budget item to a trip",
)
def create_trip_item(
    id_viaje: Annotated[int, Path(ge=1)],
    payload: TripItemCreateRequest,
    db: Annotated[Session, Depends(get_db)],
) -> TripItemResponse:
    view = service.create_trip_item(
        db,
        trip_id=id_viaje,
        categoria=payload.categoria,
        concepto=payload.concepto,
        monto=payload.monto,
        moneda=payload.moneda,
        estado=payload.estado,
        tipo_cambio_manual=payload.tipo_cambio_manual,
    )
    return _serialize_trip_item(view)


@trips_router.patch(
    "/{id_viaje}/items/{id_viaje_item}",
    response_model=TripItemResponse,
    summary="Partially update a trip budget item",
)
def update_trip_item(
    id_viaje: Annotated[int, Path(ge=1)],
    id_viaje_item: Annotated[int, Path(ge=1)],
    payload: TripItemUpdateRequest,
    db: Annotated[Session, Depends(get_db)],
) -> TripItemResponse:
    provided = payload.model_fields_set
    view = service.update_trip_item(
        db,
        trip_id=id_viaje,
        item_id=id_viaje_item,
        categoria=payload.categoria if "categoria" in provided else UNSET,
        concepto=payload.concepto if "concepto" in provided else UNSET,
        monto=payload.monto if "monto" in provided else UNSET,
        moneda=payload.moneda if "moneda" in provided else UNSET,
        estado=payload.estado if "estado" in provided else UNSET,
        tipo_cambio_manual=(
            payload.tipo_cambio_manual if "tipo_cambio_manual" in provided else UNSET
        ),
    )
    return _serialize_trip_item(view)


@trips_router.delete(
    "/{id_viaje}/items/{id_viaje_item}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a trip budget item",
)
def delete_trip_item(
    id_viaje: Annotated[int, Path(ge=1)],
    id_viaje_item: Annotated[int, Path(ge=1)],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    service.delete_trip_item(db, trip_id=id_viaje, item_id=id_viaje_item)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
