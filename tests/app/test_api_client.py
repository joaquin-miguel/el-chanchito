"""Unit tests for ``ChanchitoApiClient`` using ``httpx2.MockTransport`` (no network/DB)."""

from datetime import date
from decimal import Decimal

import httpx2
import pytest

from app.api_client import ApiClientError, ChanchitoApiClient

BASE_URL = "http://127.0.0.1:8000"
FAKE_TOKEN = "fake-unit-test-value"  # noqa: S105 - dummy value for mocked transport


def _make_client(handler: object) -> ChanchitoApiClient:
    return ChanchitoApiClient(
        base_url=BASE_URL,
        api_token=FAKE_TOKEN,
        transport=httpx2.MockTransport(handler),  # type: ignore[arg-type]
    )


class TestApiClient:
    def test_sends_bearer_token_and_parses_summary(self) -> None:
        captured_auth: list[str | None] = []

        def handler(request: httpx2.Request) -> httpx2.Response:
            captured_auth.append(request.headers.get("authorization"))
            assert request.url.path == "/api/v1/summary"
            assert request.url.params.get("month") == "2026-11"
            return httpx2.Response(
                200,
                json={
                    "month": "2026-11-01",
                    "income_ars": "1000000.00",
                    "income_usd": "0.00",
                    "fixed_expenses": "300000.00",
                    "variable_expenses": "15000.00",
                    "installments": "33.34",
                    "total_expenses": "315033.34",
                    "balance_ars": "684966.66",
                    "installment_items": [],
                },
            )

        summary = _make_client(handler).get_monthly_summary(month=date(2026, 11, 1))

        assert captured_auth == [f"Bearer {FAKE_TOKEN}"]
        assert summary.balance_ars == Decimal("684966.66")

    def test_creates_variable_expense_sending_amount_as_string(self) -> None:
        def handler(request: httpx2.Request) -> httpx2.Response:
            assert request.method == "POST"
            assert request.url.path == "/api/v1/expenses/variable"
            assert b'"amount":"2500.50"' in request.content.replace(b" ", b"")
            return httpx2.Response(
                201,
                json={
                    "id": 1,
                    "occurred_on": "2026-11-26",
                    "concept": "Café",
                    "category_id": 3,
                    "category": "Comida",
                    "amount": "2500.50",
                    "created_at": "2026-11-26T20:00:00-03:00",
                },
            )

        created = _make_client(handler).create_variable_expense(
            amount="2500.50",
            category="Comida",
            occurred_on=date(2026, 11, 26),
            concept="Café",
        )

        assert created.id == 1
        assert created.amount == Decimal("2500.50")

    def test_translates_401_into_clear_auth_message(self) -> None:
        def handler(_request: httpx2.Request) -> httpx2.Response:
            return httpx2.Response(401, json={"detail": "Token inválido"})

        with pytest.raises(ApiClientError, match="autenticación") as exc_info:
            _make_client(handler).get_categories()

        assert exc_info.value.status_code == 401

    def test_translates_422_pydantic_errors_into_readable_spanish(self) -> None:
        def handler(_request: httpx2.Request) -> httpx2.Response:
            return httpx2.Response(
                422,
                json={
                    "detail": [
                        {
                            "loc": ["body", "amount"],
                            "msg": "Input should be greater than Decimal('0')",
                        }
                    ]
                },
            )

        with pytest.raises(ApiClientError, match="monto") as exc_info:
            _make_client(handler).create_variable_expense(
                amount="-10", category="Comida", occurred_on=date(2026, 11, 26)
            )

        assert exc_info.value.status_code == 422

    def test_translates_connection_error_when_api_is_down(self) -> None:
        def handler(request: httpx2.Request) -> httpx2.Response:
            raise httpx2.ConnectError("Connection refused", request=request)

        with pytest.raises(ApiClientError, match="No se pudo conectar"):
            _make_client(handler).get_categories()

    def test_translates_timeout_error_with_cold_start_hint(self) -> None:
        def handler(request: httpx2.Request) -> httpx2.Response:
            raise httpx2.ReadTimeout("Timed out", request=request)

        with pytest.raises(ApiClientError, match="tardó demasiado"):
            _make_client(handler).get_categories()

    def test_delete_handles_204_no_content_without_parsing_json(self) -> None:
        def handler(request: httpx2.Request) -> httpx2.Response:
            assert request.method == "DELETE"
            assert request.url.path == "/api/v1/expenses/variable/42"
            return httpx2.Response(204)

        _make_client(handler).delete_variable_expense(42)
