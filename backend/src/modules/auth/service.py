"""Use cases and domain rules for single-owner authentication, refresh rotation, and credentials."""

from __future__ import annotations

import re
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from core.clock import ensure_aware_art, now_art
from core.config import get_settings
from core.errors import ConflictError, NotFoundError, UnauthorizedError, ValidationDomainError
from core.security import (
    create_access_token,
    decode_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    needs_rehash,
    verify_password,
)
from modules.auth import repository
from modules.auth.models import (
    IP_ADDRESS_MAX_LENGTH,
    USER_AGENT_MAX_LENGTH,
    USERNAME_MAX_LENGTH,
    OwnerAccount,
    RefreshSession,
)

MIN_USERNAME_LENGTH = 3
MIN_PASSWORD_LENGTH = 8
MIN_DEMO_PASSWORD_LENGTH = 4
SECONDS_PER_MINUTE = 60
SECONDS_PER_DAY = 86_400
USERNAME_PATTERN = re.compile(r"^[a-z0-9._-]+$")


@dataclass(frozen=True)
class PasswordRotationResult:
    """Outcome of an owner password rotation, including how many active sessions were revoked."""

    owner: OwnerAccount
    revoked_sessions: int


@dataclass(frozen=True)
class AuthSessionTokens:
    """Issued access JWT metadata plus the raw refresh token for the HttpOnly cookie."""

    access_token: str
    expires_in: int
    refresh_token: str
    refresh_max_age: int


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


def validate_password_policy(
    plain_password: str,
    *,
    allow_weak_demo_password: bool = False,
) -> None:
    """Enforce minimum password length (8 chars by default; 4 chars only for non-prod Demo)."""
    min_length = MIN_PASSWORD_LENGTH
    if allow_weak_demo_password:
        if get_settings().app_env == "production":
            raise ValidationDomainError(
                "Weak demo passwords are forbidden when APP_ENV=production.",
                code="demo_password_forbidden_in_production",
            )
        min_length = MIN_DEMO_PASSWORD_LENGTH

    if len(plain_password) < min_length or not plain_password.strip():
        raise ValidationDomainError(
            f"Password must be at least {min_length} characters and not blank.",
            code="weak_password",
        )


def _truncate_optional(value: str | None, max_length: int) -> str | None:
    """Trim optional audit metadata (User-Agent/IP) to column bounds without failing requests."""
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    return cleaned[:max_length]


def _issue_session_tokens(
    session: Session,
    *,
    owner: OwnerAccount,
    now: datetime,
    user_agent: str | None,
    ip_address: str | None,
) -> tuple[AuthSessionTokens, RefreshSession]:
    """Create a persisted refresh session and mint a paired short-lived access JWT."""
    settings = get_settings()
    raw_refresh_token = generate_refresh_token()
    refresh_token_hash = hash_refresh_token(raw_refresh_token)
    refresh_expires_at = now + timedelta(days=settings.refresh_token_expire_days)

    refresh_session = repository.create_refresh_session(
        session,
        owner_account_id=owner.id_owner_account,
        token_hash=refresh_token_hash,
        expires_at=refresh_expires_at,
        now=now,
        user_agent=_truncate_optional(user_agent, USER_AGENT_MAX_LENGTH),
        ip_address=_truncate_optional(ip_address, IP_ADDRESS_MAX_LENGTH),
    )

    access_token, _ = create_access_token(
        owner_account_id=owner.id_owner_account,
        username=owner.username,
        secret_key=settings.jwt_secret_key,
        expires_minutes=settings.access_token_expire_minutes,
        now=now,
    )

    tokens = AuthSessionTokens(
        access_token=access_token,
        expires_in=settings.access_token_expire_minutes * SECONDS_PER_MINUTE,
        refresh_token=raw_refresh_token,
        refresh_max_age=settings.refresh_token_expire_days * SECONDS_PER_DAY,
    )
    return tokens, refresh_session


def create_owner(
    session: Session,
    *,
    username: str,
    plain_password: str,
    allow_weak_demo_password: bool = False,
) -> OwnerAccount:
    """Initialize the single owner account; rejects creation if an owner already exists."""
    normalized_username = normalize_and_validate_username(username)
    validate_password_policy(
        plain_password,
        allow_weak_demo_password=allow_weak_demo_password,
    )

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
    allow_weak_demo_password: bool = False,
) -> PasswordRotationResult:
    """Rotate the owner's Argon2id hash and revoke all active refresh sessions atomically."""
    validate_password_policy(
        new_password,
        allow_weak_demo_password=allow_weak_demo_password,
    )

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


def authenticate_owner(
    session: Session,
    *,
    username: str,
    plain_password: str,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> AuthSessionTokens:
    """Verify owner credentials with Argon2id and open a new rotating refresh session."""
    candidate_username = username.strip().lower()
    owner = repository.get_owner(session)

    # Always return an identical error whether username or password failed (prevents enumeration).
    if (
        owner is None
        or not secrets.compare_digest(owner.username, candidate_username)
        or not verify_password(plain_password, owner.password_hash)
    ):
        raise UnauthorizedError(
            "Invalid username or password.",
            code="invalid_credentials",
        )

    now = now_art()
    if needs_rehash(owner.password_hash):
        repository.update_owner_password(
            session,
            owner=owner,
            password_hash=hash_password(plain_password),
            now=now,
        )

    tokens, _ = _issue_session_tokens(
        session,
        owner=owner,
        now=now,
        user_agent=user_agent,
        ip_address=ip_address,
    )
    session.commit()
    return tokens


def rotate_refresh_session(
    session: Session,
    *,
    raw_refresh_token: str | None,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> AuthSessionTokens:
    """Validate and rotate an active refresh session; revokes all sessions on token reuse."""
    if not raw_refresh_token or not raw_refresh_token.strip():
        raise UnauthorizedError(
            "Missing or invalid refresh session.",
            code="invalid_refresh_token",
        )

    token_hash = hash_refresh_token(raw_refresh_token)
    current_session = repository.get_refresh_session_by_hash(
        session,
        token_hash=token_hash,
        for_update=True,
    )
    if current_session is None:
        raise UnauthorizedError(
            "Missing or invalid refresh session.",
            code="invalid_refresh_token",
        )

    now = now_art()
    if current_session.revoked_at is not None:
        # Reuse detection: presenting an already-revoked/rotated token invalidates every session.
        repository.revoke_all_active_sessions(
            session,
            owner_account_id=current_session.owner_account_id,
            revoked_at=now,
        )
        session.commit()
        raise UnauthorizedError(
            "Refresh session has been revoked.",
            code="refresh_token_revoked",
        )

    if ensure_aware_art(current_session.expires_at) <= now:
        repository.revoke_refresh_session(session, refresh_session=current_session, revoked_at=now)
        session.commit()
        raise UnauthorizedError(
            "Refresh session has expired.",
            code="refresh_token_expired",
        )

    owner = repository.get_owner(session)
    if owner is None or owner.id_owner_account != current_session.owner_account_id:
        raise UnauthorizedError(
            "Missing or invalid refresh session.",
            code="invalid_refresh_token",
        )

    tokens, replacement_session = _issue_session_tokens(
        session,
        owner=owner,
        now=now,
        user_agent=user_agent,
        ip_address=ip_address,
    )
    repository.revoke_refresh_session(
        session,
        refresh_session=current_session,
        revoked_at=now,
        replaced_by_session_id=replacement_session.id_refresh_session,
    )
    session.commit()
    return tokens


def logout_session(session: Session, *, raw_refresh_token: str | None) -> None:
    """Revoke the current refresh session if present and active (idempotent)."""
    if not raw_refresh_token or not raw_refresh_token.strip():
        return

    token_hash = hash_refresh_token(raw_refresh_token)
    current_session = repository.get_refresh_session_by_hash(
        session,
        token_hash=token_hash,
        for_update=True,
    )
    if current_session is None or current_session.revoked_at is not None:
        return

    repository.revoke_refresh_session(
        session,
        refresh_session=current_session,
        revoked_at=now_art(),
    )
    session.commit()


def get_authenticated_owner(session: Session, *, access_token: str) -> OwnerAccount:
    """Decode an access JWT and verify that it matches the configured singleton owner."""
    settings = get_settings()
    payload = decode_access_token(access_token, secret_key=settings.jwt_secret_key)
    owner = repository.get_owner(session)
    if owner is None or owner.id_owner_account != payload.owner_account_id:
        raise UnauthorizedError(
            "Invalid or expired access token.",
            code="invalid_access_token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return owner
