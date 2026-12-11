"""create settings rates and investments tables

Revision ID: e0162b84cde4
Revises: 98b643ed2776
Create Date: 2026-12-11 22:11:13.003967
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e0162b84cde4"
down_revision: str | Sequence[str] | None = "98b643ed2776"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Self-contained seed snapshot so future code changes never alter historical migrations.
INITIAL_SETTINGS: tuple[dict[str, str], ...] = ({"clave": "dolar_referencia", "valor": "mep"},)


def upgrade() -> None:
    """Create `configuracion` (with default seed), `cotizaciones`, and `inversiones`."""
    op.create_table(
        "configuracion",
        sa.Column("id_configuracion", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("clave", sa.String(length=60), nullable=False),
        sa.Column("valor", sa.String(length=120), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("btrim(clave) <> ''", name=op.f("ck_configuracion_clave_not_blank")),
        sa.CheckConstraint("btrim(valor) <> ''", name=op.f("ck_configuracion_valor_not_blank")),
        sa.PrimaryKeyConstraint("id_configuracion", name=op.f("pk_configuracion")),
        sa.UniqueConstraint("clave", name=op.f("uq_configuracion_clave")),
        schema="negocio",
    )

    configuracion_table = sa.table(
        "configuracion",
        sa.column("clave", sa.String(length=60)),
        sa.column("valor", sa.String(length=120)),
        schema="negocio",
    )
    op.bulk_insert(configuracion_table, list(INITIAL_SETTINGS))

    op.create_table(
        "cotizaciones",
        sa.Column("id_cotizacion", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("fecha", sa.Date(), nullable=False),
        sa.Column("moneda", sa.String(length=3), nullable=False),
        sa.Column("tipo", sa.String(length=20), nullable=False),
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
        sa.CheckConstraint("moneda IN ('USD')", name=op.f("ck_cotizaciones_valid_moneda")),
        sa.CheckConstraint("tipo IN ('mep', 'oficial')", name=op.f("ck_cotizaciones_valid_tipo")),
        sa.CheckConstraint(
            "compra IS NULL OR compra > 0",
            name=op.f("ck_cotizaciones_compra_positive"),
        ),
        sa.CheckConstraint("venta > 0", name=op.f("ck_cotizaciones_venta_positive")),
        sa.CheckConstraint("btrim(fuente) <> ''", name=op.f("ck_cotizaciones_fuente_not_blank")),
        sa.PrimaryKeyConstraint("id_cotizacion", name=op.f("pk_cotizaciones")),
        sa.UniqueConstraint(
            "fecha",
            "moneda",
            "tipo",
            name=op.f("uq_cotizaciones_fecha_moneda_tipo"),
        ),
        schema="negocio",
    )
    op.create_index(
        "ix_cotizaciones_moneda_tipo_fecha",
        "cotizaciones",
        ["moneda", "tipo", "fecha"],
        unique=False,
        schema="negocio",
    )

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


def downgrade() -> None:
    """Drop `inversiones`, `cotizaciones`, and `configuracion`."""
    op.drop_index("ix_inversiones_fecha", table_name="inversiones", schema="negocio")
    op.drop_table("inversiones", schema="negocio")

    op.drop_index("ix_cotizaciones_moneda_tipo_fecha", table_name="cotizaciones", schema="negocio")
    op.drop_table("cotizaciones", schema="negocio")

    op.drop_table("configuracion", schema="negocio")
