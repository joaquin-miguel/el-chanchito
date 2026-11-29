"""End-to-end API tests with FastAPI's TestClient against PostgreSQL (rolled back)."""

from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from core.clock import current_month
from repositories import categories as category_repo
from repositories.models import FixedExpense


class TestSystemAndDocs:
    def test_health_reports_ok_and_checks_database(self, client: TestClient) -> None:
        response = client.get("/health")

        assert response.status_code == 200
        assert response.json() == {"status": "ok", "database": "ok"}

    def test_swagger_docs_and_openapi_schema_are_available(self, client: TestClient) -> None:
        docs_response = client.get("/docs")
        schema_response = client.get("/openapi.json")

        assert docs_response.status_code == 200
        assert "Swagger UI" in docs_response.text
        assert schema_response.status_code == 200
        paths = schema_response.json()["paths"]
        assert "/health" in paths
        assert "/api/v1/categories" in paths
        assert "/api/v1/expenses/variable" in paths
        assert "/api/v1/incomes" in paths
        assert "/api/v1/installments" in paths
        assert "/api/v1/summary" in paths

    def test_cors_allows_local_streamlit_and_blocks_unknown_origins(
        self, client: TestClient
    ) -> None:
        allowed = client.get("/health", headers={"Origin": "http://localhost:8501"})
        blocked = client.get("/health", headers={"Origin": "https://evil.example.com"})

        assert allowed.headers.get("access-control-allow-origin") == "http://localhost:8501"
        assert "access-control-allow-origin" not in blocked.headers


class TestCategoriesEndpoint:
    def test_lists_seeded_categories(self, client: TestClient) -> None:
        response = client.get("/api/v1/categories")

        assert response.status_code == 200
        body = response.json()
        assert len(body) == 10
        assert "Comida" in {item["name"] for item in body}


class TestMovementsEndpoints:
    def test_create_variable_expense_minimal_with_numeric_string(self, client: TestClient) -> None:
        response = client.post(
            "/api/v1/expenses/variable",
            json={"amount": "2500.50", "category": "comida"},
        )

        assert response.status_code == 201
        body = response.json()
        assert body["id"] > 0
        assert body["amount"] == "2500.50"
        assert body["category"] == "Comida"
        assert body["concept"] is None

    def test_create_variable_expense_accepts_integer_amount(self, client: TestClient) -> None:
        response = client.post(
            "/api/v1/expenses/variable",
            json={
                "amount": 3000,
                "category": "Transporte",
                "concept": "SUBE",
                "occurred_on": "2026-11-24",
            },
        )

        assert response.status_code == 201
        assert response.json()["amount"] == "3000.00"
        assert response.json()["concept"] == "SUBE"

    def test_create_variable_expense_rejects_json_float(self, client: TestClient) -> None:
        response = client.post(
            "/api/v1/expenses/variable",
            json={"amount": 2500.5, "category": "Comida"},
        )

        assert response.status_code == 422
        assert "float" in response.text

    def test_create_variable_expense_returns_404_for_unknown_category(
        self, client: TestClient
    ) -> None:
        response = client.post(
            "/api/v1/expenses/variable",
            json={"amount": "1500.00", "category": "Inexistente"},
        )

        assert response.status_code == 404
        assert "Inexistente" in response.json()["detail"]

    def test_create_income_ars_and_usd(self, client: TestClient) -> None:
        ars = client.post(
            "/api/v1/incomes",
            json={
                "amount": "950000.00",
                "concept": "Sueldo noviembre",
                "kind": "sueldo",
                "occurred_on": "2026-11-01",
            },
        )
        usd = client.post(
            "/api/v1/incomes",
            json={
                "amount": "250.00",
                "concept": "Freelance",
                "kind": "otro",
                "currency": "USD",
                "occurred_on": "2026-11-10",
            },
        )

        assert ars.status_code == 201
        assert ars.json()["currency"] == "ARS"
        assert usd.status_code == 201
        assert usd.json()["currency"] == "USD"

    def test_create_income_rejects_invalid_kind(self, client: TestClient) -> None:
        response = client.post(
            "/api/v1/incomes",
            json={"amount": "1000.00", "concept": "Algo", "kind": "regalo"},
        )

        assert response.status_code == 422

    def test_create_installment_purchase_with_surcharge(self, client: TestClient) -> None:
        response = client.post(
            "/api/v1/installments",
            json={
                "concept": "Zapatillas",
                "category": "Compras",
                "total_amount": "100000.00",
                "installment_count": 6,
                "first_installment_month": "2026-12-10",
                "interest_rate_pct": "20",
                "purchase_date": "2026-11-24",
            },
        )

        assert response.status_code == 201
        body = response.json()
        assert body["first_installment_month"] == "2026-12-01"
        assert body["financed_total"] == "120000.00"

    def test_create_installment_purchase_returns_404_for_unknown_category(
        self, client: TestClient
    ) -> None:
        response = client.post(
            "/api/v1/installments",
            json={
                "concept": "Pasaje",
                "category": "Viajes",
                "total_amount": "100000.00",
                "installment_count": 3,
                "first_installment_month": "2026-12-01",
            },
        )

        assert response.status_code == 404

    def test_create_installment_purchase_rejects_infeasible_plan(self, client: TestClient) -> None:
        response = client.post(
            "/api/v1/installments",
            json={
                "concept": "Caramelo",
                "category": "Otros",
                "total_amount": "0.02",
                "installment_count": 3,
                "first_installment_month": "2026-12-01",
            },
        )

        assert response.status_code == 422


class TestSummaryEndpoint:
    def test_summary_without_month_defaults_to_current_month(self, client: TestClient) -> None:
        response = client.get("/api/v1/summary")

        assert response.status_code == 200
        body = response.json()
        assert body["month"] == current_month().isoformat()
        assert body["balance_ars"] == "0.00"

    def test_summary_combines_all_sources_for_requested_month(
        self, client: TestClient, db_session: Session
    ) -> None:
        # Insert one fixed expense directly in the test transaction.
        vivienda = category_repo.get_by_name(db_session, "Vivienda")
        assert vivienda is not None
        db_session.add(
            FixedExpense(
                concept="Alquiler",
                category_id=vivienda.id,
                amount=Decimal("300000.00"),
                valid_from=date(2026, 1, 1),
                valid_to=None,
            )
        )
        db_session.flush()

        # Register movements through the API itself.
        assert (
            client.post(
                "/api/v1/incomes",
                json={
                    "amount": "1000000.00",
                    "concept": "Sueldo",
                    "kind": "sueldo",
                    "occurred_on": "2026-11-01",
                },
            ).status_code
            == 201
        )
        assert (
            client.post(
                "/api/v1/expenses/variable",
                json={
                    "amount": "15000.00",
                    "category": "Comida",
                    "occurred_on": "2026-11-10",
                },
            ).status_code
            == 201
        )
        assert (
            client.post(
                "/api/v1/installments",
                json={
                    "concept": "Auriculares",
                    "category": "Compras",
                    "total_amount": "100.00",
                    "installment_count": 3,
                    "first_installment_month": "2026-11-01",
                },
            ).status_code
            == 201
        )

        response = client.get("/api/v1/summary", params={"month": "2026-11"})

        assert response.status_code == 200
        body = response.json()
        assert body["month"] == "2026-11-01"
        assert body["income_ars"] == "1000000.00"
        assert body["fixed_expenses"] == "300000.00"
        assert body["variable_expenses"] == "15000.00"
        assert body["installments"] == "33.34"
        assert body["total_expenses"] == "315033.34"
        assert body["balance_ars"] == "684966.66"
        assert len(body["installment_items"]) == 1
        assert body["installment_items"][0]["label"] == "1/3"

    def test_summary_accepts_full_iso_date_for_month(self, client: TestClient) -> None:
        response = client.get("/api/v1/summary", params={"month": "2026-11-24"})

        assert response.status_code == 200
        assert response.json()["month"] == "2026-11-01"

    @pytest.mark.parametrize("bad_month", ["noviembre", "2026-13", "2026/11", "26-11"])
    def test_summary_rejects_malformed_month(self, client: TestClient, bad_month: str) -> None:
        response = client.get("/api/v1/summary", params={"month": bad_month})

        assert response.status_code == 422


class TestListAndDeleteMovementsEndpoints:
    def test_lists_month_movements_and_deletes_returning_204(self, client: TestClient) -> None:
        expense_id = client.post(
            "/api/v1/expenses/variable",
            json={"amount": "4200.00", "category": "Comida", "occurred_on": "2026-11-15"},
        ).json()["id"]
        income_id = client.post(
            "/api/v1/incomes",
            json={
                "amount": "500000.00",
                "concept": "Sueldo",
                "kind": "sueldo",
                "occurred_on": "2026-11-01",
            },
        ).json()["id"]
        purchase_id = client.post(
            "/api/v1/installments",
            json={
                "concept": "Mochila",
                "category": "Compras",
                "total_amount": "60000.00",
                "installment_count": 3,
                "first_installment_month": "2026-11-01",
            },
        ).json()["id"]

        listed = client.get("/api/v1/movements", params={"month": "2026-11"})
        assert listed.status_code == 200
        assert len(listed.json()) == 3

        assert client.delete(f"/api/v1/expenses/variable/{expense_id}").status_code == 204
        assert client.delete(f"/api/v1/incomes/{income_id}").status_code == 204
        assert client.delete(f"/api/v1/installments/{purchase_id}").status_code == 204

        after = client.get("/api/v1/movements", params={"month": "2026-11"})
        assert after.json() == []

    def test_delete_unknown_movement_returns_404(self, client: TestClient) -> None:
        assert client.delete("/api/v1/expenses/variable/999999").status_code == 404
        assert client.delete("/api/v1/incomes/999999").status_code == 404
        assert client.delete("/api/v1/installments/999999").status_code == 404
