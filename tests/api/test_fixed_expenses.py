"""End-to-end API tests for fixed expenses endpoints (/api/v1/expenses/fixed)."""

from fastapi.testclient import TestClient


class TestFixedExpensesApi:
    def test_full_lifecycle_create_list_update_and_close(self, client: TestClient) -> None:
        created = client.post(
            "/api/v1/expenses/fixed",
            json={
                "concept": "Plan celular",
                "category": "Servicios",
                "amount": "15000.00",
                "valid_from": "2026-01-01",
            },
        )
        assert created.status_code == 201
        first_id = created.json()["id"]
        assert created.json()["valid_to"] is None

        listed = client.get("/api/v1/expenses/fixed")
        assert listed.status_code == 200
        assert len(listed.json()) == 1

        updated = client.put(
            f"/api/v1/expenses/fixed/{first_id}/amount",
            json={"new_amount": "18500.00", "effective_from": "2026-12-01"},
        )
        assert updated.status_code == 200
        second_id = updated.json()["id"]
        assert second_id != first_id
        assert updated.json()["amount"] == "18500.00"

        closed = client.patch(
            f"/api/v1/expenses/fixed/{second_id}/close",
            json={"valid_to": "2026-12-31"},
        )
        assert closed.status_code == 200
        assert closed.json()["valid_to"] == "2026-12-31"

    def test_returns_422_on_overlapping_fixed_expense(self, client: TestClient) -> None:
        payload = {
            "concept": "Spotify",
            "category": "Suscripciones",
            "amount": "5000.00",
            "valid_from": "2026-01-01",
        }
        assert client.post("/api/v1/expenses/fixed", json=payload).status_code == 201

        duplicate = client.post("/api/v1/expenses/fixed", json=payload)

        assert duplicate.status_code == 422
        assert "superpone" in duplicate.json()["detail"]

    def test_returns_404_when_id_does_not_exist(self, client: TestClient) -> None:
        response = client.put(
            "/api/v1/expenses/fixed/999999/amount",
            json={"new_amount": "10000.00", "effective_from": "2026-12-01"},
        )

        assert response.status_code == 404
