"""create movements tables

Revision ID: 94b07422bea8
Revises: cfcc68e762bd
Create Date: 2026-12-11 16:03:16.150343
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "94b07422bea8"
down_revision: str | Sequence[str] | None = "cfcc68e762bd"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create `negocio.ingresos` and `negocio.gastos_variables` with domain constraints."""
    op.create_table(
        "ingresos",
        sa.Column("id_ingreso", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("fecha", sa.Date(), nullable=False),
        sa.Column("concepto", sa.String(length=120), nullable=False),
        sa.Column("tipo", sa.String(length=16), nullable=False),
        sa.Column("monto", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("moneda", sa.String(length=3), nullable=False),
        sa.CheckConstraint("btrim(concepto) <> ''", name=op.f("ck_ingresos_concepto_not_blank")),
        sa.CheckConstraint("moneda IN ('ARS', 'USD')", name=op.f("ck_ingresos_valid_moneda")),
        sa.CheckConstraint(
            "tipo IN ('sueldo', 'bono', 'otro')", name=op.f("ck_ingresos_valid_tipo")
        ),
        sa.CheckConstraint("monto > 0", name=op.f("ck_ingresos_monto_positive")),
        sa.PrimaryKeyConstraint("id_ingreso", name=op.f("pk_ingresos")),
        schema="negocio",
    )
    op.create_index("ix_ingresos_fecha", "ingresos", ["fecha"], unique=False, schema="negocio")

    op.create_table(
        "gastos_variables",
        sa.Column("id_gasto_variable", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("fecha", sa.Date(), nullable=False),
        sa.Column("concepto", sa.String(length=120), nullable=True),
        sa.Column("categoria_id", sa.Integer(), nullable=False),
        sa.Column("monto", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.CheckConstraint(
            "concepto IS NULL OR btrim(concepto) <> ''",
            name=op.f("ck_gastos_variables_concepto_not_blank"),
        ),
        sa.CheckConstraint("monto > 0", name=op.f("ck_gastos_variables_monto_positive")),
        sa.ForeignKeyConstraint(
            ["categoria_id"],
            ["negocio.categorias.id_categoria"],
            name=op.f("fk_gastos_variables_categoria_id_categorias"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id_gasto_variable", name=op.f("pk_gastos_variables")),
        schema="negocio",
    )
    op.create_index(
        "ix_gastos_variables_categoria_id",
        "gastos_variables",
        ["categoria_id"],
        unique=False,
        schema="negocio",
    )
    op.create_index(
        "ix_gastos_variables_fecha",
        "gastos_variables",
        ["fecha"],
        unique=False,
        schema="negocio",
    )


def downgrade() -> None:
    """Drop `negocio.gastos_variables` and `negocio.ingresos`."""
    op.drop_index("ix_gastos_variables_fecha", table_name="gastos_variables", schema="negocio")
    op.drop_index(
        "ix_gastos_variables_categoria_id",
        table_name="gastos_variables",
        schema="negocio",
    )
    op.drop_table("gastos_variables", schema="negocio")
    op.drop_index("ix_ingresos_fecha", table_name="ingresos", schema="negocio")
    op.drop_table("ingresos", schema="negocio")
