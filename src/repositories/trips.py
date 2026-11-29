"""Data access for ``negocio.viajes`` and ``negocio.viaje_items``."""

from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from repositories.models import Trip, TripItem


def create_trip(
    session: Session,
    *,
    name: str,
    destination: str,
    start_date: date,
    end_date: date | None,
    notes: str | None,
) -> Trip:
    """Insert a new trip header and flush to assign its primary key."""
    row = Trip(
        name=name,
        destination=destination,
        start_date=start_date,
        end_date=end_date,
        notes=notes,
    )
    session.add(row)
    session.flush()
    return row


def list_trips(session: Session) -> list[Trip]:
    """Return all trips ordered by start date descending (nearest/upcoming first)."""
    stmt = select(Trip).order_by(Trip.start_date.desc(), Trip.id.desc())
    return list(session.scalars(stmt).all())


def get_trip(session: Session, trip_id: int) -> Trip | None:
    """Look up a trip by primary key."""
    return session.get(Trip, trip_id)


def delete_trip(session: Session, trip: Trip) -> None:
    """Delete a trip (associated ``viaje_items`` cascade automatically in PostgreSQL)."""
    session.delete(trip)
    session.flush()


def create_item(
    session: Session,
    *,
    trip_id: int,
    category: str,
    concept: str,
    amount: Decimal,
    currency: str,
    status: str,
    manual_exchange_rate: Decimal | None,
) -> TripItem:
    """Insert a new item belonging to ``trip_id``."""
    row = TripItem(
        trip_id=trip_id,
        category=category,
        concept=concept,
        amount=amount,
        currency=currency,
        status=status,
        manual_exchange_rate=manual_exchange_rate,
    )
    session.add(row)
    session.flush()
    return row


def list_items(session: Session, trip_id: int) -> list[TripItem]:
    """Return every item of ``trip_id`` in insertion order."""
    stmt = select(TripItem).where(TripItem.trip_id == trip_id).order_by(TripItem.id.asc())
    return list(session.scalars(stmt).all())


def get_item(session: Session, trip_id: int, item_id: int) -> TripItem | None:
    """Look up a single item ensuring it belongs to ``trip_id``."""
    stmt = select(TripItem).where(TripItem.id == item_id, TripItem.trip_id == trip_id)
    return session.scalar(stmt)


def update_item_status(session: Session, item: TripItem, *, status: str) -> TripItem:
    """Update an item's status (estimado / reservado / pagado)."""
    item.status = status
    session.flush()
    return item


def delete_item(session: Session, item: TripItem) -> None:
    """Delete a single trip item."""
    session.delete(item)
    session.flush()
