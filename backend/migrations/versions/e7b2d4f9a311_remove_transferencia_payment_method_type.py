"""remove transferencia payment method type

Revision ID: e7b2d4f9a311
Revises: a9c4e2d7f106
Create Date: 2026-12-24 23:05:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "e7b2d4f9a311"
down_revision: str | Sequence[str] | None = "a9c4e2d7f106"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Convert any existing `transferencia` rows to `debito` and tighten `valid_tipo`."""
    # Preserve historical rows and FKs before narrowing the CHECK constraint; existing
    # `transferencia` rows have NULL card/billing metadata, which stays valid under `debito`.
    op.execute("UPDATE negocio.medios_pago SET tipo = 'debito' WHERE tipo = 'transferencia'")
    op.drop_constraint(
        op.f("ck_medios_pago_valid_tipo"),
        "medios_pago",
        schema="negocio",
        type_="check",
    )
    op.create_check_constraint(
        op.f("ck_medios_pago_valid_tipo"),
        "medios_pago",
        "tipo IN ('credito', 'debito', 'efectivo')",
        schema="negocio",
    )


def downgrade() -> None:
    """Re-allow `transferencia` in `valid_tipo` (previously merged rows remain `debito`)."""
    op.drop_constraint(
        op.f("ck_medios_pago_valid_tipo"),
        "medios_pago",
        schema="negocio",
        type_="check",
    )
    op.create_check_constraint(
        op.f("ck_medios_pago_valid_tipo"),
        "medios_pago",
        "tipo IN ('credito', 'debito', 'efectivo', 'transferencia')",
        schema="negocio",
    )
