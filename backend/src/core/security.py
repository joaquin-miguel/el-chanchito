"""Cryptographic primitives for Argon2id passwords, JWT access tokens, and login rate limiting."""

from __future__ import annotations

import hashlib
import math
import secrets
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

import jwt
from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from core.clock import APP_TIMEZONE, ensure_aware_art, now_art
from core.errors import TooManyRequestsError, UnauthorizedError

# Explicit Argon2id parameters aligned with OWASP Password Storage guidance (64 MiB, 3 iterations).
# Declared explicitly so a future library upgrade never alters security parameters silently.
ARGON2_TIME_COST = 3
ARGON2_MEMORY_COST_KIB = 65_536
ARGON2_PARALLELISM = 4
ARGON2_HASH_LEN = 32
ARGON2_SALT_LEN = 16

JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_TYPE = "access"
REFRESH_TOKEN_BYTES = 48

DEFAULT_LOGIN_MAX_ATTEMPTS = 5
DEFAULT_LOGIN_WINDOW_SECONDS = 60.0
DEFAULT_LOGIN_MAX_TRACKED_KEYS = 10_000

_PASSWORD_HASHER = PasswordHasher(
    time_cost=ARGON2_TIME_COST,
    memory_cost=ARGON2_MEMORY_COST_KIB,
    parallelism=ARGON2_PARALLELISM,
    hash_len=ARGON2_HASH_LEN,
    salt_len=ARGON2_SALT_LEN,
    type=Type.ID,
)


@dataclass(frozen=True)
class AccessTokenPayload:
    """Validated claims extracted from a signed HS256 access JWT."""

    owner_account_id: int
    username: str
    issued_at: datetime
    expires_at: datetime


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using Argon2id and return the encoded PHC string."""
    if not plain_password:
        raise ValueError("Password must not be empty.")
    return _PASSWORD_HASHER.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    """Verify a plaintext password against a stored Argon2id hash in constant time."""
    if not plain_password or not password_hash:
        return False
    try:
        return _PASSWORD_HASHER.verify(password_hash, plain_password)
    except VerifyMismatchError, VerificationError, InvalidHashError:
        return False


def needs_rehash(password_hash: str) -> bool:
    """Return True if the stored hash uses outdated Argon2id parameters and should be rehashed."""
    try:
        return _PASSWORD_HASHER.check_needs_rehash(password_hash)
    except InvalidHashError:
        return True


def generate_refresh_token() -> str:
    """Generate a high-entropy CSPRNG opaque refresh token (never stored in plaintext)."""
    return secrets.token_urlsafe(REFRESH_TOKEN_BYTES)


def hash_refresh_token(raw_token: str) -> str:
    """Compute a deterministic SHA-256 hex digest for a high-entropy opaque refresh token.

    Refresh tokens are never stored in plaintext; SHA-256 enables indexed lookups while keeping
    leaked database rows unusable (unlike human passwords, tokens carry full CSPRNG entropy).
    """
    if not raw_token or not raw_token.strip():
        raise ValueError("Refresh token must not be empty.")
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_access_token(
    *,
    owner_account_id: int,
    username: str,
    secret_key: str,
    expires_minutes: int,
    now: datetime | None = None,
) -> tuple[str, datetime]:
    """Mint a short-lived signed HS256 JWT access token and return `(token, expires_at)`."""
    issued_at = ensure_aware_art(now) if now is not None else now_art()
    expires_at = issued_at + timedelta(minutes=expires_minutes)
    claims: dict[str, object] = {
        "sub": str(owner_account_id),
        "username": username,
        "type": ACCESS_TOKEN_TYPE,
        "iat": int(issued_at.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    encoded = jwt.encode(claims, secret_key, algorithm=JWT_ALGORITHM)
    return encoded, expires_at


def decode_access_token(token: str, *, secret_key: str) -> AccessTokenPayload:
    """Verify signature, expiration, and required claims of an HS256 access JWT."""
    if not token or not token.strip():
        raise UnauthorizedError(
            "Invalid or expired access token.",
            code="invalid_access_token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        raw_payload = jwt.decode(
            token,
            secret_key,
            algorithms=[JWT_ALGORITHM],
            options={"require": ["sub", "username", "type", "iat", "exp"]},
        )
    except jwt.InvalidTokenError as exc:
        raise UnauthorizedError(
            "Invalid or expired access token.",
            code="invalid_access_token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    token_type = raw_payload.get("type")
    sub = raw_payload.get("sub")
    username = raw_payload.get("username")
    iat = raw_payload.get("iat")
    exp = raw_payload.get("exp")

    if (
        token_type != ACCESS_TOKEN_TYPE
        or not isinstance(sub, str)
        or not isinstance(username, str)
        or not username.strip()
        or not isinstance(iat, int | float)
        or not isinstance(exp, int | float)
    ):
        raise UnauthorizedError(
            "Invalid or expired access token.",
            code="invalid_access_token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        owner_account_id = int(sub)
    except ValueError as exc:
        raise UnauthorizedError(
            "Invalid or expired access token.",
            code="invalid_access_token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    return AccessTokenPayload(
        owner_account_id=owner_account_id,
        username=username,
        issued_at=datetime.fromtimestamp(iat, tz=APP_TIMEZONE),
        expires_at=datetime.fromtimestamp(exp, tz=APP_TIMEZONE),
    )


class SlidingWindowRateLimiter:
    """Thread-safe bounded in-memory sliding-window rate limiter keyed by client IP."""

    def __init__(
        self,
        *,
        max_attempts: int = DEFAULT_LOGIN_MAX_ATTEMPTS,
        window_seconds: float = DEFAULT_LOGIN_WINDOW_SECONDS,
        max_keys: int = DEFAULT_LOGIN_MAX_TRACKED_KEYS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if max_attempts <= 0:
            raise ValueError("max_attempts must be positive.")
        if window_seconds <= 0:
            raise ValueError("window_seconds must be positive.")
        if max_keys <= 0:
            raise ValueError("max_keys must be positive.")
        self._max_attempts = max_attempts
        self._window_seconds = window_seconds
        self._max_keys = max_keys
        self._clock = clock
        self._lock = threading.Lock()
        self._attempts: dict[str, deque[float]] = {}
        self._last_sweep: float | None = None

    @property
    def tracked_keys_count(self) -> int:
        """Return the number of client keys currently retained in memory."""
        with self._lock:
            return len(self._attempts)

    def _prune(self, key: str, now: float) -> deque[float]:
        bucket = self._attempts.get(key)
        if bucket is None:
            return deque(maxlen=self._max_attempts)
        cutoff = now - self._window_seconds
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if not bucket:
            self._attempts.pop(key, None)
        return bucket

    def _prune_expired_keys(self, now: float) -> None:
        """Drop every tracked key whose most recent failure has already expired."""
        cutoff = now - self._window_seconds
        expired_keys = [
            tracked_key
            for tracked_key, bucket in self._attempts.items()
            if not bucket or bucket[-1] <= cutoff
        ]
        for tracked_key in expired_keys:
            self._attempts.pop(tracked_key, None)
        self._last_sweep = now

    def _needs_periodic_sweep(self, now: float) -> bool:
        return self._last_sweep is None or (now - self._last_sweep) >= self._window_seconds

    def _select_eviction_key(self) -> str:
        """Prefer evicting the oldest non-blocked key before dropping an actively locked-out IP."""
        for tracked_key, bucket in self._attempts.items():
            if len(bucket) < self._max_attempts:
                return tracked_key
        return next(iter(self._attempts))

    def _maybe_sweep_and_enforce_capacity(self, key: str, now: float) -> None:
        """Sweep stale entries periodically and cap memory under high-cardinality IP floods."""
        at_capacity = key not in self._attempts and len(self._attempts) >= self._max_keys

        if self._needs_periodic_sweep(now) or at_capacity:
            self._prune_expired_keys(now)

        # Keep memory bounded while protecting actively locked-out IPs from flood eviction.
        while key not in self._attempts and len(self._attempts) >= self._max_keys:
            evicted_key = self._select_eviction_key()
            self._attempts.pop(evicted_key, None)

    def check_allowed(self, key: str) -> None:
        """Raise `TooManyRequestsError` if `key` has reached the failed-attempt threshold."""
        now = self._clock()
        with self._lock:
            if self._attempts and self._needs_periodic_sweep(now):
                self._prune_expired_keys(now)
            bucket = self._prune(key, now)
            if len(bucket) >= self._max_attempts:
                retry_after = max(1, math.ceil(self._window_seconds - (now - bucket[0])))
                raise TooManyRequestsError(
                    "Too many failed login attempts. Please try again later.",
                    code="login_rate_limited",
                    headers={"Retry-After": str(retry_after)},
                )

    def record_failure(self, key: str) -> None:
        """Record a failed attempt timestamp for `key` within the active sliding window."""
        now = self._clock()
        with self._lock:
            self._maybe_sweep_and_enforce_capacity(key, now)
            bucket = self._prune(key, now)
            bucket.append(now)
            # Re-insert so dict order reflects recency of activity for deterministic LRU eviction.
            self._attempts.pop(key, None)
            self._attempts[key] = bucket

    def reset(self, key: str) -> None:
        """Clear recorded failures for `key` after a successful authentication."""
        with self._lock:
            self._attempts.pop(key, None)

    def clear(self) -> None:
        """Reset all rate-limiter buckets (primarily for test isolation)."""
        with self._lock:
            self._attempts.clear()
            self._last_sweep = None
