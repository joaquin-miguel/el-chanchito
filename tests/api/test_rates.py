"""HTTP integration tests for ``/api/v1/rates`` and ``/api/v1/settings/reference-rate``."""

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
        "compra": 1130.0,
        "venta": 1138.5,
        "fechaActualizacion": "2026-11-29T12:00:00.000Z",
    },
    {
        "moneda": "USD",
        "casa": "blue",
        "compra": 1155.0,
        "venta": 1175.0,
        "fechaActualizacion": "2026-11-29T12:00:00.000Z",
    },
]


def _build_rates_client(db_session: Session, transport: httpx2.BaseTransport) -> TestClient:
    app = create_app()
    token = get_settings().api_token.get_secret_value()

    def _override_session() -> Iterator[Session]:
        yield db_session

    def _override_dolarapi() -> DolarApiClient:
        return DolarApiClient("https://dolarapi.test", transport=transport)

    app.dependency_overrides[get_session] = _override_session
    app.dependency_overrides[get_dolarapi_client] = _override_dolarapi
    return TestClient(app, headers={"Authorization": f"Bearer {token}"})


def _ok_transport(request: httpx2.Request) -> httpx2.Response:
    if request.url.path == "/v1/dolares":
        return httpx2.Response(200, text=json.dumps(MOCK_DOLARES))
    if request.url.path == "/v1/cotizaciones":
        return httpx2.Response(200, text="[]")
    return httpx2.Response(404)


def _down_transport(request: httpx2.Request) -> httpx2.Response:
    raise httpx2.ConnectError("offline", request=request)


class TestRatesEndpoints:
    def test_get_rates_returns_snapshot_with_reference_quote(self, db_session: Session) -> None:
        with _build_rates_client(db_session, httpx2.MockTransport(_ok_transport)) as client:
            response = client.get("/api/v1/rates")

        assert response.status_code == 200
        body = response.json()
        assert body["reference_type"] == "mep"
        assert body["is_stale"] is False
        assert body["reference_rate"]["sell"] == "1138.5000"
        assert len(body["rates"]) == 2

    def test_get_rates_returns_503_when_api_down_and_no_history(self, db_session: Session) -> None:
        with _build_rates_client(db_session, httpx2.MockTransport(_down_transport)) as client:
            response = client.get("/api/v1/rates")

        assert response.status_code == 503
        assert "DolarAPI" in response.json()["detail"]

    def test_reference_rate_setting_get_put_and_validation(self, db_session: Session) -> None:
        with _build_rates_client(db_session, httpx2.MockTransport(_ok_transport)) as client:
            initial = client.get("/api/v1/settings/reference-rate")
            assert initial.status_code == 200
            assert initial.json() == {"reference_type": "mep"}

            updated = client.put(
                "/api/v1/settings/reference-rate",
                json={"reference_type": "blue"},
            )
            assert updated.status_code == 200
            assert updated.json() == {"reference_type": "blue"}

            rates_resp = client.get("/api/v1/rates")
            assert rates_resp.status_code == 200
            assert rates_resp.json()["reference_type"] == "blue"
            assert rates_resp.json()["reference_rate"]["sell"] == "1175.0000"

            invalid = client.put(
                "/api/v1/settings/reference-rate",
                json={"reference_type": "inexistente"},
            )
            assert invalid.status_code == 422
