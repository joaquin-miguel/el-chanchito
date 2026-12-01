"""Exchange-rates service: short TTL cache + daily PostgreSQL snapshot + DB fallback."""

import logging
import time
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from threading import Lock
from typing import Final

from sqlalchemy.orm import Session

from core.clock import now
from core.config import get_settings
from core.exceptions import ExchangeRatesUnavailableError
from domain.enums import QuoteCurrency, ReferenceDollarType, TripCurrency
from domain.schemas import ExchangeRateRead, RatesSnapshot
from repositories import exchange_rates as rates_repo
from repositories.models import ExchangeRate
from services.dolarapi_client import (
    REGIONAL_TRAVEL_CURRENCIES,
    DolarApiClient,
    DolarApiError,
)
from services.settings import get_reference_rate_type

logger = logging.getLogger(__name__)

_USD_ORDER: Final[dict[str, int]] = {
    ReferenceDollarType.MEP.value: 0,
    ReferenceDollarType.OFICIAL.value: 1,
}

_TRACKED_KEYS: Final[frozenset[tuple[str, str]]] = frozenset(
    [(QuoteCurrency.USD.value, variant.value) for variant in ReferenceDollarType]
    + [(currency, "oficial") for currency in REGIONAL_TRAVEL_CURRENCIES]
)


@dataclass(frozen=True)
class _CacheEntry:
    expires_at_monotonic: float
    rates: tuple[ExchangeRateRead, ...]
    fetched_at: datetime


_cache_lock = Lock()
_cache: _CacheEntry | None = None


def clear_rates_cache() -> None:
    """Clear the process-wide in-memory rates cache (primarily for tests)."""
    global _cache
    with _cache_lock:
        _cache = None


def _sort_key(rate: ExchangeRateRead) -> tuple[int, int, str]:
    if rate.currency == QuoteCurrency.USD.value:
        return (0, _USD_ORDER.get(rate.kind, 99), rate.kind)
    return (1, 0, rate.currency)


def _to_read(row: ExchangeRate) -> ExchangeRateRead:
    return ExchangeRateRead(
        quoted_on=row.quoted_on,
        currency=row.currency.strip(),
        kind=row.kind,
        buy=row.buy,
        sell=row.sell,
        source=row.source,
        updated_at=row.updated_at,
    )


def _build_snapshot(
    rates: tuple[ExchangeRateRead, ...],
    *,
    reference_type: ReferenceDollarType,
    is_stale: bool,
    fetched_at: datetime,
) -> RatesSnapshot:
    ordered = tuple(sorted(rates, key=_sort_key))
    reference_rate = next(
        (
            r
            for r in ordered
            if r.currency == QuoteCurrency.USD.value and r.kind == reference_type.value
        ),
        None,
    )
    return RatesSnapshot(
        reference_type=reference_type,
        reference_rate=reference_rate,
        rates=ordered,
        is_stale=is_stale,
        fetched_at=fetched_at,
    )


def get_rates_snapshot(
    session: Session,
    *,
    client: DolarApiClient | None = None,
    force_refresh: bool = False,
    cache_ttl_seconds: int | None = None,
) -> RatesSnapshot:
    """Return current exchange rates using cache -> DolarAPI (+ daily UPSERT) -> DB fallback.

    Raises:
        ExchangeRatesUnavailableError: when DolarAPI fails and no prior snapshot exists in DB.
    """
    global _cache
    settings = get_settings()
    ttl = settings.rates_cache_ttl_seconds if cache_ttl_seconds is None else cache_ttl_seconds
    reference_type = get_reference_rate_type(session)

    if not force_refresh and ttl > 0:
        with _cache_lock:
            cached = _cache
        if cached is not None and time.monotonic() < cached.expires_at_monotonic:
            return _build_snapshot(
                cached.rates,
                reference_type=reference_type,
                is_stale=False,
                fetched_at=cached.fetched_at,
            )

    api_client = client or DolarApiClient(base_url=settings.dolarapi_base_url)
    try:
        raw_quotes = api_client.fetch_all()
    except DolarApiError as error:
        logger.warning("DolarAPI lookup failed (%s); falling back to stored snapshots.", error)
        stored_rows = rates_repo.list_latest(session)
        stored_rates = tuple(
            rate
            for row in stored_rows
            if ((rate := _to_read(row)).currency, rate.kind) in _TRACKED_KEYS
        )
        if not stored_rates:
            raise ExchangeRatesUnavailableError(
                "No se pudieron obtener cotizaciones de DolarAPI "
                "y todavía no hay histórico guardado."
            ) from error
        latest_ts = max(r.updated_at for r in stored_rates)
        return _build_snapshot(
            stored_rates,
            reference_type=reference_type,
            is_stale=True,
            fetched_at=latest_ts,
        )

    rates_repo.upsert_daily_snapshots(
        session,
        [
            (q.quoted_on, q.currency, q.kind, q.buy, q.sell, q.source, q.updated_at)
            for q in raw_quotes
        ],
    )
    fetched_at = now()
    fresh_rates = tuple(
        ExchangeRateRead(
            quoted_on=q.quoted_on,
            currency=q.currency,
            kind=q.kind,
            buy=q.buy,
            sell=q.sell,
            source=q.source,
            updated_at=q.updated_at,
        )
        for q in raw_quotes
    )
    if ttl > 0:
        with _cache_lock:
            _cache = _CacheEntry(
                expires_at_monotonic=time.monotonic() + ttl,
                rates=fresh_rates,
                fetched_at=fetched_at,
            )

    return _build_snapshot(
        fresh_rates,
        reference_type=reference_type,
        is_stale=False,
        fetched_at=fetched_at,
    )


def get_travel_currency_rates(
    session: Session,
    *,
    needed_currencies: set[TripCurrency],
    client: DolarApiClient | None = None,
    cache_ttl_seconds: int | None = None,
) -> tuple[dict[TripCurrency, Decimal], ReferenceDollarType | None, bool]:
    """Resolve sell rates needed for a trip from the unified rates cache/fallback.

    Returns ``(sell_rates_by_currency, reference_dollar_type, any_stale)``.
    """
    _ = needed_currencies
    rates_map: dict[TripCurrency, Decimal] = {TripCurrency.ARS: Decimal("1.0000")}

    try:
        snapshot = get_rates_snapshot(session, client=client, cache_ttl_seconds=cache_ttl_seconds)
    except ExchangeRatesUnavailableError:
        return rates_map, None, False

    if snapshot.reference_rate is not None:
        rates_map[TripCurrency.USD] = snapshot.reference_rate.sell

    for quote in snapshot.rates:
        if quote.currency in REGIONAL_TRAVEL_CURRENCIES:
            try:
                rates_map[TripCurrency(quote.currency)] = quote.sell
            except ValueError:
                continue

    return rates_map, snapshot.reference_type, snapshot.is_stale
