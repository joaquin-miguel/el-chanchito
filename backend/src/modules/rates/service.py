"""Use cases for exchange rates: DolarAPI fetch, 5-min TTL cache, daily snapshot, DB fallback."""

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
    """Exchange rate returned to routers and peer modules with provenance metadata."""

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
    """All supported USD quotes together with the active reference dollar preference."""

    dolar_referencia: DollarRateType
    items: list[RateQuote]


class RateTtlCache:
    """Thread-safe in-memory TTL cache keyed by `(moneda, tipo)` using a monotonic clock."""

    def __init__(self, *, time_fn: Callable[[], float] = time.monotonic) -> None:
        self._time_fn = time_fn
        self._lock = threading.Lock()
        self._entries: dict[CacheKey, tuple[float, RateQuote]] = {}

    def get(self, key: CacheKey) -> RateQuote | None:
        """Return a fresh cached quote marked with `source='cache'`, or None if missing/expired."""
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
        """Store a live quote for `ttl_seconds` (disabled when `ttl_seconds <= 0`)."""
        if ttl_seconds <= 0:
            return
        expires_at = self._time_fn() + ttl_seconds
        with self._lock:
            self._entries[key] = (expires_at, quote)

    def clear(self) -> None:
        """Drop all cached entries (used in tests or explicit resets)."""
        with self._lock:
            self._entries.clear()


_default_rate_cache = RateTtlCache()


def clear_rates_cache() -> None:
    """Clear the process-level in-memory exchange rate TTL cache."""
    _default_rate_cache.clear()


def _validate_rate_type(raw_type: str) -> DollarRateType:
    """Ensure the requested dollar rate type belongs to the supported domain set."""
    normalized = raw_type.strip().lower()
    if normalized not in VALID_DOLLAR_RATE_TYPES:
        allowed = ", ".join(VALID_DOLLAR_RATE_TYPES)
        raise ValidationDomainError(
            f"Rate type must be one of: {allowed}.",
            code="invalid_rate_type",
        )
    return normalized


def _row_to_quote(row: ExchangeRate, *, source: RateSource, is_fallback: bool) -> RateQuote:
    """Convert an ORM snapshot into a `RateQuote` with ART-aware timestamp."""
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


def _default_fetcher() -> dict[DollarRateType, DolarApiQuote]:
    """Fetch quotes using the configured DolarAPI base URL and timeout."""
    settings = get_settings()
    return fetch_usd_quotes(
        base_url=settings.dolarapi_base_url,
        timeout_seconds=settings.dolarapi_timeout_seconds,
    )


def _fetch_and_persist_snapshots(
    session: Session,
    *,
    fetcher: QuotesFetcher,
    cache: RateTtlCache,
    ttl_seconds: int,
) -> dict[DollarRateType, RateQuote]:
    """Fetch live quotes from DolarAPI, upsert today's ART daily snapshot, and warm TTL cache."""
    upstream_quotes = fetcher()
    snapshot_date = clock.today_art()
    persisted: dict[DollarRateType, RateQuote] = {}

    try:
        for rate_type, quote in upstream_quotes.items():
            row = repository.upsert_daily_rate(
                session,
                fecha=snapshot_date,
                moneda=quote.moneda,
                tipo=rate_type,
                compra=quote.compra,
                venta=quote.venta,
                fuente=DOLARAPI_PROVIDER_NAME,
                actualizado_en=quote.actualizado_en,
            )
            persisted[rate_type] = _row_to_quote(row, source="dolarapi", is_fallback=False)
        session.commit()
    except SQLAlchemyError:
        session.rollback()
        raise

    for rate_type, live_quote in persisted.items():
        cache.set((DEFAULT_RATE_CURRENCY, rate_type), live_quote, ttl_seconds=ttl_seconds)

    return persisted


def _load_db_fallback(session: Session, *, tipo: DollarRateType) -> RateQuote | None:
    """Load the latest persisted snapshot from `negocio.cotizaciones` when DolarAPI fails.

    Fallback snapshots are intentionally never cached in memory so recovery is immediate
    once DolarAPI becomes reachable again.
    """
    row = repository.get_latest_rate(session, moneda=DEFAULT_RATE_CURRENCY, tipo=tipo)
    if row is None:
        return None
    return _row_to_quote(row, source="db_fallback", is_fallback=True)


def get_current_rate(
    session: Session,
    *,
    tipo: str | None = None,
    refresh: bool = False,
    fetcher: QuotesFetcher | None = None,
    cache: RateTtlCache | None = None,
    ttl_seconds: int | None = None,
) -> RateQuote:
    """Return the active USD quote (defaults to `settings.dolar_referencia`) with cache/fallback."""
    target_type = (
        _validate_rate_type(tipo)
        if tipo is not None
        else settings_service.get_reference_dollar(session)
    )
    active_cache = cache if cache is not None else _default_rate_cache
    active_fetcher = fetcher if fetcher is not None else _default_fetcher
    effective_ttl = (
        ttl_seconds if ttl_seconds is not None else get_settings().rates_cache_ttl_seconds
    )

    if not refresh:
        cached = active_cache.get((DEFAULT_RATE_CURRENCY, target_type))
        if cached is not None:
            return cached

    try:
        fresh_quotes = _fetch_and_persist_snapshots(
            session,
            fetcher=active_fetcher,
            cache=active_cache,
            ttl_seconds=effective_ttl,
        )
        if target_type in fresh_quotes:
            return fresh_quotes[target_type]
    except DolarApiError as exc:
        logger.warning(
            "DolarAPI unavailable for %s; falling back to DB snapshot: %s",
            target_type,
            exc,
        )

    fallback = _load_db_fallback(session, tipo=target_type)
    if fallback is not None:
        return fallback

    raise ServiceUnavailableError(
        f"Exchange rate '{target_type}' is unavailable: "
        "DolarAPI failed and no saved snapshot exists.",
        code="rates_unavailable",
    )


def list_current_rates(
    session: Session,
    *,
    refresh: bool = False,
    fetcher: QuotesFetcher | None = None,
    cache: RateTtlCache | None = None,
    ttl_seconds: int | None = None,
) -> RatesOverview:
    """Return all supported USD quotes (`mep`, `oficial`) alongside the active preference."""
    reference_dollar = settings_service.get_reference_dollar(session)
    active_cache = cache if cache is not None else _default_rate_cache
    active_fetcher = fetcher if fetcher is not None else _default_fetcher
    effective_ttl = (
        ttl_seconds if ttl_seconds is not None else get_settings().rates_cache_ttl_seconds
    )

    if not refresh:
        cached_quotes: dict[DollarRateType, RateQuote] = {}
        for rate_type in VALID_DOLLAR_RATE_TYPES:
            cached = active_cache.get((DEFAULT_RATE_CURRENCY, rate_type))
            if cached is not None:
                cached_quotes[rate_type] = cached
        if len(cached_quotes) == len(VALID_DOLLAR_RATE_TYPES):
            return RatesOverview(
                dolar_referencia=reference_dollar,
                items=[cached_quotes[rate_type] for rate_type in VALID_DOLLAR_RATE_TYPES],
            )

    fresh_quotes: dict[DollarRateType, RateQuote] = {}
    try:
        fresh_quotes = _fetch_and_persist_snapshots(
            session,
            fetcher=active_fetcher,
            cache=active_cache,
            ttl_seconds=effective_ttl,
        )
    except DolarApiError as exc:
        logger.warning("DolarAPI unavailable; falling back to DB snapshots: %s", exc)

    items: list[RateQuote] = []
    for rate_type in VALID_DOLLAR_RATE_TYPES:
        quote = fresh_quotes.get(rate_type) or _load_db_fallback(session, tipo=rate_type)
        if quote is not None:
            items.append(quote)

    if not items:
        raise ServiceUnavailableError(
            "Exchange rates are unavailable: DolarAPI failed and no saved snapshots exist.",
            code="rates_unavailable",
        )

    return RatesOverview(dolar_referencia=reference_dollar, items=items)
