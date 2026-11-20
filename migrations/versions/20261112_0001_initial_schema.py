"""Initial schema: five core tables, configuration and category seed.

Revision ID: 0001
Revises:
Create Date: 2026-11-12 00:00:00-03:00

Values (enums, limits, seed rows) are hard-coded on purpose: a migration is a frozen
snapshot and must not change behavior when application code evolves.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "negocio"
MONEY = sa.Numeric(14, 2)

CATEGORIES = (
    "Vivienda",
    "Servicios",
    "Comida",
    "Transporte",
    "Salud",
    "Salidas y ocio",
    "Suscripciones",
    "Compras",
    "Educación",
    "Otros",
)

SETTINGS = (
    {
        "clave": "cotizacion_referencia",
        "valor": "mep",
        "descripcion": "Tipo de cotización usada para valuar el ahorro en dólares.",
    },
    {
        "clave": "moneda_base",
        "valor": "ARS",
        "descripcion": "Moneda en la que se expresan los reportes.",
    },
)


def _id(*, small: bool = False) -> sa.Column[int]:
    return sa.Column(
        "id",
        sa.SmallInteger() if small else sa.BigInteger(),
        sa.Identity(always=True),
        nullable=False,
    )


def _created_at() -> sa.Column[object]:
    return sa.Column(
        "creado_en",
        sa.DateTime(timezone=True),
        server_default=sa.text("now()"),
        nullable=False,
    )


def _category_fk(table: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        ["categoria_id"],
        [f"{SCHEMA}.categorias.id"],
        name=op.f(f"fk_{table}_categoria_id_categorias"),
        ondelete="RESTRICT",
    )


def upgrade() -> None:
    # Already created by the Docker init script; kept idempotent for external Postgres
    # providers (Neon, Supabase) where the migrator may be allowed to create it.
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")

    categorias = op.create_table(
        "categorias",
        _id(small=True),
        sa.Column("nombre", sa.String(50), nullable=False),
        _created_at(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_categorias")),
        sa.UniqueConstraint("nombre", name=op.f("uq_categorias_nombre")),
        schema=SCHEMA,
    )

    op.create_table(
        "ingresos",
        _id(),
        sa.Column("fecha", sa.Date(), nullable=False),
        sa.Column("concepto", sa.String(200), nullable=False),
        sa.Column("tipo", sa.String(20), nullable=False),
        sa.Column("monto", MONEY, nullable=False),
        sa.Column("moneda", sa.CHAR(3), server_default=sa.text("'ARS'"), nullable=False),
        _created_at(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ingresos")),
        sa.CheckConstraint("monto > 0", name=op.f("ck_ingresos_monto_positivo")),
        sa.CheckConstraint(
            "tipo IN ('sueldo', 'bono', 'otro')", name=op.f("ck_ingresos_tipo_valido")
        ),
        sa.CheckConstraint("moneda IN ('ARS', 'USD')", name=op.f("ck_ingresos_moneda_valida")),
        schema=SCHEMA,
    )
    op.create_index(op.f("ix_ingresos_fecha"), "ingresos", ["fecha"], schema=SCHEMA)

    op.create_table(
        "gastos_fijos",
        _id(),
        sa.Column("concepto", sa.String(200), nullable=False),
        sa.Column("categoria_id", sa.SmallInteger(), nullable=False),
        sa.Column("monto", MONEY, nullable=False),
        sa.Column("vigente_desde", sa.Date(), nullable=False),
        sa.Column("vigente_hasta", sa.Date(), nullable=True),
        _created_at(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_gastos_fijos")),
        _category_fk("gastos_fijos"),
        sa.CheckConstraint("monto > 0", name=op.f("ck_gastos_fijos_monto_positivo")),
        sa.CheckConstraint(
            "vigente_hasta IS NULL OR vigente_hasta >= vigente_desde",
            name=op.f("ck_gastos_fijos_vigencia_valida"),
        ),
        # A concept cannot have two amounts in force on the same day.
        postgresql.ExcludeConstraint(
            ("concepto", "="),
            (sa.text("daterange(vigente_desde, vigente_hasta, '[]')"), "&&"),
            name=op.f("ex_gastos_fijos_vigencia_sin_solapamiento"),
            using="gist",
        ),
        schema=SCHEMA,
    )
    op.create_index(
        op.f("ix_gastos_fijos_categoria_id"), "gastos_fijos", ["categoria_id"], schema=SCHEMA
    )

    op.create_table(
        "gastos_variables",
        _id(),
        sa.Column("fecha", sa.Date(), nullable=False),
        sa.Column("concepto", sa.String(200), nullable=True),
        sa.Column("categoria_id", sa.SmallInteger(), nullable=False),
        sa.Column("monto", MONEY, nullable=False),
        _created_at(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_gastos_variables")),
        _category_fk("gastos_variables"),
        sa.CheckConstraint("monto > 0", name=op.f("ck_gastos_variables_monto_positivo")),
        schema=SCHEMA,
    )
    op.create_index(
        op.f("ix_gastos_variables_fecha"), "gastos_variables", ["fecha"], schema=SCHEMA
    )
    op.create_index(
        op.f("ix_gastos_variables_categoria_id"),
        "gastos_variables",
        ["categoria_id"],
        schema=SCHEMA,
    )

    op.create_table(
        "compras_cuotas",
        _id(),
        sa.Column("concepto", sa.String(200), nullable=False),
        sa.Column("categoria_id", sa.SmallInteger(), nullable=False),
        sa.Column("monto_total", MONEY, nullable=False),
        sa.Column("cant_cuotas", sa.SmallInteger(), nullable=False),
        sa.Column("mes_primera_cuota", sa.Date(), nullable=False),
        sa.Column(
            "tasa_interes_pct", sa.Numeric(7, 4), server_default=sa.text("0"), nullable=False
        ),
        sa.Column("monto_cuota_real", MONEY, nullable=True),
        sa.Column("fecha_compra", sa.Date(), nullable=True),
        _created_at(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_compras_cuotas")),
        _category_fk("compras_cuotas"),
        sa.CheckConstraint("monto_total > 0", name=op.f("ck_compras_cuotas_monto_total_positivo")),
        sa.CheckConstraint(
            "cant_cuotas BETWEEN 1 AND 120", name=op.f("ck_compras_cuotas_cant_cuotas_rango")
        ),
        sa.CheckConstraint(
            "EXTRACT(DAY FROM mes_primera_cuota) = 1",
            name=op.f("ck_compras_cuotas_mes_primera_cuota_dia_uno"),
        ),
        sa.CheckConstraint(
            "tasa_interes_pct >= 0", name=op.f("ck_compras_cuotas_tasa_interes_no_negativa")
        ),
        sa.CheckConstraint(
            "monto_cuota_real IS NULL OR monto_cuota_real > 0",
            name=op.f("ck_compras_cuotas_monto_cuota_real_positivo"),
        ),
        sa.CheckConstraint(
            "fecha_compra IS NULL OR fecha_compra < mes_primera_cuota + INTERVAL '1 month'",
            name=op.f("ck_compras_cuotas_fecha_compra_no_posterior"),
        ),
        schema=SCHEMA,
    )
    op.create_index(
        op.f("ix_compras_cuotas_categoria_id"), "compras_cuotas", ["categoria_id"], schema=SCHEMA
    )
    op.create_index(
        op.f("ix_compras_cuotas_mes_primera_cuota"),
        "compras_cuotas",
        ["mes_primera_cuota"],
        schema=SCHEMA,
    )

    op.create_table(
        "inversiones",
        _id(),
        sa.Column("fecha", sa.Date(), nullable=False),
        sa.Column("tipo", sa.String(30), nullable=False),
        sa.Column("monto_ars", MONEY, nullable=False),
        sa.Column("monto_usd", MONEY, nullable=False),
        sa.Column("cotizacion", sa.Numeric(12, 4), nullable=False),
        _created_at(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_inversiones")),
        sa.CheckConstraint(
            "tipo IN ('compra_usd', 'venta_usd', 'otro')", name=op.f("ck_inversiones_tipo_valido")
        ),
        sa.CheckConstraint("monto_ars > 0", name=op.f("ck_inversiones_monto_ars_positivo")),
        sa.CheckConstraint("monto_usd > 0", name=op.f("ck_inversiones_monto_usd_positivo")),
        sa.CheckConstraint("cotizacion > 0", name=op.f("ck_inversiones_cotizacion_positiva")),
        schema=SCHEMA,
    )
    op.create_index(op.f("ix_inversiones_fecha"), "inversiones", ["fecha"], schema=SCHEMA)

    configuracion = op.create_table(
        "configuracion",
        sa.Column("clave", sa.String(100), nullable=False),
        sa.Column("valor", sa.Text(), nullable=False),
        sa.Column("descripcion", sa.Text(), nullable=True),
        sa.Column(
            "actualizado_en",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("clave", name=op.f("pk_configuracion")),
        schema=SCHEMA,
    )

    # --- Seed -----------------------------------------------------------------
    op.bulk_insert(categorias, [{"nombre": name} for name in CATEGORIES])
    op.bulk_insert(configuracion, list(SETTINGS))


def downgrade() -> None:
    for table in (
        "configuracion",
        "inversiones",
        "compras_cuotas",
        "gastos_variables",
        "gastos_fijos",
        "ingresos",
        "categorias",
    ):
        op.drop_table(table, schema=SCHEMA)
    # btree_gist is left installed: it is owned by the bootstrap, not by this revision.

