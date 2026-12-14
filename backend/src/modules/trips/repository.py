"""SQLAlchemy data-access queries for `negocio.viajes` and `negocio.viaje_items`."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from modules.trips.domain import TripCurrency, TripItemStatus
from modules.trips.models import Trip, TripItem


def list_trips(session: Session) -> list[Trip]:
    """Return all trips ordered by departure date ascending, then primary key."""
    stmt = select(Trip).order_by(Trip.fecha_inicio.asc(), Trip.id_viaje.asc())
    return list(session.scalars(stmt).all())


def get_trip_by_id(session: Session, *, trip_id: int) -> Trip | None:
    """Return a trip by primary key or `None`."""
    return session.scalar(select(Trip).where(Trip.id_viaje == trip_id))


def create_trip(
    session: Session,
    *,
    nombre: str,
    destino: str,
    fecha_inicio: date,
    fecha_fin: date | None,
    notas: str | None,
) -> Trip:
    """Stage a new trip row and flush so PK and DB constraints run immediately."""
    trip = Trip(
        nombre=nombre,
        destino=destino,
        fecha_inicio=fecha_inicio,
        fecha_fin=fecha_fin,
        notas=notas,
    )
    session.add(trip)
    session.flush()
    return trip


def save_trip(session: Session, *, trip: Trip) -> Trip:
    """Flush pending updates on an existing trip row."""
    session.flush()
    return trip


def delete_trip(session: Session, *, trip: Trip) -> None:
    """Delete a trip row (cascades to `viaje_items` in PostgreSQL) and flush."""
    session.delete(trip)
    session.flush()


def list_items_by_trip_ids(
    session: Session,
    *,
    trip_ids: Sequence[int],
) -> dict[int, list[TripItem]]:
    """Batch-load all items grouped by `viaje_id` to avoid N+1 queries on trip listings."""
    if not trip_ids:
        return {}
    stmt = (
        select(TripItem)
        .where(TripItem.viaje_id.in_(trip_ids))
        .order_by(TripItem.viaje_id.asc(), TripItem.id_viaje_item.asc())
    )
    grouped: dict[int, list[TripItem]] = defaultdict(list)
    for item in session.scalars(stmt).all():
        grouped[item.viaje_id].append(item)
    return dict(grouped)


def list_items_for_trip(session: Session, *, trip_id: int) -> list[TripItem]:
    """Return all budget items for a single trip ordered by creation ID."""
    stmt = (
        select(TripItem).where(TripItem.viaje_id == trip_id).order_by(TripItem.id_viaje_item.asc())
    )
    return list(session.scalars(stmt).all())


def get_trip_item_by_id(
    session: Session,
    *,
    trip_id: int,
    item_id: int,
) -> TripItem | None:
    """Return a trip item scoped strictly to `trip_id`, or `None`."""
    stmt = select(TripItem).where(
        TripItem.viaje_id == trip_id,
        TripItem.id_viaje_item == item_id,
    )
    return session.scalar(stmt)


def create_trip_item(
    session: Session,
    *,
    viaje_id: int,
    categoria: str,
    concepto: str,
    monto: Decimal,
    moneda: TripCurrency,
    estado: TripItemStatus,
    tipo_cambio_manual: Decimal | None,
) -> TripItem:
    """Stage a new trip budget item and flush."""
    item = TripItem(
        viaje_id=viaje_id,
        categoria=categoria,
        concepto=concepto,
        monto=monto,
        moneda=moneda,
        estado=estado,
        tipo_cambio_manual=tipo_cambio_manual,
    )
    session.add(item)
    session.flush()
    return item


def save_trip_item(session: Session, *, item: TripItem) -> TripItem:
    """Flush pending updates on an existing trip item."""
    session.flush()
    return item


def delete_trip_item(session: Session, *, item: TripItem) -> None:
    """Delete an existing trip item and flush."""
    session.delete(item)
    session.flush()
