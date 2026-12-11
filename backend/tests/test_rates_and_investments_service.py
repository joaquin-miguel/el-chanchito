"""Seed AAA tests for T3.3 rates (TTL cache + DB fallback) and investments Decimal rules."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from sqlalchemy.orm import Session

from core import clock
from core.clock import ensure_aware_art
from modules.investments import repository as investments_repository
from modules.investments import service as investments_service
from modules.investments.models import Investment, InvestmentType
from modules.rates import repository as rates_repository
from modules.rates import service as rates_service
from modules.rates.client import DolarApiError, DolarApiQuote
from modules.rates.models import DollarRateType, ExchangeRate, RateCurrency
from modules.rates.service import RateTtlCache


def test_get_current_rate_uses_ttl_cache_within_window(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange: deterministic ART date, monotonic clock, and fake DolarAPI fetcher counting calls.
    fixed_now = ensure_aware_art(datetime(2026, 12, 11, 15, 0, tzinfo=UTC))
    monkeypatch.setattr(clock, "now_art", lambda: fixed_now)

    monotonic_time = [100.0]
    cache = RateTtlCache(time_fn=lambda: monotonic_time[0])
    fetch_calls = 0

    def _fake_fetcher() -> dict[DollarRateType, DolarApiQuote]:
        nonlocal fetch_calls
        fetch_calls += 1
        return {
            "mep": DolarApiQuote(
                moneda="USD",
                tipo="mep",
                compra=Decimal("1190.5000"),
                venta=Decimal("1195.2500"),
                actualizado_en=fixed_now,
            ),
        }

    def _fake_upsert(
        _session: Session,
        *,
        fecha: date,
        moneda: RateCurrency,
        tipo: DollarRateType,
        compra: Decimal | None,
        venta: Decimal,
        fuente: str,
        actualizado_en: datetime,
    ) -> ExchangeRate:
        return ExchangeRate(
            id_cotizacion=1,
            fecha=fecha,
            moneda=moneda,
            tipo=tipo,
            compra=compra,
            venta=venta,
            fuente=fuente,
            actualizado_en=actualizado_en,
        )

    monkeypatch.setattr(rates_repository, "upsert_daily_rate", _fake_upsert)
    session = Session()
    monkeypatch.setattr(session, "commit", lambda: None)

    # Act: call twice within the 300-second TTL window (t=100s and t=220s).
    first = rates_service.get_current_rate(
        session,
        tipo="mep",
        fetcher=_fake_fetcher,
        cache=cache,
        ttl_seconds=300,
    )
    monotonic_time[0] = 220.0
    second = rates_service.get_current_rate(
        session,
        tipo="mep",
        fetcher=_fake_fetcher,
        cache=cache,
        ttl_seconds=300,
    )

    # Assert: upstream provider is hit only once and the second read comes from TTL cache.
    assert fetch_calls == 1
    assert first.source == "dolarapi"
    assert first.is_fallback is False
    assert second.source == "cache"
    assert second.is_fallback is False
    assert second.venta == Decimal("1195.2500")


def test_get_current_rate_falls_back_to_latest_db_snapshot_when_dolarapi_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange: DolarAPI raises an error while PostgreSQL holds yesterday's saved MEP snapshot.
    saved_snapshot = ExchangeRate(
        id_cotizacion=7,
        fecha=date(2026, 12, 10),
        moneda="USD",
        tipo="mep",
        compra=Decimal("1180.0000"),
        venta=Decimal("1185.7500"),
        fuente="dolarapi",
        actualizado_en=ensure_aware_art(datetime(2026, 12, 10, 20, 0, tzinfo=UTC)),
    )

    def _failing_fetcher() -> dict[DollarRateType, DolarApiQuote]:
        raise DolarApiError("Simulated network timeout")

    monkeypatch.setattr(
        rates_repository,
        "get_latest_rate",
        lambda _session, *, moneda, tipo: saved_snapshot,
    )
    session = Session()
    empty_cache = RateTtlCache()

    # Act: request current MEP quote while DolarAPI is unreachable.
    quote = rates_service.get_current_rate(
        session,
        tipo="mep",
        fetcher=_failing_fetcher,
        cache=empty_cache,
        ttl_seconds=300,
    )

    # Assert: service responds gracefully with the persisted snapshot flagged as DB fallback.
    assert quote.source == "db_fallback"
    assert quote.is_fallback is True
    assert quote.fecha == date(2026, 12, 10)
    assert quote.venta == Decimal("1185.7500")
    assert quote.compra == Decimal("1180.0000")


def test_create_investment_derives_exact_decimal_rate_when_omitted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange: repeating quotient (100000 / 83.33 = 1200.0480019...) tests exact Decimal rounding.
    fixed_now = ensure_aware_art(datetime(2026, 12, 11, 18, 0, tzinfo=UTC))
    monkeypatch.setattr(clock, "now_art", lambda: fixed_now)

    def _fake_create_investment(
        _session: Session,
        *,
        fecha: date,
        tipo: InvestmentType,
        monto_ars: Decimal,
        monto_usd: Decimal,
        cotizacion: Decimal,
    ) -> Investment:
        return Investment(
            id_inversion=1,
            fecha=fecha,
            tipo=tipo,
            monto_ars=monto_ars,
            monto_usd=monto_usd,
            cotizacion=cotizacion,
        )

    monkeypatch.setattr(investments_repository, "create_investment", _fake_create_investment)
    session = Session()
    committed = False

    def _fake_commit() -> None:
        nonlocal committed
        committed = True

    monkeypatch.setattr(session, "commit", _fake_commit)

    # Act: create a USD purchase omitting `cotizacion` and `fecha`.
    investment = investments_service.create_investment(
        session,
        tipo="compra_usd",
        monto_ars=Decimal("100000.00"),
        monto_usd=Decimal("83.33"),
    )

    # Assert: implied rate is rounded with exact ROUND_HALF_UP to 4 decimals and dated today ART.
    assert investment.fecha == date(2026, 12, 11)
    assert investment.tipo == "compra_usd"
    assert investment.cotizacion == Decimal("1200.0480")
    assert committed is True
