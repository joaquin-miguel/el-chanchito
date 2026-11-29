"""End-to-end API tests for ``/api/v1/settings/budget-rule``."""

from fastapi.testclient import TestClient


class TestBudgetRuleApi:
    def test_get_returns_default_50_30_20(self, client: TestClient) -> None:
        response = client.get("/api/v1/settings/budget-rule")

        assert response.status_code == 200
        assert response.json() == {"committed_pct": 50, "variable_pct": 30, "savings_pct": 20}

    def test_put_persists_custom_rule(self, client: TestClient) -> None:
        payload = {"committed_pct": 60, "variable_pct": 25, "savings_pct": 15}

        updated = client.put("/api/v1/settings/budget-rule", json=payload)
        fetched = client.get("/api/v1/settings/budget-rule")

        assert updated.status_code == 200
        assert updated.json() == payload
        assert fetched.json() == payload

    def test_put_rejects_rule_not_summing_to_100(self, client: TestClient) -> None:
        response = client.put(
            "/api/v1/settings/budget-rule",
            json={"committed_pct": 50, "variable_pct": 30, "savings_pct": 30},
        )

        assert response.status_code == 422
