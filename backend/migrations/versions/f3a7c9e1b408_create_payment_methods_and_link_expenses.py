"""create payment methods table and link expenses

Revision ID: f3a7c9e1b408
Revises: d4f8a1b9c205
Create Date: 2026-12-21 01:15:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f3a7c9e1b408"
down_revision: str | Sequence[str] | None = "d4f8a1b9c205"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

EXPENSE_TABLES: tuple[str, ...] = (
    "gastos_variables",
    "gastos_fijos",
    "compras_cuotas",
)


def upgrade() -> None:
    """Create `negocio.medios_pago` (unseeded) and add nullable FKs on expense tables."""
    op.create_table(
        "medios_pago",
        sa.Column("id_medio_pago", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("nombre", sa.String(length=60), nullable=False),
        sa.Column("tipo", sa.String(length=20), nullable=False),
        sa.Column("ultimos_digitos", sa.String(length=4), nullable=True),
        sa.Column("dia_cierre", sa.SmallInteger(), nullable=True),
        sa.Column("dia_vencimiento", sa.SmallInteger(), nullable=True),
        sa.Column(
            "activo",
            sa.Boolean(),
            server_default=sa.text("true"),
            nullable=False,
        ),
        sa.CheckConstraint("btrim(nombre) <> ''", name=op.f("ck_medios_pago_nombre_not_blank")),
        sa.CheckConstraint(
            "tipo IN ('credito', 'debito', 'efectivo', 'transferencia')",
            name=op.f("ck_medios_pago_valid_tipo"),
        ),
        sa.CheckConstraint(
            "ultimos_digitos IS NULL OR "
            "(tipo IN ('credito', 'debito') AND ultimos_digitos ~ '^[0-9]{4}$')",
            name=op.f("ck_medios_pago_valid_ultimos_digitos"),
        ),
        sa.CheckConstraint(
            "dia_cierre IS NULL OR (tipo = 'credito' AND dia_cierre BETWEEN 1 AND 31)",
            name=op.f("ck_medios_pago_valid_dia_cierre"),
        ),
        sa.CheckConstraint(
            "dia_vencimiento IS NULL OR (tipo = 'credito' AND dia_vencimiento BETWEEN 1 AND 31)",
            name=op.f("ck_medios_pago_valid_dia_vencimiento"),
        ),
        sa.PrimaryKeyConstraint("id_medio_pago", name=op.f("pk_medios_pago")),
        schema="negocio",
    )
    op.create_index(
        "uq_medios_pago_nombre_lower",
        "medios_pago",
        [sa.literal_column("lower(nombre)")],
        unique=True,
        schema="negocio",
    )

    for table_name in EXPENSE_TABLES:
        op.add_column(
            table_name,
            sa.Column("medio_pago_id", sa.Integer(), nullable=True),
            schema="negocio",
        )
        op.create_foreign_key(
            op.f(f"fk_{table_name}_medio_pago_id_medios_pago"),
            table_name,
            "medios_pago",
            ["medio_pago_id"],
            ["id_medio_pago"],
            source_schema="negocio",
            referent_schema="negocio",
            ondelete="RESTRICT",
        )
        op.create_index(
            f"ix_{table_name}_medio_pago_id",
            table_name,
            ["medio_pago_id"],
            unique=False,
            schema="negocio",
        )


def downgrade() -> None:
    """Drop `medio_pago_id` FKs from expense tables and drop `negocio.medios_pago`."""
    for table_name in reversed(EXPENSE_TABLES):
        op.drop_index(f"ix_{table_name}_medio_pago_id", table_name=table_name, schema="negocio")
        op.drop_constraint(
            op.f(f"fk_{table_name}_medio_pago_id_medios_pago"),
            table_name,
            schema="negocio",
            type_="foreignkey",
        )
        op.drop_column(table_name, "medio_pago_id", schema="negocio")

    op.drop_index("uq_medios_pago_nombre_lower", table_name="medios_pago", schema="negocio")
    op.drop_table("medios_pago", schema="negocio")
