"""Trips service: CRUD, multi-currency ARS conversion and monthly savings plan."""

from collections import defaultdict
from collections.abc import Mapping
from datetime import date
from decimal import Decimal

from sqlalchemy.orm import Session

from core.clock import current_month
from core.exceptions import NotFoundError
from domain.enums import TripCategory, TripCurrency, TripItemStatus
from domain.money import ZERO, round_to_cents
from domain.schemas import (
    TripCategoryBreakdown,
    TripCreate,
    TripItemCreate,
    TripItemRead,
    TripItemStatusUpdate,
    TripRead,
    TripSummary,
)
from domain.trips import PricedTripItem, compute_trip_savings_plan, resolve_item_ars
from repositories import trips as trips_repo
from repositories.models import Trip, TripItem
from services import exchange_rates as rates_service
from services import summary as summary_service
from services.dolarapi_client import DolarApiClient


def _trip_to_read(row: Trip) -> TripRead:
    return TripRead(
        id=row.id,
        name=row.name,
        destination=row.destination,
        start_date=row.start_date,
        end_date=row.end_date,
        notes=row.notes,
        created_at=row.created_at,
    )


def _item_to_read(
    row: TripItem,
    *,
    market_rates: Mapping[TripCurrency, Decimal],
) -> TripItemRead:
    currency = TripCurrency(row.currency.strip())
    amount_ars, rate_used, rate_is_manual = resolve_item_ars(
        row.amount,
        currency,
        manual_rate=row.manual_exchange_rate,
        market_rates=market_rates,
    )
    return TripItemRead(
        id=row.id,
        trip_id=row.trip_id,
        category=TripCategory(row.category),
        concept=row.concept,
        amount=round_to_cents(row.amount),
        currency=currency,
        status=TripItemStatus(row.status),
        manual_exchange_rate=row.manual_exchange_rate,
        exchange_rate_used=rate_used,
        rate_is_manual=rate_is_manual,
        amount_ars=amount_ars,
        created_at=row.created_at,
    )


def _require_trip(session: Session, trip_id: int) -> Trip:
    trip = trips_repo.get_trip(session, trip_id)
    if trip is None:
        raise NotFoundError(f"No existe el viaje con id {trip_id}.")
    return trip


def create_trip(session: Session, payload: TripCreate) -> TripRead:
    """Create a new trip plan."""
    row = trips_repo.create_trip(
        session,
        name=payload.name,
        destination=payload.destination,
        start_date=payload.start_date,
        end_date=payload.end_date,
        notes=payload.notes,
    )
    return _trip_to_read(row)


def list_trips(session: Session) -> list[TripRead]:
    """Return every trip ordered by start date descending."""
    return [_trip_to_read(row) for row in trips_repo.list_trips(session)]


def delete_trip(session: Session, trip_id: int) -> None:
    """Delete a trip and all its items."""
    trip = _require_trip(session, trip_id)
    trips_repo.delete_trip(session, trip)


def add_trip_item(
    session: Session,
    trip_id: int,
    payload: TripItemCreate,
    *,
    dolarapi_client: DolarApiClient | None = None,
) -> TripItemRead:
    """Add an item to an existing trip and return it enriched with its ARS valuation."""
    _require_trip(session, trip_id)
    row = trips_repo.create_item(
        session,
        trip_id=trip_id,
        category=payload.category.value,
        concept=payload.concept,
        amount=payload.amount,
        currency=payload.currency.value,
        status=payload.status.value,
        manual_exchange_rate=payload.manual_exchange_rate,
    )
    needed = {payload.currency} if payload.manual_exchange_rate is None else set()
    market_rates, _ref, _stale = rates_service.get_travel_currency_rates(
        session, needed_currencies=needed, client=dolarapi_client
    )
    return _item_to_read(row, market_rates=market_rates)


def update_trip_item_status(
    session: Session,
    trip_id: int,
    item_id: int,
    payload: TripItemStatusUpdate,
    *,
    dolarapi_client: DolarApiClient | None = None,
) -> TripItemRead:
    """Transition an item between ``estimado``, ``reservado`` and ``pagado``."""
    item = trips_repo.get_item(session, trip_id, item_id)
    if item is None:
        raise NotFoundError(f"No existe el ítem {item_id} en el viaje {trip_id}.")

    updated = trips_repo.update_item_status(session, item, status=payload.status.value)
    currency = TripCurrency(updated.currency.strip())
    needed = {currency} if updated.manual_exchange_rate is None else set()
    market_rates, _ref, _stale = rates_service.get_travel_currency_rates(
        session, needed_currencies=needed, client=dolarapi_client
    )
    return _item_to_read(updated, market_rates=market_rates)


def delete_trip_item(session: Session, trip_id: int, item_id: int) -> None:
    """Remove an item from a trip."""
    item = trips_repo.get_item(session, trip_id, item_id)
    if item is None:
        raise NotFoundError(f"No existe el ítem {item_id} en el viaje {trip_id}.")
    trips_repo.delete_item(session, item)


def get_trip_summary(
    session: Session,
    trip_id: int,
    *,
    reference_month: date | None = None,
    dolarapi_client: DolarApiClient | None = None,
) -> TripSummary:
    """Build the complete trip view: converted items, category breakdown and savings plan."""
    trip = _require_trip(session, trip_id)
    raw_items = trips_repo.list_items(session, trip_id)

    needed_currencies = {
        TripCurrency(row.currency.strip()) for row in raw_items if row.manual_exchange_rate is None
    }
    market_rates, ref_dollar_type, rates_are_stale = rates_service.get_travel_currency_rates(
        session,
        needed_currencies=needed_currencies,
        client=dolarapi_client,
    )

    items_read = tuple(_item_to_read(row, market_rates=market_rates) for row in raw_items)
    missing_currencies = tuple(
        sorted({item.currency.value for item in items_read if item.amount_ars is None})
    )

    totals_by_category: dict[TripCategory, Decimal] = defaultdict(lambda: ZERO)
    for item in items_read:
        if item.amount_ars is not None:
            totals_by_category[item.category] += item.amount_ars

    category_breakdown = tuple(
        TripCategoryBreakdown(category=cat, total_ars=round_to_cents(total))
        for cat, total in sorted(
            totals_by_category.items(),
            key=lambda pair: (-pair[1], pair[0].value),
        )
    )

    ref_month = reference_month or current_month()
    current_balance_ars = summary_service.get_monthly_summary(session, month=ref_month).balance_ars
    usd_reference_sell = market_rates.get(TripCurrency.USD)

    plan = compute_trip_savings_plan(
        start_date=trip.start_date,
        reference_month=ref_month,
        items=[
            PricedTripItem(status=item.status, amount_ars=item.amount_ars) for item in items_read
        ],
        current_monthly_savings_ars=current_balance_ars,
        usd_reference_sell=usd_reference_sell,
    )

    return TripSummary(
        trip=_trip_to_read(trip),
        items=items_read,
        category_breakdown=category_breakdown,
        total_ars=plan.total_ars,
        paid_ars=plan.paid_ars,
        reserved_ars=plan.reserved_ars,
        estimated_ars=plan.estimated_ars,
        remaining_ars=plan.remaining_ars,
        paid_pct=plan.paid_pct,
        months_remaining=plan.months_remaining,
        required_monthly_savings_ars=plan.required_monthly_savings_ars,
        current_monthly_savings_ars=plan.current_monthly_savings_ars,
        monthly_gap_ars=plan.monthly_gap_ars,
        on_track=plan.on_track,
        estimated_months_at_current_pace=plan.estimated_months_at_current_pace,
        reference_dollar_type=ref_dollar_type,
        usd_reference_sell=usd_reference_sell,
        total_usd=plan.total_usd,
        remaining_usd=plan.remaining_usd,
        required_monthly_savings_usd=plan.required_monthly_savings_usd,
        missing_rate_currencies=missing_currencies,
        rates_are_stale=rates_are_stale,
    )
