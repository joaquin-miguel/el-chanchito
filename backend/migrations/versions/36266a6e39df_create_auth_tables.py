"""create auth tables

Revision ID: 36266a6e39df
Revises:
Create Date: 2026-12-11 03:05:45.919224
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "36266a6e39df"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create `negocio.owner_account` and `negocio.refresh_sessions`."""
    op.create_table(
        "owner_account",
        sa.Column(
            "id_owner_account",
            sa.SmallInteger(),
            server_default=sa.text("1"),
            nullable=False,
        ),
        sa.Column("username", sa.String(length=64), nullable=False),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "btrim(username) <> ''", name=op.f("ck_owner_account_username_not_blank")
        ),
        sa.CheckConstraint("id_owner_account = 1", name=op.f("ck_owner_account_single_owner_row")),
        sa.PrimaryKeyConstraint("id_owner_account", name=op.f("pk_owner_account")),
        sa.UniqueConstraint("username", name=op.f("uq_owner_account_username")),
        schema="negocio",
    )
    op.create_table(
        "refresh_sessions",
        sa.Column("id_refresh_session", sa.UUID(), nullable=False),
        sa.Column("owner_account_id", sa.SmallInteger(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("replaced_by_session_id", sa.UUID(), nullable=True),
        sa.Column("user_agent", sa.String(length=255), nullable=True),
        sa.Column("ip_address", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "char_length(token_hash) = 64",
            name=op.f("ck_refresh_sessions_token_hash_sha256_length"),
        ),
        sa.CheckConstraint(
            "expires_at > created_at",
            name=op.f("ck_refresh_sessions_expires_after_created"),
        ),
        sa.ForeignKeyConstraint(
            ["owner_account_id"],
            ["negocio.owner_account.id_owner_account"],
            name=op.f("fk_refresh_sessions_owner_account_id_owner_account"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["replaced_by_session_id"],
            ["negocio.refresh_sessions.id_refresh_session"],
            name=op.f("fk_refresh_sessions_replaced_by_session_id_refresh_sessions"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id_refresh_session", name=op.f("pk_refresh_sessions")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_refresh_sessions_token_hash")),
        schema="negocio",
    )
    op.create_index(
        "ix_refresh_sessions_owner_active",
        "refresh_sessions",
        ["owner_account_id", "expires_at"],
        unique=False,
        schema="negocio",
        postgresql_where=sa.text("revoked_at IS NULL"),
    )


def downgrade() -> None:
    """Drop `negocio.refresh_sessions` and `negocio.owner_account`."""
    op.drop_index(
        "ix_refresh_sessions_owner_active",
        table_name="refresh_sessions",
        schema="negocio",
        postgresql_where=sa.text("revoked_at IS NULL"),
    )
    op.drop_table("refresh_sessions", schema="negocio")
    op.drop_table("owner_account", schema="negocio")
