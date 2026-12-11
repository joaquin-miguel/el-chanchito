"""SQLAlchemy data-access queries for `owner_account` and `refresh_sessions`."""

from __future__ import annotations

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
