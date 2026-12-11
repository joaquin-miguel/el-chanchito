"""SQLAlchemy ORM models for the single-owner account and rotating refresh sessions."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import text

from core.clock import now_art
from core.db import BUSINESS_SCHEMA, Base

OWNER_ACCOUNT_SINGLETON_ID = 1
USERNAME_MAX_LENGTH = 64
TOKEN_HASH_LENGTH = 64
USER_AGENT_MAX_LENGTH = 255
IP_ADDRESS_MAX_LENGTH = 64


class OwnerAccount(Base):
    """Single-owner credentials row; PostgreSQL CHECK constraint guarantees at most one row."""

    __tablename__ = "owner_account"
    __table_args__ = (
        # Database-level singleton guard prevents a second owner even under concurrent writes.
        CheckConstraint(
            f"id_owner_account = {OWNER_ACCOUNT_SINGLETON_ID}",
            name="single_owner_row",
        ),
        CheckConstraint("btrim(username) <> ''", name="username_not_blank"),
    )

    id_owner_account: Mapped[int] = mapped_column(
        SmallInteger,
        primary_key=True,
        default=OWNER_ACCOUNT_SINGLETON_ID,
        server_default=text(str(OWNER_ACCOUNT_SINGLETON_ID)),
    )
    username: Mapped[str] = mapped_column(
        String(USERNAME_MAX_LENGTH),
        nullable=False,
        unique=True,
    )
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=now_art,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=now_art,
        onupdate=now_art,
        server_default=func.now(),
    )


class RefreshSession(Base):
    """Hashed refresh-token session supporting rotation, reuse detection, and revocation."""

    __tablename__ = "refresh_sessions"
    __table_args__ = (
        CheckConstraint("expires_at > created_at", name="expires_after_created"),
        CheckConstraint(
            f"char_length(token_hash) = {TOKEN_HASH_LENGTH}",
            name="token_hash_sha256_length",
        ),
        Index(
            "ix_refresh_sessions_owner_active",
            "owner_account_id",
            "expires_at",
            postgresql_where=text("revoked_at IS NULL"),
        ),
    )

    id_refresh_session: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )
    owner_account_id: Mapped[int] = mapped_column(
        SmallInteger,
        ForeignKey(f"{BUSINESS_SCHEMA}.owner_account.id_owner_account", ondelete="CASCADE"),
        nullable=False,
    )
    token_hash: Mapped[str] = mapped_column(
        String(TOKEN_HASH_LENGTH),
        nullable=False,
        unique=True,
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        default=None,
    )
    replaced_by_session_id: Mapped[uuid.UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey(f"{BUSINESS_SCHEMA}.refresh_sessions.id_refresh_session", ondelete="SET NULL"),
        nullable=True,
        default=None,
    )
    user_agent: Mapped[str | None] = mapped_column(
        String(USER_AGENT_MAX_LENGTH),
        nullable=True,
        default=None,
    )
    ip_address: Mapped[str | None] = mapped_column(
        String(IP_ADDRESS_MAX_LENGTH),
        nullable=True,
        default=None,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=now_art,
        server_default=func.now(),
    )
