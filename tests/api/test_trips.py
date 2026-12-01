"""HTTP integration tests for ``/api/v1/trips`` endpoints."""

import json
from collections.abc import Iterator

import httpx2
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from api.main import create_app
from api.routers.rates import get_dolarapi_client
from core.config import get_settings
from core.db import get_session
from services.dolarapi_client import DolarApiClient

MOCK_DOLARES = [
    {
        "moneda": "USD",
        "casa": "bolsa",
        "compra": 1640.0,
        "venta": 1660.0,
        "fechaActualizacion": "2026-11-29T12:00:00.000Z",
    },
    {
        "moneda": "USD",
        "casa": "oficial",
        "compra": 1570.0,
        "venta": 1620.0,
        "fechaActualizacion": "2026-11-29T12:00:00.000Z",
    },
]

MOCK_COTIZACIONES = [
    {
        "moneda": "BRL",
        "casa": "oficial",
        "compra": 285.0,
        "venta": 290.0,
        "fechaActualizacion": "2026-11-29T12:00:00.000Z",
    },
]


def _build_trips_client(db_session: Session) -> TestClient:
    app = create_app()
    token = get_settings().api_token.get_secret_value()

    def _handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path == "/v1/dolares":
            return httpx2.Response(200, text=json.dumps(MOCK_DOLARES))
        if request.url.path == "/v1/cotizaciones":
            return httpx2.Response(200, text=json.dumps(MOCK_COTIZACIONES))
        return httpx2.Response(404)

    def _override_session() -> Iterator[Session]:
        yield db_session

    def _override_dolarapi() -> DolarApiClient:
        return DolarApiClient("https://dolarapi.test", transport=httpx2.MockTransport(_handler))

    app.dependency_overrides[get_session] = _override_session
    app.dependency_overrides[get_dolarapi_client] = _override_dolarapi
    return TestClient(app, headers={"Authorization": f"Bearer {token}"})


class TestTripsApi:
    def test_trip_crud_items_and_rates_endpoint_stays_mep_oficial_only(
        self, db_session: Session
    ) -> None:
        with _build_trips_client(db_session) as client:
            created = client.post(
                "/api/v1/trips",
                json={
                    "name": "Brasil 2027",
                    "destination": "Florianópolis",
                    "start_date": "2027-02-10",
                },
            )
            assert created.status_code == 201
            trip_id = created.json()["id"]

            item = client.post(
                f"/api/v1/trips/{trip_id}/items",
                json={
                    "category": "Alojamiento",
                    "concept": "Posada 7 noches",
                    "amount": "2000.00",
                    "currency": "BRL",
                    "status": "estimado",
                },
            )
            assert item.status_code == 201
            item_id = item.json()["id"]
            assert item.json()["amount_ars"] == "580000.00"

            summary = client.get(f"/api/v1/trips/{trip_id}/summary")
            assert summary.status_code == 200
            assert summary.json()["total_ars"] == "580000.00"

            # Verify /api/v1/rates returns USD MEP/Oficial + regional quotes (no blue/ccl/etc.).
            rates_resp = client.get("/api/v1/rates")
            assert rates_resp.status_code == 200
            returned_keys = {(r["currency"], r["kind"]) for r in rates_resp.json()["rates"]}
            assert returned_keys == {("USD", "mep"), ("USD", "oficial"), ("BRL", "oficial")}

            patched = client.patch(
                f"/api/v1/trips/{trip_id}/items/{item_id}/status",
                json={"status": "pagado"},
            )
            assert patched.status_code == 200
            assert patched.json()["status"] == "pagado"

            assert client.delete(f"/api/v1/trips/{trip_id}/items/{item_id}").status_code == 204
            assert client.delete(f"/api/v1/trips/{trip_id}").status_code == 204
            assert client.get(f"/api/v1/trips/{trip_id}/summary").status_code == 404

    def test_rejects_invalid_trip_and_item_payloads(self, db_session: Session) -> None:
        with _build_trips_client(db_session) as client:
            bad_dates = client.post(
                "/api/v1/trips",
                json={
                    "name": "Malas fechas",
                    "destination": "Salta",
                    "start_date": "2027-05-10",
                    "end_date": "2027-05-01",
                },
            )
            assert bad_dates.status_code == 422

            trip_id = client.post(
                "/api/v1/trips",
                json={"name": "Salta", "destination": "Salta", "start_date": "2027-05-10"},
            ).json()["id"]

            bad_ars_tc = client.post(
                f"/api/v1/trips/{trip_id}/items",
                json={
                    "category": "Bus",
                    "concept": "Micro",
                    "amount": "50000.00",
                    "currency": "ARS",
                    "manual_exchange_rate": "1000.0000",
                },
            )
            assert bad_ars_tc.status_code == 422

            float_amount = client.post(
                f"/api/v1/trips/{trip_id}/items",
                json={
                    "category": "Actividades",
                    "concept": "Museo",
                    "amount": 15000.5,
                    "currency": "ARS",
                },
            )
            assert float_amount.status_code == 422
