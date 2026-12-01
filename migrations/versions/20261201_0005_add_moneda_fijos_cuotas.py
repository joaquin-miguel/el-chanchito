"""Add moneda (ARS / USD) column to gastos_fijos and compras_cuotas.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-01 21:25:00-03:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "negocio"


def upgrade() -> None:
    op.add_column(
        "gastos_fijos",
        sa.Column(
            "moneda",
            sa.CHAR(length=3),
            server_default=sa.text("'ARS'"),
            nullable=False,
        ),
        schema=SCHEMA,
    )
    op.create_check_constraint(
        op.f("ck_gastos_fijos_moneda_valida"),
        "gastos_fijos",
        "moneda IN ('ARS', 'USD')",
        schema=SCHEMA,
    )

    op.add_column(
        "compras_cuotas",
        sa.Column(
            "moneda",
            sa.CHAR(length=3),
            server_default=sa.text("'ARS'"),
            nullable=False,
        ),
        schema=SCHEMA,
    )
    op.create_check_constraint(
        op.f("ck_compras_cuotas_moneda_valida"),
        "compras_cuotas",
        "moneda IN ('ARS', 'USD')",
        schema=SCHEMA,
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("ck_compras_cuotas_moneda_valida"),
        "compras_cuotas",
        type_="check",
        schema=SCHEMA,
    )
    op.drop_column("compras_cuotas", "moneda", schema=SCHEMA)

    op.drop_constraint(
        op.f("ck_gastos_fijos_moneda_valida"),
        "gastos_fijos",
        type_="check",
        schema=SCHEMA,
    )
    op.drop_column("gastos_fijos", "moneda", schema=SCHEMA)
