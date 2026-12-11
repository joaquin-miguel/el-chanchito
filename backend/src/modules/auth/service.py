"""Use cases and domain rules for initializing and rotating the single-owner credentials."""

from __future__ import annotations

import re
from dataclasses import dataclass

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from core.clock import now_art
from core.errors import ConflictError, NotFoundError, ValidationDomainError
from core.security import hash_password
from modules.auth import repository
from modules.auth.models import USERNAME_MAX_LENGTH, OwnerAccount

MIN_USERNAME_LENGTH = 3
MIN_PASSWORD_LENGTH = 8
USERNAME_PATTERN = re.compile(r"^[a-z0-9._-]+$")


@dataclass(frozen=True)
class PasswordRotationResult:
    """Outcome of an owner password rotation, including how many active sessions were revoked."""

    owner: OwnerAccount
    revoked_sessions: int


def normalize_and_validate_username(raw_username: str) -> str:
    """Normalize username to lowercase and enforce length and allowed character rules."""
    username = raw_username.strip().lower()
    if len(username) < MIN_USERNAME_LENGTH or len(username) > USERNAME_MAX_LENGTH:
        raise ValidationDomainError(
            f"Username must be between {MIN_USERNAME_LENGTH} and {USERNAME_MAX_LENGTH} characters.",
            code="invalid_username_length",
        )
    if not USERNAME_PATTERN.fullmatch(username):
        raise ValidationDomainError(
            "Username may only contain lowercase letters, digits, '.', '_' or '-'.",
            code="invalid_username_format",
        )
    return username


def validate_password_policy(plain_password: str) -> None:
    """Enforce minimum password length and reject whitespace-only passwords."""
    if len(plain_password) < MIN_PASSWORD_LENGTH or not plain_password.strip():
        raise ValidationDomainError(
            f"Password must be at least {MIN_PASSWORD_LENGTH} characters and not blank.",
            code="weak_password",
        )


def create_owner(session: Session, *, username: str, plain_password: str) -> OwnerAccount:
    """Initialize the single owner account; rejects creation if an owner already exists."""
    normalized_username = normalize_and_validate_username(username)
    validate_password_policy(plain_password)

    if repository.get_owner(session) is not None:
        raise ConflictError(
            "Owner account already exists. Use password rotation instead of creating a second one.",
            code="owner_already_exists",
        )

    password_hash = hash_password(plain_password)
    now = now_art()

    try:
        owner = repository.create_owner(
            session,
            username=normalized_username,
            password_hash=password_hash,
            now=now,
        )
        session.commit()
    except IntegrityError as exc:
        # Defensive guard against concurrent inserts racing into the singleton PK/CHECK constraint.
        session.rollback()
        raise ConflictError(
            "Owner account already exists. Use password rotation instead of creating a second one.",
            code="owner_already_exists",
        ) from exc

    return owner


def rotate_owner_password(
    session: Session,
    *,
    new_password: str,
    username: str | None = None,
) -> PasswordRotationResult:
    """Rotate the owner's Argon2id hash and revoke all active refresh sessions atomically."""
    validate_password_policy(new_password)

    owner = repository.get_owner(session)
    if owner is None:
        raise NotFoundError(
            "Owner account does not exist yet. Initialize it before rotating the password.",
            code="owner_not_found",
        )

    if username is not None:
        normalized_username = normalize_and_validate_username(username)
        if normalized_username != owner.username:
            raise ValidationDomainError(
                "Provided username does not match the configured owner account.",
                code="owner_username_mismatch",
            )

    new_hash = hash_password(new_password)
    now = now_art()

    repository.update_owner_password(session, owner=owner, password_hash=new_hash, now=now)
    revoked_sessions = repository.revoke_all_active_sessions(
        session,
        owner_account_id=owner.id_owner_account,
        revoked_at=now,
    )
    session.commit()

    return PasswordRotationResult(owner=owner, revoked_sessions=revoked_sessions)
