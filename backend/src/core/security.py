"""Cryptographic primitives for password hashing (Argon2id) and opaque refresh token digests."""

from __future__ import annotations

import hashlib

from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

# Explicit Argon2id parameters aligned with OWASP Password Storage guidance (64 MiB, 3 iterations).
# Declared explicitly so a future library upgrade never alters security parameters silently.
ARGON2_TIME_COST = 3
ARGON2_MEMORY_COST_KIB = 65_536
ARGON2_PARALLELISM = 4
ARGON2_HASH_LEN = 32
ARGON2_SALT_LEN = 16

_PASSWORD_HASHER = PasswordHasher(
    time_cost=ARGON2_TIME_COST,
    memory_cost=ARGON2_MEMORY_COST_KIB,
    parallelism=ARGON2_PARALLELISM,
    hash_len=ARGON2_HASH_LEN,
    salt_len=ARGON2_SALT_LEN,
    type=Type.ID,
)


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


def hash_refresh_token(raw_token: str) -> str:
    """Compute a deterministic SHA-256 hex digest for a high-entropy opaque refresh token.

    Refresh tokens are never stored in plaintext; SHA-256 enables indexed lookups while keeping
    leaked database rows unusable (unlike human passwords, tokens carry full CSPRNG entropy).
    """
    if not raw_token or not raw_token.strip():
        raise ValueError("Refresh token must not be empty.")
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
