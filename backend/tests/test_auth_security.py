"""Seed AAA tests for T1.1 Argon2id password hashing and single-owner invariants."""

from __future__ import annotations

import pytest
from sqlalchemy.orm import Session

from core.errors import ConflictError
from core.security import hash_password, needs_rehash, verify_password
from modules.auth import repository
from modules.auth.models import OWNER_ACCOUNT_SINGLETON_ID, OwnerAccount
from modules.auth.service import create_owner


def test_hash_password_valid_input_produces_verifiable_argon2id_hash() -> None:
    # Arrange: pick a synthetic password meeting the minimum 8-character policy.
    plain_password = "Chanchito#2026"

    # Act: generate the Argon2id hash and verify it against the original password.
    password_hash = hash_password(plain_password)
    is_valid = verify_password(plain_password, password_hash)

    # Assert: hash uses Argon2id format, hides plaintext, verifies cleanly, and needs no rehash.
    assert password_hash.startswith("$argon2id$")
    assert plain_password not in password_hash
    assert is_valid is True
    assert needs_rehash(password_hash) is False


def test_verify_password_wrong_password_returns_false() -> None:
    # Arrange: hash a valid synthetic password and prepare a different candidate.
    password_hash = hash_password("Chanchito#2026")
    wrong_candidate = "WrongPass#2026"

    # Act: verify the wrong candidate against the stored hash.
    is_valid = verify_password(wrong_candidate, password_hash)

    # Assert: mismatched password returns False without leaking an exception.
    assert is_valid is False


def test_create_owner_when_owner_exists_raises_conflict_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange: simulate an instance where the single owner account is already initialized.
    existing_owner = OwnerAccount(
        id_owner_account=OWNER_ACCOUNT_SINGLETON_ID,
        username="owner",
        password_hash=hash_password("Existing#2026"),
    )
    monkeypatch.setattr(repository, "get_owner", lambda _session: existing_owner)
    session = Session()

    # Act & Assert: attempting to create a second owner must fail with ConflictError.
    with pytest.raises(ConflictError) as exc_info:
        create_owner(session, username="second_owner", plain_password="Another#2026")

    assert exc_info.value.code == "owner_already_exists"
