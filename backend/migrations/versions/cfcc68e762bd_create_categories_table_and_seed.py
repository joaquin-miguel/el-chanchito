"""create categories table and seed

Revision ID: cfcc68e762bd
Revises: 36266a6e39df
Create Date: 2026-12-11 15:35:29.851653
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "cfcc68e762bd"
down_revision: str | Sequence[str] | None = "36266a6e39df"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Self-contained seed snapshot so future code changes never alter historical migrations.
INITIAL_CATEGORIES: tuple[str, ...] = (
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


def upgrade() -> None:
    """Create `negocio.categorias` with case-insensitive uniqueness and seed 10 initial rows."""
    op.create_table(
        "categorias",
        sa.Column("id_categoria", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("nombre", sa.String(length=60), nullable=False),
        sa.CheckConstraint("btrim(nombre) <> ''", name=op.f("ck_categorias_nombre_not_blank")),
        sa.PrimaryKeyConstraint("id_categoria", name=op.f("pk_categorias")),
        schema="negocio",
    )
    op.create_index(
        "uq_categorias_nombre_lower",
        "categorias",
        [sa.literal_column("lower(nombre)")],
        unique=True,
        schema="negocio",
    )

    categorias_table = sa.table(
        "categorias",
        sa.column("nombre", sa.String(length=60)),
        schema="negocio",
    )
    op.bulk_insert(
        categorias_table,
        [{"nombre": nombre} for nombre in INITIAL_CATEGORIES],
    )


def downgrade() -> None:
    """Drop `negocio.categorias` and its case-insensitive unique index."""
    op.drop_index("uq_categorias_nombre_lower", table_name="categorias", schema="negocio")
    op.drop_table("categorias", schema="negocio")
