"""drop investments table

Revision ID: b2b3049b285a
Revises: 692a0257e4fd
Create Date: 2026-12-14 14:14:54.260826
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b2b3049b285a"
down_revision: str | Sequence[str] | None = "692a0257e4fd"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Drop `negocio.inversiones` index and table."""
    op.drop_index("ix_inversiones_fecha", table_name="inversiones", schema="negocio")
    op.drop_table("inversiones", schema="negocio")


def downgrade() -> None:
    """Recreate `negocio.inversiones` table and index."""
    op.create_table(
        "inversiones",
        sa.Column("id_inversion", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("fecha", sa.Date(), nullable=False),
        sa.Column("tipo", sa.String(length=16), nullable=False),
        sa.Column("monto_ars", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("monto_usd", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("cotizacion", sa.Numeric(precision=12, scale=4), nullable=False),
        sa.CheckConstraint(
            "tipo IN ('compra_usd', 'venta_usd', 'otro')",
            name=op.f("ck_inversiones_valid_tipo"),
        ),
        sa.CheckConstraint("monto_ars > 0", name=op.f("ck_inversiones_monto_ars_positive")),
        sa.CheckConstraint("monto_usd > 0", name=op.f("ck_inversiones_monto_usd_positive")),
        sa.CheckConstraint("cotizacion > 0", name=op.f("ck_inversiones_cotizacion_positive")),
        sa.PrimaryKeyConstraint("id_inversion", name=op.f("pk_inversiones")),
        schema="negocio",
    )
    op.create_index(
        "ix_inversiones_fecha",
        "inversiones",
        ["fecha"],
        unique=False,
        schema="negocio",
    )
