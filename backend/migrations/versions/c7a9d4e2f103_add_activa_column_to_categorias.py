"""add activa column to categorias

Revision ID: c7a9d4e2f103
Revises: b2b3049b285a
Create Date: 2026-12-19 23:32:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c7a9d4e2f103"
down_revision: str | Sequence[str] | None = "b2b3049b285a"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add non-null `activa` flag (default true) for soft-deactivating categories safely."""
    op.add_column(
        "categorias",
        sa.Column(
            "activa",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("true"),
        ),
        schema="negocio",
    )


def downgrade() -> None:
    """Drop `activa` column from `negocio.categorias`."""
    op.drop_column("categorias", "activa", schema="negocio")
