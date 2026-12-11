"""Seed AAA HTTP tests for T1.2 login, JWT route protection, and refresh revocation after logout."""

from __future__ import annotations

import uuid
from collections.abc import Generator
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from core.clock import now_art
from core.config import get_settings
from core.db import get_db
from core.security import SlidingWindowRateLimiter, hash_password
from main import create_app
from modules.auth import repository
from modules.auth.dependencies import get_login_rate_limiter
from modules.auth.models import OWNER_ACCOUNT_SINGLETON_ID, OwnerAccount, RefreshSession
from modules.auth.router import REFRESH_COOKIE_NAME

TEST_USERNAME = "owner"
TEST_PASSWORD = "Chanchito#2026"
TEST_JWT_SECRET = "synthetic-test-jwt-secret-key-at-least-32-chars"


class _InMemoryAuthStore:
    """Isolated in-memory store backing `auth.repository` so tests never touch local PostgreSQL."""

    def __init__(self, owner: OwnerAccount) -> None:
        self.owner: OwnerAccount | None = owner
        self.sessions_by_hash: dict[str, RefreshSession] = {}

    def get_owner(self, _session: Session) -> OwnerAccount | None:
        return self.owner

    def create_refresh_session(
        self,
        _session: Session,
        *,
        owner_account_id: int,
        token_hash: str,
        expires_at: datetime,
        now: datetime,
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> RefreshSession:
        record = RefreshSession(
            id_refresh_session=uuid.uuid4(),
            owner_account_id=owner_account_id,
            token_hash=token_hash,
            expires_at=expires_at,
            revoked_at=None,
            replaced_by_session_id=None,
            user_agent=user_agent,
            ip_address=ip_address,
            created_at=now,
        )
        self.sessions_by_hash[token_hash] = record
        return record

    def get_refresh_session_by_hash(
        self,
        _session: Session,
        *,
        token_hash: str,
        for_update: bool = False,
    ) -> RefreshSession | None:
        _ = for_update
        return self.sessions_by_hash.get(token_hash)

    def revoke_refresh_session(
        self,
        _session: Session,
        *,
        refresh_session: RefreshSession,
        revoked_at: datetime,
        replaced_by_session_id: uuid.UUID | None = None,
    ) -> RefreshSession:
        refresh_session.revoked_at = revoked_at
        if replaced_by_session_id is not None:
            refresh_session.replaced_by_session_id = replaced_by_session_id
        return refresh_session

    def revoke_all_active_sessions(
        self,
        _session: Session,
        *,
        owner_account_id: int,
        revoked_at: datetime,
    ) -> int:
        revoked = 0
        for record in self.sessions_by_hash.values():
            if record.owner_account_id == owner_account_id and record.revoked_at is None:
                record.revoked_at = revoked_at
                revoked += 1
        return revoked


class _NoOpSession:
    """Minimal Session stand-in so `service` commits/rollbacks succeed without opening Postgres."""

    def commit(self) -> None:
        return None

    def rollback(self) -> None:
        return None


@pytest.fixture
def auth_store() -> _InMemoryAuthStore:
    """Create an isolated in-memory auth store seeded with the synthetic single owner."""
    now = now_art()
    owner = OwnerAccount(
        id_owner_account=OWNER_ACCOUNT_SINGLETON_ID,
        username=TEST_USERNAME,
        password_hash=hash_password(TEST_PASSWORD),
        created_at=now,
        updated_at=now,
    )
    return _InMemoryAuthStore(owner)


@pytest.fixture
def auth_client(
    monkeypatch: pytest.MonkeyPatch,
    auth_store: _InMemoryAuthStore,
) -> Generator[TestClient]:
    """Provide a FastAPI TestClient wired to an isolated in-memory owner and fresh rate limiter."""
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://test:test@localhost:5432/test")
    monkeypatch.setenv(
        "MIGRATIONS_DATABASE_URL",
        "postgresql+psycopg://test:test@localhost:5432/test",
    )
    monkeypatch.setenv("JWT_SECRET_KEY", TEST_JWT_SECRET)
    monkeypatch.setenv("ACCESS_TOKEN_EXPIRE_MINUTES", "15")
    monkeypatch.setenv("REFRESH_TOKEN_EXPIRE_DAYS", "30")
    monkeypatch.setenv("COOKIE_SECURE", "false")
    get_settings.cache_clear()

    monkeypatch.setattr(repository, "get_owner", auth_store.get_owner)
    monkeypatch.setattr(repository, "create_refresh_session", auth_store.create_refresh_session)
    monkeypatch.setattr(
        repository,
        "get_refresh_session_by_hash",
        auth_store.get_refresh_session_by_hash,
    )
    monkeypatch.setattr(repository, "revoke_refresh_session", auth_store.revoke_refresh_session)
    monkeypatch.setattr(
        repository,
        "revoke_all_active_sessions",
        auth_store.revoke_all_active_sessions,
    )

    app = create_app()
    rate_limiter = SlidingWindowRateLimiter()

    def _override_get_db() -> Generator[object]:
        yield _NoOpSession()

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_login_rate_limiter] = lambda: rate_limiter

    with TestClient(app) as client:
        yield client

    app.dependency_overrides.clear()
    get_settings.cache_clear()


def test_login_valid_credentials_returns_access_token_and_sets_httponly_cookie(
    auth_client: TestClient,
) -> None:
    # Arrange: prepare valid credentials for the configured single owner.
    credentials = {"username": TEST_USERNAME, "password": TEST_PASSWORD}

    # Act: authenticate via POST /api/v1/auth/login and verify the token on GET /api/v1/auth/me.
    login_response = auth_client.post("/api/v1/auth/login", json=credentials)
    login_body = login_response.json()
    me_response = auth_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {login_body['access_token']}"},
    )

    # Assert: login issues a Bearer JWT, sets an HttpOnly refresh cookie, and /me accepts the JWT.
    assert login_response.status_code == 200
    assert login_body["token_type"] == "bearer"
    assert login_body["expires_in"] == 900
    assert "refresh_token" not in login_body

    set_cookie_header = login_response.headers.get("set-cookie", "")
    assert f"{REFRESH_COOKIE_NAME}=" in set_cookie_header
    assert "HttpOnly" in set_cookie_header
    assert "Path=/api/v1/auth" in set_cookie_header
    assert "SameSite=lax" in set_cookie_header.replace("samesite=lax", "SameSite=lax")

    assert me_response.status_code == 200
    assert me_response.json()["username"] == TEST_USERNAME


def test_protected_me_without_token_returns_401(auth_client: TestClient) -> None:
    # Arrange: no Authorization header is attached to the request.

    # Act: call a protected route under /api/v1 without credentials.
    response = auth_client.get("/api/v1/auth/me")

    # Assert: the centralized /api/v1 dependency rejects the request with 401 Unauthorized.
    assert response.status_code == 401
    assert response.json()["code"] == "missing_access_token"
    assert response.headers.get("www-authenticate") == "Bearer"


def test_refresh_after_logout_returns_401(auth_client: TestClient) -> None:
    # Arrange: log in to obtain a refresh cookie, capture it, then revoke it via logout.
    login_response = auth_client.post(
        "/api/v1/auth/login",
        json={"username": TEST_USERNAME, "password": TEST_PASSWORD},
    )
    assert login_response.status_code == 200
    revoked_cookie = auth_client.cookies.get(REFRESH_COOKIE_NAME)
    assert revoked_cookie is not None

    logout_response = auth_client.post("/api/v1/auth/logout")
    assert logout_response.status_code == 204

    # Act: replay the previously issued (now revoked) refresh cookie against /api/v1/auth/refresh.
    auth_client.cookies.clear()
    auth_client.cookies.set(REFRESH_COOKIE_NAME, revoked_cookie, path="/api/v1/auth")
    refresh_response = auth_client.post("/api/v1/auth/refresh")

    # Assert: the revoked refresh session is rejected with 401 Unauthorized.
    assert refresh_response.status_code == 401
    assert refresh_response.json()["code"] == "refresh_token_revoked"


def test_refresh_reusing_rotated_token_revokes_all_active_sessions(
    auth_client: TestClient,
) -> None:
    # Arrange: log in (cookie 1) and rotate once via /refresh to obtain a newer active cookie 2.
    login_response = auth_client.post(
        "/api/v1/auth/login",
        json={"username": TEST_USERNAME, "password": TEST_PASSWORD},
    )
    assert login_response.status_code == 200
    rotated_out_cookie = auth_client.cookies.get(REFRESH_COOKIE_NAME)
    assert rotated_out_cookie is not None

    first_refresh = auth_client.post("/api/v1/auth/refresh")
    assert first_refresh.status_code == 200
    newest_active_cookie = auth_client.cookies.get(REFRESH_COOKIE_NAME)
    assert newest_active_cookie is not None
    assert newest_active_cookie != rotated_out_cookie

    # Act: replay the already-rotated cookie 1 (simulating a stolen token), then try cookie 2.
    # Clear the jar before each call so httpx2 sends only the exact cookie under test.
    auth_client.cookies.clear()
    auth_client.cookies.set(REFRESH_COOKIE_NAME, rotated_out_cookie, path="/api/v1/auth")
    replay_response = auth_client.post("/api/v1/auth/refresh")

    auth_client.cookies.clear()
    auth_client.cookies.set(REFRESH_COOKIE_NAME, newest_active_cookie, path="/api/v1/auth")
    follow_up_response = auth_client.post("/api/v1/auth/refresh")

    # Assert: replaying cookie 1 triggers reuse detection and invalidates cookie 2 as well.
    assert replay_response.status_code == 401
    assert replay_response.json()["code"] == "refresh_token_revoked"
    assert follow_up_response.status_code == 401
    assert follow_up_response.json()["code"] == "refresh_token_revoked"


def test_refresh_without_cookie_returns_401(auth_client: TestClient) -> None:
    # Arrange: ensure the client has no refresh cookie attached.
    auth_client.cookies.clear()

    # Act: call /api/v1/auth/refresh without a refresh cookie.
    response = auth_client.post("/api/v1/auth/refresh")

    # Assert: missing cookie is rejected cleanly with 401 Unauthorized.
    assert response.status_code == 401
    assert response.json()["code"] == "invalid_refresh_token"


def test_refresh_with_expired_session_returns_401(
    auth_client: TestClient,
    auth_store: _InMemoryAuthStore,
) -> None:
    # Arrange: log in to create a session, then expire its stored `expires_at` timestamp.
    login_response = auth_client.post(
        "/api/v1/auth/login",
        json={"username": TEST_USERNAME, "password": TEST_PASSWORD},
    )
    assert login_response.status_code == 200
    stored_session = next(iter(auth_store.sessions_by_hash.values()))
    stored_session.expires_at = now_art() - timedelta(minutes=1)

    # Act: attempt to refresh using the cookie belonging to the expired session.
    response = auth_client.post("/api/v1/auth/refresh")

    # Assert: expired session is rejected with 401 and marked revoked in storage.
    assert response.status_code == 401
    assert response.json()["code"] == "refresh_token_expired"
    assert stored_session.revoked_at is not None
