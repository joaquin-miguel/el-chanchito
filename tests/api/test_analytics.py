"""API tests for ``/api/v1/analytics/*`` endpoints backed by dbt marts."""

from fastapi.testclient import TestClient


class TestAnalyticsEndpoints:
    def test_savings_evolution_returns_list_and_supports_year_filter(
        self, client: TestClient
    ) -> None:
        all_rows = client.get("/api/v1/analytics/savings-evolution")
        future_year = client.get("/api/v1/analytics/savings-evolution", params={"year": 2099})

        assert all_rows.status_code == 200
        assert isinstance(all_rows.json(), list)
        assert future_year.status_code == 200
        assert future_year.json() == []

    def test_expenses_by_category_supports_year_and_month_filters(self, client: TestClient) -> None:
        all_cats = client.get("/api/v1/analytics/expenses-by-category")
        by_month = client.get("/api/v1/analytics/expenses-by-category", params={"month": "2099-01"})
        bad_month = client.get(
            "/api/v1/analytics/expenses-by-category", params={"month": "invalido"}
        )

        assert all_cats.status_code == 200
        assert isinstance(all_cats.json(), list)
        assert by_month.status_code == 200
        assert by_month.json() == []
        assert bad_month.status_code == 422

    def test_committed_installments_returns_schedule(self, client: TestClient) -> None:
        response = client.get("/api/v1/analytics/committed-installments")

        assert response.status_code == 200
        assert isinstance(response.json(), list)

    def test_monthly_expenses_history_supports_year_and_excel_toggle(
        self, client: TestClient
    ) -> None:
        all_rows = client.get("/api/v1/analytics/monthly-expenses-history")
        app_only = client.get(
            "/api/v1/analytics/monthly-expenses-history",
            params={"include_excel": "false"},
        )
        future_year = client.get(
            "/api/v1/analytics/monthly-expenses-history",
            params={"year": 2099},
        )

        assert all_rows.status_code == 200
        assert isinstance(all_rows.json(), list)
        assert app_only.status_code == 200
        assert all(row["source"] == "app" for row in app_only.json())
        assert future_year.status_code == 200
        assert future_year.json() == []
