"""Exchange rates use cases: DolarAPI fetch, 5-min TTL cache, daily snapshot, DB fallback."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import date, datetime
from decimal import Decimal
from typing import cast

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from core import clock
from core.config import get_settings
from core.errors import ServiceUnavailableError, ValidationDomainError
from modules.rates import repository
from modules.rates.client import DolarApiError, DolarApiQuote, fetch_usd_quotes
from modules.rates.models import (
    DEFAULT_RATE_CURRENCY,
    DOLARAPI_PROVIDER_NAME,
    VALID_DOLLAR_RATE_TYPES,
    DollarRateType,
    ExchangeRate,
    RateCurrency,
    RateSource,
)
from modules.settings import service as settings_service

logger = logging.getLogger(__name__)
type QuotesFetcher = Callable[[], dict[DollarRateType, DolarApiQuote]]
type CacheKey = tuple[RateCurrency, DollarRateType]


@dataclass(frozen=True, slots=True)
class RateQuote:
    fecha: date
    moneda: RateCurrency
    tipo: DollarRateType
    compra: Decimal | None
    venta: Decimal
    fuente: str
    actualizado_en: datetime
    source: RateSource
    is_fallback: bool


@dataclass(frozen=True, slots=True)
class RatesOverview:
    dolar_referencia: DollarRateType
    items: list[RateQuote]


class _InFlightFetch:
    """Shared completion signal so waiting callers share both success and failure of one fetch."""

    def __init__(self) -> None:
        self.event = threading.Event()
        self.failed = False


class RateTtlCache:
    """Thread-safe in-memory TTL cache keyed by `(moneda, tipo)` using a monotonic clock."""

    def __init__(self, *, time_fn: Callable[[], float] = time.monotonic) -> None:
        self._time_fn = time_fn
        self._lock = threading.Lock()
        self._in_flight: _InFlightFetch | None = None
        self._entries: dict[CacheKey, tuple[float, RateQuote]] = {}

    def enter_singleflight(self) -> tuple[_InFlightFetch, bool]:
        """Join an in-flight upstream fetch or claim leadership (`is_leader=True`)."""
        with self._lock:
            if self._in_flight is not None:
                return self._in_flight, False
            flight = _InFlightFetch()
            self._in_flight = flight
            return flight, True

    def finish_singleflight(self, flight: _InFlightFetch, *, failed: bool) -> None:
        """Complete the active flight and wake every waiting caller simultaneously."""
        with self._lock:
            flight.failed = failed
            if self._in_flight is flight:
                self._in_flight = None
            flight.event.set()

    def get(self, key: CacheKey) -> RateQuote | None:
        now = self._time_fn()
        with self._lock:
            entry = self._entries.get(key)
            if entry is None:
                return None
            expires_at, quote = entry
            if now >= expires_at:
                del self._entries[key]
                return None
            return replace(quote, source="cache", is_fallback=False)

    def set(self, key: CacheKey, quote: RateQuote, *, ttl_seconds: int) -> None:
        if ttl_seconds <= 0:
            return
        with self._lock:
            self._entries[key] = (self._time_fn() + ttl_seconds, quote)

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()


_default_rate_cache = RateTtlCache()


def clear_rates_cache() -> None:
    _default_rate_cache.clear()


def _row_to_quote(row: ExchangeRate, *, source: RateSource, is_fallback: bool) -> RateQuote:
    return RateQuote(
        fecha=row.fecha,
        moneda=cast(RateCurrency, row.moneda),
        tipo=cast(DollarRateType, row.tipo),
        compra=row.compra,
        venta=row.venta,
        fuente=row.fuente,
        actualizado_en=clock.ensure_aware_art(row.actualizado_en),
        source=source,
        is_fallback=is_fallback,
    )


def _read_fresh_cached(
    cache: RateTtlCache,
    *,
    requested_types: tuple[DollarRateType, ...],
    today: date,
) -> dict[DollarRateType, RateQuote] | None:
    """Return cached quotes if every requested type is warm for today's ART calendar day."""
    cached = {
        t: quote
        for t in requested_types
        if (quote := cache.get((DEFAULT_RATE_CURRENCY, t))) is not None and quote.fecha == today
    }
    return cached if len(cached) == len(requested_types) else None


def _release_readonly_transaction(session: Session) -> None:
    """Close an idle read-only autobegin transaction before external HTTP I/O."""
    if session.in_transaction() and not (session.new or session.dirty or session.deleted):
        session.rollback()


def _fetch_and_persist_rates(
    session: Session,
    *,
    active_fetcher: QuotesFetcher,
    active_cache: RateTtlCache,
    today: date,
    effective_ttl: int,
) -> tuple[dict[DollarRateType, RateQuote], bool]:
    """Fetch live DolarAPI quotes, persist daily snapshots, and populate TTL cache."""
    resolved: dict[DollarRateType, RateQuote] = {}
    _release_readonly_transaction(session)
    try:
        upstream = active_fetcher()
        try:
            for rate_type, upstream_quote in upstream.items():
                upserted = repository.upsert_daily_rate(
                    session,
                    fecha=today,
                    moneda=upstream_quote.moneda,
                    tipo=rate_type,
                    compra=upstream_quote.compra,
                    venta=upstream_quote.venta,
                    fuente=DOLARAPI_PROVIDER_NAME,
                    actualizado_en=upstream_quote.actualizado_en,
                )
                resolved[rate_type] = _row_to_quote(upserted, source="dolarapi", is_fallback=False)
            session.commit()
        except SQLAlchemyError:
            session.rollback()
            raise
        for rate_type, live_quote in resolved.items():
            active_cache.set(
                (DEFAULT_RATE_CURRENCY, rate_type), live_quote, ttl_seconds=effective_ttl
            )
        return resolved, False
    except DolarApiError as exc:
        logger.warning("DolarAPI unavailable; falling back to DB snapshots: %s", exc)
        return resolved, True


def _resolve_rates(
    session: Session,
    *,
    requested_types: tuple[DollarRateType, ...],
    refresh: bool,
    fetcher: QuotesFetcher | None,
    cache: RateTtlCache | None,
    ttl_seconds: int | None,
) -> dict[DollarRateType, RateQuote]:
    """Resolve requested USD quotes: TTL cache -> live DolarAPI (+ daily upsert) -> DB fallback."""
    settings = get_settings()
    active_cache = cache if cache is not None else _default_rate_cache
    effective_ttl = ttl_seconds if ttl_seconds is not None else settings.rates_cache_ttl_seconds
    today = clock.today_art()

    if not refresh:
        cached = _read_fresh_cached(active_cache, requested_types=requested_types, today=today)
        if cached is not None:
            return cached

    active_fetcher = fetcher or (
        lambda: fetch_usd_quotes(
            base_url=settings.dolarapi_base_url,
            timeout_seconds=settings.dolarapi_timeout_seconds,
        )
    )
    resolved: dict[DollarRateType, RateQuote] = {}

    if refresh:
        resolved, _ = _fetch_and_persist_rates(
            session,
            active_fetcher=active_fetcher,
            active_cache=active_cache,
            today=today,
            effective_ttl=effective_ttl,
        )
    else:
        flight, is_leader = active_cache.enter_singleflight()
        if is_leader:
            failed = True
            try:
                cached = _read_fresh_cached(
                    active_cache, requested_types=requested_types, today=today
                )
                if cached is not None:
                    failed = False
                    return cached
                resolved, failed = _fetch_and_persist_rates(
                    session,
                    active_fetcher=active_fetcher,
                    active_cache=active_cache,
                    today=today,
                    effective_ttl=effective_ttl,
                )
            finally:
                active_cache.finish_singleflight(flight, failed=failed)
        else:
            # Wait for the leader's attempt; on upstream failure skip directly to DB fallback.
            flight.event.wait()
            if not flight.failed:
                cached = _read_fresh_cached(
                    active_cache, requested_types=requested_types, today=today
                )
                if cached is not None:
                    return cached

    # DB fallbacks are intentionally never cached so recovery is immediate once DolarAPI returns.
    for rate_type in requested_types:
        if rate_type not in resolved:
            saved_row = repository.get_latest_rate(
                session, moneda=DEFAULT_RATE_CURRENCY, tipo=rate_type
            )
            if saved_row is not None:
                resolved[rate_type] = _row_to_quote(
                    saved_row, source="db_fallback", is_fallback=True
                )

    return resolved


def get_current_rate(
    session: Session,
    *,
    tipo: str | None = None,
    refresh: bool = False,
    fetcher: QuotesFetcher | None = None,
    cache: RateTtlCache | None = None,
    ttl_seconds: int | None = None,
) -> RateQuote:
    """Return a single USD quote (defaults to `settings.dolar_referencia`)."""
    if tipo is None:
        target: DollarRateType = settings_service.get_reference_dollar(session)
    else:
        normalized = tipo.strip().lower()
        if normalized not in VALID_DOLLAR_RATE_TYPES:
            raise ValidationDomainError(
                f"Rate type must be one of: {', '.join(VALID_DOLLAR_RATE_TYPES)}.",
                code="invalid_rate_type",
            )
        target = normalized

    resolved = _resolve_rates(
        session,
        requested_types=(target,),
        refresh=refresh,
        fetcher=fetcher,
        cache=cache,
        ttl_seconds=ttl_seconds,
    )
    if target not in resolved:
        raise ServiceUnavailableError(
            f"Exchange rate '{target}' is unavailable: DolarAPI failed and no snapshot exists.",
            code="rates_unavailable",
        )
    return resolved[target]


def list_current_rates(
    session: Session,
    *,
    refresh: bool = False,
    fetcher: QuotesFetcher | None = None,
    cache: RateTtlCache | None = None,
    ttl_seconds: int | None = None,
) -> RatesOverview:
    """Return all supported USD quotes (`mep`, `oficial`) with the active reference preference."""
    reference_dollar = settings_service.get_reference_dollar(session)
    resolved = _resolve_rates(
        session,
        requested_types=VALID_DOLLAR_RATE_TYPES,
        refresh=refresh,
        fetcher=fetcher,
        cache=cache,
        ttl_seconds=ttl_seconds,
    )
    items = [resolved[t] for t in VALID_DOLLAR_RATE_TYPES if t in resolved]
    if not items:
        raise ServiceUnavailableError(
            "Exchange rates are unavailable: DolarAPI failed and no saved snapshots exist.",
            code="rates_unavailable",
        )
    return RatesOverview(dolar_referencia=reference_dollar, items=items)
