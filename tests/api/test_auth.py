"""Authentication tests for the single-point Bearer token guard."""

from fastapi.testclient import TestClient


class TestBearerAuth:
    def test_missing_token_returns_401(self, unauthenticated_client: TestClient) -> None:
        response = unauthenticated_client.get("/api/v1/categories")

        assert response.status_code == 401
        assert response.headers.get("www-authenticate") == "Bearer"

    def test_invalid_token_returns_401(self, unauthenticated_client: TestClient) -> None:
        response = unauthenticated_client.post(
            "/api/v1/expenses/variable",
            json={"amount": "1000.00", "category": "Comida"},
            headers={"Authorization": "Bearer token-incorrecto"},
        )

        assert response.status_code == 401
        assert response.headers.get("www-authenticate") == "Bearer"

    def test_valid_token_allows_access(self, client: TestClient) -> None:
        response = client.get("/api/v1/categories")

        assert response.status_code == 200

    def test_health_stays_public_without_token(self, unauthenticated_client: TestClient) -> None:
        response = unauthenticated_client.get("/health")

        assert response.status_code == 200
        assert response.json() == {"status": "ok", "database": "ok"}
