"""create budgets table

Revision ID: d4f8a1b9c205
Revises: c7a9d4e2f103
Create Date: 2026-12-20 22:40:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d4f8a1b9c205"
down_revision: str | Sequence[str] | None = "c7a9d4e2f103"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create `negocio.presupuestos` for the global spending cap and per-category budgets."""
    op.create_table(
        "presupuestos",
        sa.Column("id_presupuesto", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("alcance", sa.String(length=16), nullable=False),
        sa.Column("categoria_id", sa.Integer(), nullable=True),
        sa.Column("monto", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column(
            "moneda",
            sa.String(length=3),
            server_default=sa.text("'ARS'"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "alcance IN ('global', 'categoria')",
            name=op.f("ck_presupuestos_valid_alcance"),
        ),
        sa.CheckConstraint(
            "(alcance = 'global' AND categoria_id IS NULL) "
            "OR (alcance = 'categoria' AND categoria_id IS NOT NULL)",
            name=op.f("ck_presupuestos_scope_categoria_consistency"),
        ),
        sa.CheckConstraint("monto > 0", name=op.f("ck_presupuestos_monto_positive")),
        sa.CheckConstraint("moneda IN ('ARS', 'USD')", name=op.f("ck_presupuestos_valid_moneda")),
        sa.ForeignKeyConstraint(
            ["categoria_id"],
            ["negocio.categorias.id_categoria"],
            name=op.f("fk_presupuestos_categoria_id_categorias"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id_presupuesto", name=op.f("pk_presupuestos")),
        schema="negocio",
    )
    op.create_index(
        "uq_presupuestos_global",
        "presupuestos",
        ["alcance"],
        unique=True,
        schema="negocio",
        postgresql_where=sa.text("categoria_id IS NULL"),
    )
    op.create_index(
        "uq_presupuestos_categoria_id",
        "presupuestos",
        ["categoria_id"],
        unique=True,
        schema="negocio",
        postgresql_where=sa.text("categoria_id IS NOT NULL"),
    )


def downgrade() -> None:
    """Drop `negocio.presupuestos` and its partial unique indexes."""
    op.drop_index(
        "uq_presupuestos_categoria_id",
        table_name="presupuestos",
        schema="negocio",
        postgresql_where=sa.text("categoria_id IS NOT NULL"),
    )
    op.drop_index(
        "uq_presupuestos_global",
        table_name="presupuestos",
        schema="negocio",
        postgresql_where=sa.text("categoria_id IS NULL"),
    )
    op.drop_table("presupuestos", schema="negocio")
