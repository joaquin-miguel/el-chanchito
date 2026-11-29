"""Add viajes and viaje_items tables for the Trips module.

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-29 17:30:00-03:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "negocio"

TRIP_CATEGORIES = (
    "'Vuelos', 'Bus', 'Tren', 'Transporte local', 'Alojamiento', 'Comida', "
    "'Excursiones', 'Actividades', 'Seguro', 'Compras', 'Otros'"
)
TRIP_CURRENCIES = "'ARS', 'USD', 'EUR', 'BRL', 'CLP', 'UYU'"
TRIP_STATUSES = "'estimado', 'reservado', 'pagado'"


def upgrade() -> None:
    op.create_table(
        "viajes",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("nombre", sa.String(length=120), nullable=False),
        sa.Column("destino", sa.String(length=120), nullable=False),
        sa.Column("fecha_inicio", sa.Date(), nullable=False),
        sa.Column("fecha_fin", sa.Date(), nullable=True),
        sa.Column("notas", sa.String(length=500), nullable=True),
        sa.Column(
            "creado_en",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_viajes")),
        sa.CheckConstraint(
            "fecha_fin IS NULL OR fecha_fin >= fecha_inicio",
            name=op.f("ck_viajes_fechas_validas"),
        ),
        schema=SCHEMA,
    )
    op.create_index(op.f("ix_viajes_fecha_inicio"), "viajes", ["fecha_inicio"], schema=SCHEMA)

    op.create_table(
        "viaje_items",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("viaje_id", sa.BigInteger(), nullable=False),
        sa.Column("categoria", sa.String(length=30), nullable=False),
        sa.Column("concepto", sa.String(length=200), nullable=False),
        sa.Column("monto", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("moneda", sa.CHAR(length=3), nullable=False),
        sa.Column(
            "estado",
            sa.String(length=15),
            server_default=sa.text("'estimado'"),
            nullable=False,
        ),
        sa.Column("tipo_cambio_manual", sa.Numeric(precision=12, scale=4), nullable=True),
        sa.Column(
            "creado_en",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_viaje_items")),
        sa.ForeignKeyConstraint(
            ["viaje_id"],
            [f"{SCHEMA}.viajes.id"],
            name=op.f("fk_viaje_items_viaje_id_viajes"),
            ondelete="CASCADE",
        ),
        sa.CheckConstraint("monto > 0", name=op.f("ck_viaje_items_monto_positivo")),
        sa.CheckConstraint(
            f"categoria IN ({TRIP_CATEGORIES})",
            name=op.f("ck_viaje_items_categoria_valida"),
        ),
        sa.CheckConstraint(
            f"moneda IN ({TRIP_CURRENCIES})",
            name=op.f("ck_viaje_items_moneda_valida"),
        ),
        sa.CheckConstraint(
            f"estado IN ({TRIP_STATUSES})",
            name=op.f("ck_viaje_items_estado_valido"),
        ),
        sa.CheckConstraint(
            "tipo_cambio_manual IS NULL OR tipo_cambio_manual > 0",
            name=op.f("ck_viaje_items_tipo_cambio_manual_positivo"),
        ),
        schema=SCHEMA,
    )
    op.create_index(op.f("ix_viaje_items_viaje_id"), "viaje_items", ["viaje_id"], schema=SCHEMA)


def downgrade() -> None:
    op.drop_table("viaje_items", schema=SCHEMA)
    op.drop_table("viajes", schema=SCHEMA)
