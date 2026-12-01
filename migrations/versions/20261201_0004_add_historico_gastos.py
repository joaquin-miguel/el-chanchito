"""Add historico_gastos_mensuales table for pre-app monthly expense totals.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-01 01:30:00-03:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCHEMA = "negocio"


def upgrade() -> None:
    op.create_table(
        "historico_gastos_mensuales",
        sa.Column("mes", sa.Date(), nullable=False),
        sa.Column("gasto_total", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column(
            "fuente",
            sa.String(length=30),
            server_default=sa.text("'excel'"),
            nullable=False,
        ),
        sa.Column(
            "creado_en",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("mes", name=op.f("pk_historico_gastos_mensuales")),
        sa.CheckConstraint(
            "EXTRACT(DAY FROM mes) = 1",
            name=op.f("ck_historico_gastos_mensuales_mes_dia_uno"),
        ),
        sa.CheckConstraint(
            "gasto_total > 0",
            name=op.f("ck_historico_gastos_mensuales_gasto_total_positivo"),
        ),
        schema=SCHEMA,
    )


def downgrade() -> None:
    op.drop_table("historico_gastos_mensuales", schema=SCHEMA)
