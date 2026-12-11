"""SQLAlchemy data-access queries for `owner_account` and `refresh_sessions`."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from modules.auth.models import OWNER_ACCOUNT_SINGLETON_ID, OwnerAccount, RefreshSession


def get_owner(session: Session) -> OwnerAccount | None:
    """Return the singleton owner account if initialized, otherwise None."""
    stmt = select(OwnerAccount).where(OwnerAccount.id_owner_account == OWNER_ACCOUNT_SINGLETON_ID)
    return session.scalar(stmt)


def create_owner(
    session: Session,
    *,
    username: str,
    password_hash: str,
    now: datetime,
) -> OwnerAccount:
    """Stage the singleton owner account row for insertion and flush to surface DB constraints."""
    owner = OwnerAccount(
        id_owner_account=OWNER_ACCOUNT_SINGLETON_ID,
        username=username,
        password_hash=password_hash,
        created_at=now,
        updated_at=now,
    )
    session.add(owner)
    session.flush()
    return owner


def update_owner_password(
    session: Session,
    *,
    owner: OwnerAccount,
    password_hash: str,
    now: datetime,
) -> OwnerAccount:
    """Update the stored Argon2id hash and timestamp on the singleton owner account."""
    owner.password_hash = password_hash
    owner.updated_at = now
    session.flush()
    return owner


def create_refresh_session(
    session: Session,
    *,
    owner_account_id: int,
    token_hash: str,
    expires_at: datetime,
    now: datetime,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> RefreshSession:
    """Insert a hashed refresh session row and flush to generate its primary key."""
    refresh_session = RefreshSession(
        owner_account_id=owner_account_id,
        token_hash=token_hash,
        expires_at=expires_at,
        user_agent=user_agent,
        ip_address=ip_address,
        created_at=now,
    )
    session.add(refresh_session)
    session.flush()
    return refresh_session


def get_refresh_session_by_hash(
    session: Session,
    *,
    token_hash: str,
    for_update: bool = False,
) -> RefreshSession | None:
    """Fetch a refresh session by its SHA-256 digest, optionally locking the row for rotation."""
    stmt = select(RefreshSession).where(RefreshSession.token_hash == token_hash)
    if for_update:
        stmt = stmt.with_for_update()
    return session.scalar(stmt)


def revoke_refresh_session(
    session: Session,
    *,
    refresh_session: RefreshSession,
    revoked_at: datetime,
    replaced_by_session_id: uuid.UUID | None = None,
) -> RefreshSession:
    """Mark a single refresh session as revoked and optionally link its rotation successor."""
    refresh_session.revoked_at = revoked_at
    if replaced_by_session_id is not None:
        refresh_session.replaced_by_session_id = replaced_by_session_id
    session.flush()
    return refresh_session


def revoke_all_active_sessions(
    session: Session,
    *,
    owner_account_id: int,
    revoked_at: datetime,
) -> int:
    """Mark every non-revoked refresh session for the owner as revoked and return the count."""
    stmt = (
        update(RefreshSession)
        .where(
            RefreshSession.owner_account_id == owner_account_id,
            RefreshSession.revoked_at.is_(None),
        )
        .values(revoked_at=revoked_at)
        .returning(RefreshSession.id_refresh_session)
    )
    revoked_ids = session.scalars(stmt).all()
    return len(revoked_ids)
