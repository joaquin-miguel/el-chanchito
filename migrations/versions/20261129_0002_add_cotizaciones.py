"""Add daily exchange rates snapshot table (cotizaciones).

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-29 05:10:00-03:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "negocio"


def upgrade() -> None:
    op.create_table(
        "cotizaciones",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("fecha", sa.Date(), nullable=False),
        sa.Column("moneda", sa.CHAR(length=3), nullable=False),
        sa.Column("tipo", sa.String(length=30), nullable=False),
        sa.Column("compra", sa.Numeric(precision=12, scale=4), nullable=True),
        sa.Column("venta", sa.Numeric(precision=12, scale=4), nullable=False),
        sa.Column(
            "fuente",
            sa.String(length=30),
            server_default=sa.text("'dolarapi'"),
            nullable=False,
        ),
        sa.Column(
            "actualizado_en",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cotizaciones")),
        sa.UniqueConstraint(
            "fecha", "moneda", "tipo", name=op.f("uq_cotizaciones_fecha_moneda_tipo")
        ),
        sa.CheckConstraint(
            "compra IS NULL OR compra > 0", name=op.f("ck_cotizaciones_compra_positiva")
        ),
        sa.CheckConstraint("venta > 0", name=op.f("ck_cotizaciones_venta_positiva")),
        schema=SCHEMA,
    )
    op.create_index(op.f("ix_cotizaciones_fecha"), "cotizaciones", ["fecha"], schema=SCHEMA)


def downgrade() -> None:
    op.drop_table("cotizaciones", schema=SCHEMA)
