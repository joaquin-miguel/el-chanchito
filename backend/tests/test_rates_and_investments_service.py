"""Seed AAA tests for T3.3 rates (TTL cache + DB fallback) and investments Decimal rules."""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from sqlalchemy.orm import Session

from core import clock
from core.clock import ensure_aware_art
from modules.investments import repository as investments_repository
from modules.investments import service as investments_service
from modules.investments.models import Investment
from modules.rates import repository as rates_repository
from modules.rates import service as rates_service
from modules.rates.client import DolarApiError, DolarApiQuote
from modules.rates.models import DollarRateType, ExchangeRate
from modules.rates.service import RateTtlCache


def test_get_current_rate_uses_ttl_cache_within_window(monkeypatch: pytest.MonkeyPatch) -> None:
    # Arrange: deterministic ART timestamp, monotonic clock, and fake fetcher counting calls.
    now = ensure_aware_art(datetime(2026, 12, 11, 15, 0, tzinfo=UTC))
    monkeypatch.setattr(clock, "now_art", lambda: now)
    monotonic_now = [100.0]
    cache = RateTtlCache(time_fn=lambda: monotonic_now[0])
    calls = 0

    def _fetcher() -> dict[DollarRateType, DolarApiQuote]:
        nonlocal calls
        calls += 1
        return {"mep": DolarApiQuote("USD", "mep", Decimal("1190.5000"), Decimal("1195.2500"), now)}

    monkeypatch.setattr(
        rates_repository,
        "upsert_daily_rate",
        lambda _s, **kw: ExchangeRate(id_cotizacion=1, **kw),
    )
    session = Session()
    monkeypatch.setattr(session, "commit", lambda: None)

    # Act: query twice within the 300s TTL window (t=100s and t=220s).
    first = rates_service.get_current_rate(
        session, tipo="mep", fetcher=_fetcher, cache=cache, ttl_seconds=300
    )
    monotonic_now[0] = 220.0
    second = rates_service.get_current_rate(
        session, tipo="mep", fetcher=_fetcher, cache=cache, ttl_seconds=300
    )

    # Assert: DolarAPI is queried once and the second read comes from TTL cache.
    assert calls == 1
    assert first.source == "dolarapi" and first.is_fallback is False
    assert second.source == "cache" and second.is_fallback is False
    assert second.venta == Decimal("1195.2500")


def test_get_current_rate_falls_back_to_latest_db_snapshot_when_dolarapi_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange: DolarAPI fails while PostgreSQL holds yesterday's saved MEP snapshot.
    saved = ExchangeRate(
        id_cotizacion=7,
        fecha=date(2026, 12, 10),
        moneda="USD",
        tipo="mep",
        compra=Decimal("1180.0000"),
        venta=Decimal("1185.7500"),
        fuente="dolarapi",
        actualizado_en=ensure_aware_art(datetime(2026, 12, 10, 20, 0, tzinfo=UTC)),
    )
    monkeypatch.setattr(rates_repository, "get_latest_rate", lambda _s, **_kw: saved)

    def _failing_fetcher() -> dict[DollarRateType, DolarApiQuote]:
        raise DolarApiError("Simulated timeout")

    # Act: request current MEP quote while DolarAPI is down.
    quote = rates_service.get_current_rate(
        Session(), tipo="mep", fetcher=_failing_fetcher, cache=RateTtlCache(), ttl_seconds=300
    )

    # Assert: returns the last persisted snapshot flagged as DB fallback.
    assert quote.source == "db_fallback" and quote.is_fallback is True
    assert quote.fecha == date(2026, 12, 10)
    assert quote.venta == Decimal("1185.7500")


def test_create_investment_derives_exact_decimal_rate_when_omitted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange: repeating quotient (100000 / 83.33 = 1200.0480019...) verifies exact Decimal math.
    now = ensure_aware_art(datetime(2026, 12, 11, 18, 0, tzinfo=UTC))
    monkeypatch.setattr(clock, "now_art", lambda: now)
    monkeypatch.setattr(
        investments_repository,
        "create_investment",
        lambda _s, **kw: Investment(id_inversion=1, **kw),
    )
    session = Session()
    monkeypatch.setattr(session, "commit", lambda: None)

    # Act: create USD purchase omitting `cotizacion` and `fecha`.
    inv = investments_service.create_investment(
        session, tipo="compra_usd", monto_ars=Decimal("100000.00"), monto_usd=Decimal("83.33")
    )

    # Assert: rate rounds HALF_UP to 4 decimals and omitted date defaults to today ART.
    assert inv.fecha == date(2026, 12, 11)
    assert inv.cotizacion == Decimal("1200.0480")


def test_get_current_rate_singleflight_prevents_duplicate_upstream_fetches(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange: 4 concurrent callers hit a cold cache while upstream fetch takes a short moment.
    now = ensure_aware_art(datetime(2026, 12, 11, 15, 0, tzinfo=UTC))
    monkeypatch.setattr(clock, "now_art", lambda: now)
    cache = RateTtlCache(time_fn=lambda: 100.0)
    calls = 0
    calls_lock = threading.Lock()
    barrier = threading.Barrier(4)

    def _slow_fetcher() -> dict[DollarRateType, DolarApiQuote]:
        nonlocal calls
        with calls_lock:
            calls += 1
        threading.Event().wait(0.05)
        return {"mep": DolarApiQuote("USD", "mep", Decimal("1190.0000"), Decimal("1195.0000"), now)}

    monkeypatch.setattr(
        rates_repository,
        "upsert_daily_rate",
        lambda _s, **kw: ExchangeRate(id_cotizacion=1, **kw),
    )

    # Patch commit once on the main thread (pytest's monkeypatch registry is not thread-safe).
    monkeypatch.setattr(Session, "commit", lambda _self: None)

    def _worker() -> rates_service.RateQuote:
        session = Session()
        barrier.wait()
        return rates_service.get_current_rate(
            session, tipo="mep", fetcher=_slow_fetcher, cache=cache, ttl_seconds=300
        )

    # Act: run 4 concurrent requests simultaneously against the shared cold cache.
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = [future.result() for future in [pool.submit(_worker) for _ in range(4)]]

    # Assert: upstream fetcher ran exactly once; 1 live result and 3 cache hits returned.
    assert calls == 1
    assert all(r.venta == Decimal("1195.0000") for r in results)
    assert sum(1 for r in results if r.source == "dolarapi") == 1
    assert sum(1 for r in results if r.source == "cache") == 3
