"""Seed AAA tests for T5.1 production hardening (secure cookies, bounded rate limit, proxy IPs)."""

from __future__ import annotations

import asyncio
from typing import cast

import pytest
from pydantic import ValidationError
from uvicorn._types import ASGIReceiveCallable, ASGISendCallable, HTTPScope, Scope
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from core.config import Settings
from core.errors import TooManyRequestsError
from core.security import SlidingWindowRateLimiter

SYNTHETIC_DB_URL = "postgresql+psycopg://chanchito_app:synthetic_pass@db:5432/el_chanchito"
SYNTHETIC_PROD_JWT_SECRET = "prod-synthetic-random-secret-key-at-least-32-chars"


def test_settings_production_requires_cookie_secure_and_allows_omitting_migrations_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange: isolate from any host env vars and disable reading the repository `.env` file.
    monkeypatch.delenv("MIGRATIONS_DATABASE_URL", raising=False)
    monkeypatch.delenv("COOKIE_SECURE", raising=False)

    # Act & Assert: insecure cookies are rejected in production, while secure cookies pass
    # without requiring `MIGRATIONS_DATABASE_URL` in least-privilege API runtime containers.
    with pytest.raises(ValidationError, match="COOKIE_SECURE"):
        Settings(
            _env_file=None,
            app_env="production",
            database_url=SYNTHETIC_DB_URL,
            jwt_secret_key=SYNTHETIC_PROD_JWT_SECRET,
            cookie_secure=False,
        )

    valid_settings = Settings(
        _env_file=None,
        app_env="production",
        database_url=SYNTHETIC_DB_URL,
        jwt_secret_key=SYNTHETIC_PROD_JWT_SECRET,
        cookie_secure=True,
    )
    assert valid_settings.cookie_secure is True
    assert valid_settings.migrations_database_url is None


def test_rate_limiter_prunes_expired_keys_and_bounds_capacity() -> None:
    # Arrange: configure a tiny bounded rate limiter with a deterministic manual clock.
    current_time = 0.0
    limiter = SlidingWindowRateLimiter(
        max_attempts=2,
        window_seconds=60.0,
        max_keys=2,
        clock=lambda: current_time,
    )

    # Act: lock out `ip-1` (2 failures), record 1 failure for `ip-2`, then add `ip-3` at capacity
    # (must evict non-blocked `ip-2` rather than locked-out `ip-1`). Finally advance past the
    # window so `check_allowed` sweeps expired keys without waiting for another failure.
    limiter.record_failure("203.0.113.1")
    limiter.record_failure("203.0.113.1")
    limiter.record_failure("203.0.113.2")
    current_time = 10.0
    limiter.record_failure("203.0.113.3")
    count_at_capacity = limiter.tracked_keys_count

    with pytest.raises(TooManyRequestsError) as locked_exc:
        limiter.check_allowed("203.0.113.1")

    current_time = 75.0
    limiter.check_allowed("203.0.113.99")
    count_after_sweep = limiter.tracked_keys_count

    # Assert: memory stays capped at `max_keys`, locked-out IP survives non-blocked eviction,
    # and expired keys are swept cleanly on subsequent reads.
    assert count_at_capacity == 2
    assert locked_exc.value.code == "login_rate_limited"
    assert count_after_sweep == 0


def test_proxy_headers_middleware_trusts_proxy_cidr_and_blocks_spoofed_client_ip() -> None:
    # Arrange: wrap a minimal ASGI app with uvicorn's ProxyHeadersMiddleware restricted to
    # Docker's internal bridge range (`172.16.0.0/12`), mirroring `--forwarded-allow-ips`.
    captured_clients: list[tuple[str, int] | None] = []

    async def capture_app(
        scope: Scope,
        receive: ASGIReceiveCallable,
        send: ASGISendCallable,
    ) -> None:
        _ = (receive, send)
        if scope["type"] == "http":
            captured_clients.append(scope.get("client"))

    middleware = ProxyHeadersMiddleware(capture_app, trusted_hosts="172.16.0.0/12")

    async def _noop_receive() -> dict[str, object]:
        return {"type": "http.request", "body": b"", "more_body": False}

    async def _noop_send(_message: object) -> None:
        return None

    def _http_scope(peer_ip: str, x_forwarded_for: bytes) -> HTTPScope:
        return {
            "type": "http",
            "asgi": {"version": "3.0", "spec_version": "2.3"},
            "http_version": "1.1",
            "method": "POST",
            "scheme": "http",
            "path": "/api/v1/auth/login",
            "raw_path": b"/api/v1/auth/login",
            "root_path": "",
            "query_string": b"",
            "headers": [(b"x-forwarded-for", x_forwarded_for)],
            "client": (peer_ip, 54321),
            "server": ("api", 8000),
        }

    # Act: invoke once via trusted Nginx peer (carrying a spoofed prefix + real client IP)
    # and once directly from an untrusted peer attempting to spoof `X-Forwarded-For`.
    trusted_scope = _http_scope("172.20.0.5", b"1.1.1.1, 203.0.113.42")
    untrusted_scope = _http_scope("198.51.100.7", b"1.1.1.1")

    async def _run() -> None:
        receive = cast(ASGIReceiveCallable, _noop_receive)
        send = cast(ASGISendCallable, _noop_send)
        await middleware(trusted_scope, receive, send)
        await middleware(untrusted_scope, receive, send)

    asyncio.run(_run())

    # Assert: trusted proxy resolves the rightmost untrusted IP (real client); untrusted peer
    # cannot spoof `request.client.host`.
    assert captured_clients == [("203.0.113.42", 0), ("198.51.100.7", 54321)]
