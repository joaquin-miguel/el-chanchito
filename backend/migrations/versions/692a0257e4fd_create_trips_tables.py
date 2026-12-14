"""create trips tables

Revision ID: 692a0257e4fd
Revises: 5a4106487ba3
Create Date: 2026-12-14 01:41:33.647279
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "692a0257e4fd"
down_revision: str | Sequence[str] | None = "5a4106487ba3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create `negocio.viajes` and `negocio.viaje_items` tables."""
    op.create_table(
        "viajes",
        sa.Column("id_viaje", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("nombre", sa.String(length=120), nullable=False),
        sa.Column("destino", sa.String(length=120), nullable=False),
        sa.Column("fecha_inicio", sa.Date(), nullable=False),
        sa.Column("fecha_fin", sa.Date(), nullable=True),
        sa.Column("notas", sa.String(length=500), nullable=True),
        sa.CheckConstraint("btrim(nombre) <> ''", name=op.f("ck_viajes_nombre_not_blank")),
        sa.CheckConstraint("btrim(destino) <> ''", name=op.f("ck_viajes_destino_not_blank")),
        sa.CheckConstraint(
            "fecha_fin IS NULL OR fecha_fin >= fecha_inicio",
            name=op.f("ck_viajes_valid_fechas"),
        ),
        sa.CheckConstraint(
            "notas IS NULL OR btrim(notas) <> ''",
            name=op.f("ck_viajes_notas_not_blank"),
        ),
        sa.PrimaryKeyConstraint("id_viaje", name=op.f("pk_viajes")),
        schema="negocio",
    )
    op.create_index(
        "ix_viajes_fecha_inicio",
        "viajes",
        ["fecha_inicio"],
        unique=False,
        schema="negocio",
    )

    op.create_table(
        "viaje_items",
        sa.Column("id_viaje_item", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("viaje_id", sa.Integer(), nullable=False),
        sa.Column("categoria", sa.String(length=60), nullable=False),
        sa.Column("concepto", sa.String(length=120), nullable=False),
        sa.Column("monto", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("moneda", sa.String(length=3), nullable=False),
        sa.Column(
            "estado",
            sa.String(length=16),
            server_default=sa.text("'estimado'"),
            nullable=False,
        ),
        sa.Column("tipo_cambio_manual", sa.Numeric(precision=12, scale=4), nullable=True),
        sa.CheckConstraint(
            "btrim(categoria) <> ''", name=op.f("ck_viaje_items_categoria_not_blank")
        ),
        sa.CheckConstraint("btrim(concepto) <> ''", name=op.f("ck_viaje_items_concepto_not_blank")),
        sa.CheckConstraint("monto > 0", name=op.f("ck_viaje_items_monto_positive")),
        sa.CheckConstraint(
            "moneda IN ('ARS', 'USD', 'EUR', 'BRL', 'CLP', 'UYU')",
            name=op.f("ck_viaje_items_valid_moneda"),
        ),
        sa.CheckConstraint(
            "estado IN ('estimado', 'reservado', 'pagado')",
            name=op.f("ck_viaje_items_valid_estado"),
        ),
        sa.CheckConstraint(
            "tipo_cambio_manual IS NULL OR tipo_cambio_manual > 0",
            name=op.f("ck_viaje_items_tipo_cambio_manual_positive"),
        ),
        sa.CheckConstraint(
            "moneda IN ('ARS', 'USD') OR tipo_cambio_manual IS NOT NULL",
            name=op.f("ck_viaje_items_manual_rate_required_for_non_usd"),
        ),
        sa.CheckConstraint(
            "moneda <> 'ARS' OR tipo_cambio_manual IS NULL",
            name=op.f("ck_viaje_items_no_manual_rate_for_ars"),
        ),
        sa.ForeignKeyConstraint(
            ["viaje_id"],
            ["negocio.viajes.id_viaje"],
            name=op.f("fk_viaje_items_viaje_id_viajes"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id_viaje_item", name=op.f("pk_viaje_items")),
        schema="negocio",
    )
    op.create_index(
        "ix_viaje_items_viaje_id",
        "viaje_items",
        ["viaje_id"],
        unique=False,
        schema="negocio",
    )


def downgrade() -> None:
    """Drop `negocio.viaje_items` and `negocio.viajes` tables."""
    op.drop_index("ix_viaje_items_viaje_id", table_name="viaje_items", schema="negocio")
    op.drop_table("viaje_items", schema="negocio")

    op.drop_index("ix_viajes_fecha_inicio", table_name="viajes", schema="negocio")
    op.drop_table("viajes", schema="negocio")
