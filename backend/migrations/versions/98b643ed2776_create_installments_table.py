"""create installments table

Revision ID: 98b643ed2776
Revises: e646a82baac1
Create Date: 2026-12-11 21:38:56.211657
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "98b643ed2776"
down_revision: str | Sequence[str] | None = "e646a82baac1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create `negocio.compras_cuotas` for installment purchases (schedules computed on the fly)."""
    op.create_table(
        "compras_cuotas",
        sa.Column("id_cuota", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("concepto", sa.String(length=120), nullable=False),
        sa.Column("categoria_id", sa.Integer(), nullable=False),
        sa.Column("monto_total", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("moneda", sa.String(length=3), nullable=False),
        sa.Column("cant_cuotas", sa.Integer(), nullable=False),
        sa.Column("mes_primera_cuota", sa.Date(), nullable=False),
        sa.Column(
            "tasa_interes_pct",
            sa.Numeric(precision=7, scale=4),
            server_default=sa.text("0.0000"),
            nullable=False,
        ),
        sa.Column("monto_cuota_real", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column("fecha_compra", sa.Date(), nullable=True),
        sa.CheckConstraint(
            "btrim(concepto) <> ''",
            name=op.f("ck_compras_cuotas_concepto_not_blank"),
        ),
        sa.CheckConstraint("monto_total > 0", name=op.f("ck_compras_cuotas_monto_total_positive")),
        sa.CheckConstraint("moneda IN ('ARS', 'USD')", name=op.f("ck_compras_cuotas_valid_moneda")),
        sa.CheckConstraint(
            "cant_cuotas >= 1 AND cant_cuotas <= 120",
            name=op.f("ck_compras_cuotas_valid_cant_cuotas"),
        ),
        sa.CheckConstraint(
            "EXTRACT(DAY FROM mes_primera_cuota) = 1",
            name=op.f("ck_compras_cuotas_mes_primera_cuota_day_one"),
        ),
        sa.CheckConstraint(
            "tasa_interes_pct >= 0",
            name=op.f("ck_compras_cuotas_tasa_interes_non_negative"),
        ),
        sa.CheckConstraint(
            "monto_cuota_real IS NULL OR monto_cuota_real > 0",
            name=op.f("ck_compras_cuotas_monto_cuota_real_positive"),
        ),
        sa.ForeignKeyConstraint(
            ["categoria_id"],
            ["negocio.categorias.id_categoria"],
            name=op.f("fk_compras_cuotas_categoria_id_categorias"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id_cuota", name=op.f("pk_compras_cuotas")),
        schema="negocio",
    )
    op.create_index(
        "ix_compras_cuotas_categoria_id",
        "compras_cuotas",
        ["categoria_id"],
        unique=False,
        schema="negocio",
    )
    op.create_index(
        "ix_compras_cuotas_mes_primera_cuota",
        "compras_cuotas",
        ["mes_primera_cuota"],
        unique=False,
        schema="negocio",
    )


def downgrade() -> None:
    """Drop `negocio.compras_cuotas` and its indexes/constraints."""
    op.drop_index(
        "ix_compras_cuotas_mes_primera_cuota",
        table_name="compras_cuotas",
        schema="negocio",
    )
    op.drop_index("ix_compras_cuotas_categoria_id", table_name="compras_cuotas", schema="negocio")
    op.drop_table("compras_cuotas", schema="negocio")
