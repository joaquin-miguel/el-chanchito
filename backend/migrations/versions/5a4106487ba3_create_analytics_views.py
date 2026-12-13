"""create analytics views

Revision ID: 5a4106487ba3
Revises: e0162b84cde4
Create Date: 2026-12-11 22:40:46.832994
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "5a4106487ba3"
down_revision: str | Sequence[str] | None = "e0162b84cde4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Keep financing precedence and cent-splitting parity with `modules/installments/domain.py`.
CREATE_V_CUOTAS_MENSUALES_SQL = """
CREATE OR REPLACE VIEW negocio.v_cuotas_mensuales
WITH (security_invoker = true) AS
WITH financed AS (
    SELECT
        cc.id_cuota,
        cc.concepto,
        cc.categoria_id,
        cc.moneda,
        cc.cant_cuotas,
        cc.mes_primera_cuota,
        CASE
            WHEN cc.monto_cuota_real IS NOT NULL
                THEN ROUND(cc.monto_cuota_real * cc.cant_cuotas, 2)
            WHEN cc.tasa_interes_pct > 0 THEN ROUND(
                (cc.monto_total * (100::numeric + cc.tasa_interes_pct)) / 100::numeric,
                2
            )
            ELSE cc.monto_total
        END AS total_financiado
    FROM negocio.compras_cuotas AS cc
),
cent_parts AS (
    SELECT
        f.id_cuota,
        f.concepto,
        f.categoria_id,
        f.moneda,
        f.cant_cuotas,
        f.mes_primera_cuota,
        ((f.total_financiado * 100)::bigint / f.cant_cuotas) AS base_cents,
        ((f.total_financiado * 100)::bigint % f.cant_cuotas) AS remainder_cents
    FROM financed AS f
)
SELECT
    c.id_cuota,
    c.concepto,
    c.categoria_id,
    c.moneda,
    (gs.idx + 1)::integer AS numero_cuota,
    c.cant_cuotas,
    (c.mes_primera_cuota + make_interval(months => gs.idx))::date AS mes,
    (
        (c.base_cents + CASE WHEN gs.idx < c.remainder_cents THEN 1 ELSE 0 END)::numeric
        / 100::numeric
    )::numeric(14, 2) AS monto
FROM cent_parts AS c
CROSS JOIN LATERAL generate_series(0, c.cant_cuotas - 1) AS gs(idx)
"""


def upgrade() -> None:
    """Create real-time analytics SQL views under schema `negocio`."""
    op.execute(CREATE_V_CUOTAS_MENSUALES_SQL)


def downgrade() -> None:
    """Drop analytics SQL views created by this revision."""
    op.execute("DROP VIEW IF EXISTS negocio.v_cuotas_mensuales")
