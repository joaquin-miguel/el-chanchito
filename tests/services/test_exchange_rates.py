"""Tests for DolarAPI client, TTL cache, daily UPSERT persistence and DB fallback."""

import json
from decimal import Decimal

import httpx2
import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from core.exceptions import ExchangeRatesUnavailableError
from domain.enums import ReferenceDollarType
from repositories.models import ExchangeRate
from services import exchange_rates as rates_service
from services import settings as settings_service
from services.dolarapi_client import DolarApiClient

D = Decimal

SAMPLE_DOLARES: list[dict[str, object]] = [
    {
        "moneda": "USD",
        "casa": "oficial",
        "nombre": "Oficial",
        "compra": 1005.5,
        "venta": 1045.5,
        "fechaActualizacion": "2026-11-29T12:00:00.000Z",
    },
    {
        "moneda": "USD",
        "casa": "blue",
        "nombre": "Blue",
        "compra": 1150,
        "venta": 1170,
        "fechaActualizacion": "2026-11-29T12:00:00.000Z",
    },
    {
        "moneda": "USD",
        "casa": "bolsa",
        "nombre": "Bolsa",
        "compra": 1135.25,
        "venta": 1138.75,
        "fechaActualizacion": "2026-11-29T12:00:00.000Z",
    },
    {
        "moneda": "USD",
        "casa": "contadoconliqui",
        "nombre": "CCL",
        "compra": 1160.1,
        "venta": 1164.9,
        "fechaActualizacion": "2026-11-29T12:00:00.000Z",
    },
    {
        "moneda": "USD",
        "casa": "tarjeta",
        "nombre": "Tarjeta",
        "compra": None,
        "venta": 1672.8,
        "fechaActualizacion": "2026-11-29T12:00:00.000Z",
    },
]

SAMPLE_COTIZACIONES: list[dict[str, object]] = [
    {
        "moneda": "EUR",
        "casa": "oficial",
        "nombre": "Euro",
        "compra": 1080.0,
        "venta": 1140.5,
        "fechaActualizacion": "2026-11-29T12:00:00.000Z",
    },
    {
        "moneda": "BRL",
        "casa": "oficial",
        "nombre": "Real",
        "compra": 175.0,
        "venta": 195.25,
        "fechaActualizacion": "2026-11-29T12:00:00.000Z",
    },
]


def _make_mock_client(
    *,
    dolares: object = SAMPLE_DOLARES,
    cotizaciones: object = SAMPLE_COTIZACIONES,
    call_counter: list[str] | None = None,
) -> DolarApiClient:
    def _handler(request: httpx2.Request) -> httpx2.Response:
        if call_counter is not None:
            call_counter.append(request.url.path)
        if request.url.path == "/v1/dolares":
            return httpx2.Response(200, text=json.dumps(dolares))
        if request.url.path == "/v1/cotizaciones":
            return httpx2.Response(200, text=json.dumps(cotizaciones))
        return httpx2.Response(404)

    return DolarApiClient("https://dolarapi.test", transport=httpx2.MockTransport(_handler))


def _make_failing_client(*, status_code: int | None = None) -> DolarApiClient:
    def _handler(request: httpx2.Request) -> httpx2.Response:
        if status_code is not None:
            return httpx2.Response(status_code, text="upstream error")
        raise httpx2.ConnectError("network down", request=request)

    return DolarApiClient("https://dolarapi.test", transport=httpx2.MockTransport(_handler))


class TestExchangeRatesService:
    def test_fetches_parses_as_decimal_and_upserts_daily_snapshot(
        self, db_session: Session
    ) -> None:
        first_client = _make_mock_client()
        snapshot = rates_service.get_rates_snapshot(db_session, client=first_client)

        assert not snapshot.is_stale
        assert snapshot.reference_type == ReferenceDollarType.MEP
        assert snapshot.reference_rate is not None
        assert snapshot.reference_rate.sell == D("1138.7500")
        assert snapshot.reference_rate.buy == D("1135.2500")

        by_key = {(r.currency, r.kind): r for r in snapshot.rates}
        assert by_key[("USD", "ccl")].sell == D("1164.9000")
        assert by_key[("USD", "tarjeta")].buy is None
        assert by_key[("EUR", "oficial")].sell == D("1140.5000")
        assert by_key[("BRL", "oficial")].sell == D("195.2500")

        initial_count = db_session.scalar(select(func.count(ExchangeRate.id)))
        assert initial_count == 7

        # Re-fetching on the same day updates rows via UPSERT without creating duplicates.
        updated_dolares = [
            {**item, "venta": 1142.0} if item["casa"] == "bolsa" else item
            for item in SAMPLE_DOLARES
        ]
        refreshed = rates_service.get_rates_snapshot(
            db_session,
            client=_make_mock_client(dolares=updated_dolares),
            force_refresh=True,
        )
        assert refreshed.reference_rate is not None
        assert refreshed.reference_rate.sell == D("1142.0000")
        assert db_session.scalar(select(func.count(ExchangeRate.id))) == initial_count

    def test_in_memory_ttl_cache_avoids_redundant_http_calls(self, db_session: Session) -> None:
        calls: list[str] = []
        client = _make_mock_client(call_counter=calls)

        rates_service.get_rates_snapshot(db_session, client=client, cache_ttl_seconds=300)
        rates_service.get_rates_snapshot(db_session, client=client, cache_ttl_seconds=300)

        assert calls == ["/v1/dolares", "/v1/cotizaciones"]

    def test_falls_back_to_saved_snapshot_when_api_fails(self, db_session: Session) -> None:
        rates_service.get_rates_snapshot(db_session, client=_make_mock_client())
        rates_service.clear_rates_cache()

        for failing in (_make_failing_client(), _make_failing_client(status_code=503)):
            fallback = rates_service.get_rates_snapshot(db_session, client=failing)
            assert fallback.is_stale
            assert fallback.reference_rate is not None
            assert fallback.reference_rate.sell == D("1138.7500")

    def test_raises_unavailable_when_api_fails_and_db_is_empty(self, db_session: Session) -> None:
        with pytest.raises(ExchangeRatesUnavailableError, match="DolarAPI"):
            rates_service.get_rates_snapshot(db_session, client=_make_failing_client())

    def test_invalid_payload_triggers_fallback_without_corrupting_db(
        self, db_session: Session
    ) -> None:
        rates_service.get_rates_snapshot(db_session, client=_make_mock_client())
        rates_service.clear_rates_cache()

        def _bad_payload_handler(_request: httpx2.Request) -> httpx2.Response:
            return httpx2.Response(
                200,
                text=json.dumps([{"casa": "bolsa", "compra": 1000, "venta": -5}]),
            )

        bad_client = DolarApiClient(
            "https://dolarapi.test",
            transport=httpx2.MockTransport(_bad_payload_handler),
        )
        fallback = rates_service.get_rates_snapshot(db_session, client=bad_client)

        assert fallback.is_stale
        assert fallback.reference_rate is not None
        assert fallback.reference_rate.sell == D("1138.7500")

    def test_reference_rate_setting_persists_and_selects_matching_quote(
        self, db_session: Session
    ) -> None:
        assert settings_service.get_reference_rate_type(db_session) == ReferenceDollarType.MEP

        saved = settings_service.update_reference_rate_type(db_session, ReferenceDollarType.BLUE)
        assert saved == ReferenceDollarType.BLUE

        snapshot = rates_service.get_rates_snapshot(db_session, client=_make_mock_client())
        assert snapshot.reference_type == ReferenceDollarType.BLUE
        assert snapshot.reference_rate is not None
        assert snapshot.reference_rate.kind == "blue"
        assert snapshot.reference_rate.sell == D("1170.0000")
