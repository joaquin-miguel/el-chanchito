"""Use cases for isolated multi-currency trips (`viajes` and `viaje_items`)."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from core import clock
from core.errors import (
    UNSET,
    NotFoundError,
    ServiceUnavailableError,
    UnsetType,
    ValidationDomainError,
    null_patch_error,
    require_not_none,
)
from core.money import ZERO_AMOUNT, DollarRateType, MoneyInput, validate_positive_money
from modules.analytics import service as analytics_service
from modules.rates import service as rates_service
from modules.trips import domain, repository
from modules.trips.domain import (
    DEFAULT_TRIP_ITEM_STATUS,
    EvaluatedTripItem,
    TripCurrency,
    TripItemStatus,
    TripItemValuationInput,
    TripSavingsPlan,
)
from modules.trips.models import (
    TRIP_DESTINATION_MAX_LENGTH,
    TRIP_ITEM_CATEGORY_MAX_LENGTH,
    TRIP_ITEM_CONCEPT_MAX_LENGTH,
    TRIP_NAME_MAX_LENGTH,
    TRIP_NOTES_MAX_LENGTH,
    Trip,
    TripItem,
)


@dataclass(frozen=True, slots=True)
class TripItemView:
    """Persisted trip item paired with validated enums and ARS valuation."""

    item: TripItem
    moneda: TripCurrency
    estado: TripItemStatus
    valuation: EvaluatedTripItem


@dataclass(frozen=True, slots=True)
class TripSummaryView:
    """Persisted trip paired with its computed multi-currency savings plan."""

    trip: Trip
    cantidad_items: int
    dolar_referencia: DollarRateType
    cotizacion_usd: Decimal | None
    plan: TripSavingsPlan


@dataclass(frozen=True, slots=True)
class TripDetailView:
    """Full trip summary paired with every evaluated budget item."""

    summary: TripSummaryView
    items: list[TripItemView]


@dataclass(frozen=True, slots=True)
class _SavingsContext:
    """Current-month reference FX and savings capacity read via `analytics.service`."""

    today: date
    dolar_referencia: DollarRateType
    cotizacion_usd: Decimal | None
    capacidad_ahorro_mensual_ars: Decimal | None


def _normalize_required_text(
    raw: str,
    *,
    max_length: int,
    label: str,
    code: str,
) -> str:
    """Trim and collapse internal spaces for a mandatory text field."""
    normalized = " ".join(raw.split())
    if not normalized:
        raise ValidationDomainError(f"{label} cannot be blank.", code=code)
    if len(normalized) > max_length:
        raise ValidationDomainError(
            f"{label} must be at most {max_length} characters.",
            code=f"{code}_length",
        )
    return normalized


def _resolve_patched_text(
    raw: str | None | UnsetType,
    current: str,
    *,
    field_name: str,
    max_length: int,
    label: str,
    code: str,
) -> str:
    """Resolve an optional PATCH text field while rejecting explicit `None` or blanks."""
    if isinstance(raw, UnsetType):
        return current
    return _normalize_required_text(
        require_not_none(raw, field_name=field_name),
        max_length=max_length,
        label=label,
        code=code,
    )


def _normalize_optional_notes(raw: str | None) -> str | None:
    """Normalize optional trip notes, turning whitespace-only strings into `None`."""
    if raw is None:
        return None
    cleaned = raw.strip()
    if not cleaned:
        return None
    if len(cleaned) > TRIP_NOTES_MAX_LENGTH:
        raise ValidationDomainError(
            f"Notes must be at most {TRIP_NOTES_MAX_LENGTH} characters.",
            code="invalid_trip_notes_length",
        )
    return cleaned


@contextmanager
def _persist_or_raise(session: Session, *, message: str, code: str) -> Iterator[None]:
    """Flush and commit staged DB writes or rollback with a uniform `ValidationDomainError`."""
    try:
        yield
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise ValidationDomainError(message, code=code) from exc


def _require_trip(session: Session, *, trip_id: int) -> Trip:
    """Fetch a trip by ID or raise `NotFoundError`."""
    trip = repository.get_trip_by_id(session, trip_id=trip_id)
    if trip is None:
        raise NotFoundError(f"Trip {trip_id} was not found.", code="trip_not_found")
    return trip


def _require_trip_item(session: Session, *, trip_id: int, item_id: int) -> TripItem:
    """Fetch a trip item scoped to `trip_id` or raise `NotFoundError`."""
    _require_trip(session, trip_id=trip_id)
    item = repository.get_trip_item_by_id(session, trip_id=trip_id, item_id=item_id)
    if item is None:
        raise NotFoundError(
            f"Trip item {item_id} was not found for trip {trip_id}.",
            code="trip_item_not_found",
        )
    return item


def _load_savings_context(session: Session) -> _SavingsContext:
    """Read current savings capacity and USD reference rate strictly via `analytics.service`."""
    today = clock.today_art()
    live_summary = analytics_service.get_monthly_summary(session)
    if live_summary.sobrante_ars_eq is not None:
        capacity: Decimal | None = live_summary.sobrante_ars_eq
    elif live_summary.sobrante_usd == ZERO_AMOUNT:
        capacity = live_summary.sobrante_ars
    else:
        # USD surplus/deficit exists without an available FX rate: keep capacity honestly unknown.
        capacity = None

    return _SavingsContext(
        today=today,
        dolar_referencia=live_summary.dolar_referencia,
        cotizacion_usd=live_summary.cotizacion_usd,
        capacidad_ahorro_mensual_ars=capacity,
    )


def _get_market_usd_rate_if_needed(
    session: Session,
    *,
    moneda: TripCurrency,
    tipo_cambio_manual: Decimal | None,
) -> Decimal | None:
    """Fetch reference USD market quote via `rates.service` only for unpinned USD items."""
    if moneda != "USD" or tipo_cambio_manual is not None:
        return None
    try:
        return rates_service.get_current_rate(session).venta
    except ServiceUnavailableError:
        return None


def _item_to_valuation_input(item: TripItem) -> TripItemValuationInput:
    """Convert a persisted `TripItem` ORM row into pure domain valuation input."""
    return TripItemValuationInput(
        monto=item.monto,
        moneda=domain.validate_trip_currency(item.moneda),
        estado=domain.validate_trip_item_status(item.estado),
        tipo_cambio_manual=item.tipo_cambio_manual,
    )


def _evaluate_trip(
    trip: Trip,
    items: list[TripItem],
    *,
    ctx: _SavingsContext,
) -> tuple[TripSummaryView, list[TripItemView]]:
    """Build the evaluated items and savings plan for one trip."""
    inputs = [_item_to_valuation_input(item) for item in items]
    valuations, plan = domain.build_trip_savings_plan(
        inputs,
        fecha_inicio=trip.fecha_inicio,
        today=ctx.today,
        usd_market_rate=ctx.cotizacion_usd,
        capacidad_ahorro_mensual_ars=ctx.capacidad_ahorro_mensual_ars,
    )
    summary = TripSummaryView(
        trip=trip,
        cantidad_items=len(items),
        dolar_referencia=ctx.dolar_referencia,
        cotizacion_usd=ctx.cotizacion_usd,
        plan=plan,
    )
    item_views = [
        TripItemView(
            item=item,
            moneda=val_input.moneda,
            estado=val_input.estado,
            valuation=valuation,
        )
        for item, val_input, valuation in zip(items, inputs, valuations, strict=True)
    ]
    return summary, item_views


def _build_single_item_view(
    session: Session,
    *,
    item: TripItem,
    moneda: TripCurrency,
    estado: TripItemStatus,
) -> TripItemView:
    """Evaluate a single trip item using market USD quote only when unpinned."""
    market_usd_rate = _get_market_usd_rate_if_needed(
        session,
        moneda=moneda,
        tipo_cambio_manual=item.tipo_cambio_manual,
    )
    valuation = domain.evaluate_trip_item(
        TripItemValuationInput(
            monto=item.monto,
            moneda=moneda,
            estado=estado,
            tipo_cambio_manual=item.tipo_cambio_manual,
        ),
        usd_market_rate=market_usd_rate,
    )
    return TripItemView(item=item, moneda=moneda, estado=estado, valuation=valuation)


def list_trips(session: Session) -> list[TripSummaryView]:
    """List all trips together with their live multi-currency savings plans."""
    trips = repository.list_trips(session)
    if not trips:
        return []
    ctx = _load_savings_context(session)
    items_by_trip = repository.list_items_by_trip_ids(
        session,
        trip_ids=[trip.id_viaje for trip in trips],
    )
    return [
        _evaluate_trip(trip, items_by_trip.get(trip.id_viaje, []), ctx=ctx)[0] for trip in trips
    ]


def get_trip_detail(session: Session, *, trip_id: int) -> TripDetailView:
    """Return a single trip with its savings plan and every evaluated item."""
    trip = _require_trip(session, trip_id=trip_id)
    ctx = _load_savings_context(session)
    items = repository.list_items_for_trip(session, trip_id=trip_id)
    summary, item_views = _evaluate_trip(trip, items, ctx=ctx)
    return TripDetailView(summary=summary, items=item_views)


def create_trip(
    session: Session,
    *,
    nombre: str,
    destino: str,
    fecha_inicio: date,
    fecha_fin: date | None = None,
    notas: str | None = None,
) -> TripSummaryView:
    """Validate and persist a new planned trip."""
    normalized_name = _normalize_required_text(
        nombre, max_length=TRIP_NAME_MAX_LENGTH, label="Trip name", code="invalid_trip_name"
    )
    normalized_dest = _normalize_required_text(
        destino,
        max_length=TRIP_DESTINATION_MAX_LENGTH,
        label="Trip destination",
        code="invalid_trip_destination",
    )
    start_date, end_date = domain.validate_trip_dates(
        fecha_inicio=fecha_inicio,
        fecha_fin=fecha_fin,
    )
    normalized_notes = _normalize_optional_notes(notas)

    with _persist_or_raise(
        session,
        message="Unable to save trip due to a database constraint.",
        code="trip_constraint_error",
    ):
        trip = repository.create_trip(
            session,
            nombre=normalized_name,
            destino=normalized_dest,
            fecha_inicio=start_date,
            fecha_fin=end_date,
            notas=normalized_notes,
        )

    ctx = _load_savings_context(session)
    return _evaluate_trip(trip, [], ctx=ctx)[0]


def update_trip(
    session: Session,
    *,
    trip_id: int,
    nombre: str | None | UnsetType = UNSET,
    destino: str | None | UnsetType = UNSET,
    fecha_inicio: date | None | UnsetType = UNSET,
    fecha_fin: date | None | UnsetType = UNSET,
    notas: str | None | UnsetType = UNSET,
) -> TripSummaryView:
    """Partially update a trip; explicit `fecha_fin=None` or `notas=None` clears nullable fields."""
    trip = _require_trip(session, trip_id=trip_id)

    next_name = _resolve_patched_text(
        nombre,
        trip.nombre,
        field_name="nombre",
        max_length=TRIP_NAME_MAX_LENGTH,
        label="Trip name",
        code="invalid_trip_name",
    )
    next_dest = _resolve_patched_text(
        destino,
        trip.destino,
        field_name="destino",
        max_length=TRIP_DESTINATION_MAX_LENGTH,
        label="Trip destination",
        code="invalid_trip_destination",
    )
    next_start = (
        require_not_none(fecha_inicio, field_name="fecha_inicio")
        if not isinstance(fecha_inicio, UnsetType)
        else trip.fecha_inicio
    )
    next_end = trip.fecha_fin if isinstance(fecha_fin, UnsetType) else fecha_fin
    validated_start, validated_end = domain.validate_trip_dates(
        fecha_inicio=next_start,
        fecha_fin=next_end,
    )
    next_notes = (
        _normalize_optional_notes(notas) if not isinstance(notas, UnsetType) else trip.notas
    )

    has_changes = (
        next_name != trip.nombre
        or next_dest != trip.destino
        or validated_start != trip.fecha_inicio
        or validated_end != trip.fecha_fin
        or next_notes != trip.notas
    )
    if has_changes:
        trip.nombre = next_name
        trip.destino = next_dest
        trip.fecha_inicio = validated_start
        trip.fecha_fin = validated_end
        trip.notas = next_notes
        with _persist_or_raise(
            session,
            message="Unable to update trip due to a database constraint.",
            code="trip_constraint_error",
        ):
            repository.save_trip(session, trip=trip)

    ctx = _load_savings_context(session)
    items = repository.list_items_for_trip(session, trip_id=trip_id)
    return _evaluate_trip(trip, items, ctx=ctx)[0]


def delete_trip(session: Session, *, trip_id: int) -> None:
    """Delete a trip and all of its items by ID."""
    trip = _require_trip(session, trip_id=trip_id)
    repository.delete_trip(session, trip=trip)
    session.commit()


def create_trip_item(
    session: Session,
    *,
    trip_id: int,
    categoria: str,
    concepto: str,
    monto: MoneyInput,
    moneda: str = "USD",
    estado: str = DEFAULT_TRIP_ITEM_STATUS,
    tipo_cambio_manual: MoneyInput | None = None,
) -> TripItemView:
    """Validate and add a multi-currency budget item to an existing trip."""
    _require_trip(session, trip_id=trip_id)
    normalized_category = _normalize_required_text(
        categoria,
        max_length=TRIP_ITEM_CATEGORY_MAX_LENGTH,
        label="Item category",
        code="invalid_trip_item_category",
    )
    normalized_concept = _normalize_required_text(
        concepto,
        max_length=TRIP_ITEM_CONCEPT_MAX_LENGTH,
        label="Item concept",
        code="invalid_trip_item_concept",
    )
    validated_amount = validate_positive_money(monto, field_name="monto")
    validated_currency = domain.validate_trip_currency(moneda)
    validated_status = domain.validate_trip_item_status(estado)
    validated_rate = domain.validate_item_exchange_rate(
        moneda=validated_currency,
        tipo_cambio_manual=tipo_cambio_manual,
    )

    with _persist_or_raise(
        session,
        message="Unable to save trip item due to a database constraint.",
        code="trip_item_constraint_error",
    ):
        item = repository.create_trip_item(
            session,
            viaje_id=trip_id,
            categoria=normalized_category,
            concepto=normalized_concept,
            monto=validated_amount,
            moneda=validated_currency,
            estado=validated_status,
            tipo_cambio_manual=validated_rate,
        )

    return _build_single_item_view(
        session,
        item=item,
        moneda=validated_currency,
        estado=validated_status,
    )


def update_trip_item(
    session: Session,
    *,
    trip_id: int,
    item_id: int,
    categoria: str | None | UnsetType = UNSET,
    concepto: str | None | UnsetType = UNSET,
    monto: MoneyInput | None | UnsetType = UNSET,
    moneda: str | None | UnsetType = UNSET,
    estado: str | None | UnsetType = UNSET,
    tipo_cambio_manual: MoneyInput | None | UnsetType = UNSET,
) -> TripItemView:
    """Partially update an existing trip budget item."""
    item = _require_trip_item(session, trip_id=trip_id, item_id=item_id)

    next_category = _resolve_patched_text(
        categoria,
        item.categoria,
        field_name="categoria",
        max_length=TRIP_ITEM_CATEGORY_MAX_LENGTH,
        label="Item category",
        code="invalid_trip_item_category",
    )
    next_concept = _resolve_patched_text(
        concepto,
        item.concepto,
        field_name="concepto",
        max_length=TRIP_ITEM_CONCEPT_MAX_LENGTH,
        label="Item concept",
        code="invalid_trip_item_concept",
    )
    if not isinstance(monto, UnsetType):
        if monto is None:
            raise null_patch_error("monto")
        next_amount = validate_positive_money(monto, field_name="monto")
    else:
        next_amount = item.monto

    next_currency = domain.validate_trip_currency(
        require_not_none(moneda, field_name="moneda")
        if not isinstance(moneda, UnsetType)
        else item.moneda
    )
    next_status = domain.validate_trip_item_status(
        require_not_none(estado, field_name="estado")
        if not isinstance(estado, UnsetType)
        else item.estado
    )

    # Never inherit a previous currency's manual FX rate when switching currencies.
    currency_changed = next_currency != item.moneda
    raw_manual_rate: MoneyInput | None = (
        (None if currency_changed else item.tipo_cambio_manual)
        if isinstance(tipo_cambio_manual, UnsetType)
        else tipo_cambio_manual
    )
    next_manual_rate = domain.validate_item_exchange_rate(
        moneda=next_currency,
        tipo_cambio_manual=raw_manual_rate,
    )

    has_changes = (
        next_category != item.categoria
        or next_concept != item.concepto
        or next_amount != item.monto
        or currency_changed
        or next_status != item.estado
        or next_manual_rate != item.tipo_cambio_manual
    )
    if has_changes:
        item.categoria = next_category
        item.concepto = next_concept
        item.monto = next_amount
        item.moneda = next_currency
        item.estado = next_status
        item.tipo_cambio_manual = next_manual_rate
        with _persist_or_raise(
            session,
            message="Unable to update trip item due to a database constraint.",
            code="trip_item_constraint_error",
        ):
            repository.save_trip_item(session, item=item)

    return _build_single_item_view(
        session,
        item=item,
        moneda=next_currency,
        estado=next_status,
    )


def delete_trip_item(session: Session, *, trip_id: int, item_id: int) -> None:
    """Delete a trip budget item scoped to `trip_id`."""
    item = _require_trip_item(session, trip_id=trip_id, item_id=item_id)
    repository.delete_trip_item(session, item=item)
    session.commit()
