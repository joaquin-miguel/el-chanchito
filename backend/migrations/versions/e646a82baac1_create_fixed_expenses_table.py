"""create fixed expenses table

Revision ID: e646a82baac1
Revises: 94b07422bea8
Create Date: 2026-12-11 20:13:22.541207
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "e646a82baac1"
down_revision: str | Sequence[str] | None = "94b07422bea8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create `negocio.gastos_fijos` with SCD2 non-overlapping GiST exclusion constraint."""
    op.create_table(
        "gastos_fijos",
        sa.Column("id_gasto_fijo", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("concepto", sa.String(length=120), nullable=False),
        sa.Column("categoria_id", sa.Integer(), nullable=False),
        sa.Column("monto", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("moneda", sa.String(length=3), nullable=False),
        sa.Column("vigente_desde", sa.Date(), nullable=False),
        sa.Column("vigente_hasta", sa.Date(), nullable=True),
        sa.CheckConstraint(
            "btrim(concepto) <> ''",
            name=op.f("ck_gastos_fijos_concepto_not_blank"),
        ),
        sa.CheckConstraint("monto > 0", name=op.f("ck_gastos_fijos_monto_positive")),
        sa.CheckConstraint("moneda IN ('ARS', 'USD')", name=op.f("ck_gastos_fijos_valid_moneda")),
        sa.CheckConstraint(
            "vigente_hasta IS NULL OR vigente_hasta >= vigente_desde",
            name=op.f("ck_gastos_fijos_valid_vigencia"),
        ),
        postgresql.ExcludeConstraint(
            (sa.literal_column("lower(concepto)"), "="),
            (sa.literal_column("daterange(vigente_desde, vigente_hasta, '[]')"), "&&"),
            using="gist",
            name="ex_gastos_fijos_no_overlap",
        ),
        sa.ForeignKeyConstraint(
            ["categoria_id"],
            ["negocio.categorias.id_categoria"],
            name=op.f("fk_gastos_fijos_categoria_id_categorias"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id_gasto_fijo", name=op.f("pk_gastos_fijos")),
        schema="negocio",
    )
    op.create_index(
        "ix_gastos_fijos_categoria_id",
        "gastos_fijos",
        ["categoria_id"],
        unique=False,
        schema="negocio",
    )
    op.create_index(
        "ix_gastos_fijos_vigencia",
        "gastos_fijos",
        ["vigente_desde", "vigente_hasta"],
        unique=False,
        schema="negocio",
    )


def downgrade() -> None:
    """Drop `negocio.gastos_fijos` and its indexes/constraints."""
    op.drop_index("ix_gastos_fijos_vigencia", table_name="gastos_fijos", schema="negocio")
    op.drop_index("ix_gastos_fijos_categoria_id", table_name="gastos_fijos", schema="negocio")
    op.drop_table("gastos_fijos", schema="negocio")
