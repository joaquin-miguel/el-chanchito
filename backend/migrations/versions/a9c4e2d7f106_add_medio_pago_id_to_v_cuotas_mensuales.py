"""add medio_pago_id to v_cuotas_mensuales view

Revision ID: a9c4e2d7f106
Revises: f3a7c9e1b408
Create Date: 2026-12-21 02:05:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op

revision: str = "a9c4e2d7f106"
down_revision: str | Sequence[str] | None = "f3a7c9e1b408"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Append `medio_pago_id` at the end so `CREATE OR REPLACE VIEW` preserves column order and grants.
UPGRADE_V_CUOTAS_MENSUALES_SQL = """
CREATE OR REPLACE VIEW negocio.v_cuotas_mensuales
WITH (security_invoker = true) AS
WITH financed AS (
    SELECT
        cc.id_cuota,
        cc.concepto,
        cc.categoria_id,
        cc.medio_pago_id,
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
        f.medio_pago_id,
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
    )::numeric(14, 2) AS monto,
    c.medio_pago_id
FROM cent_parts AS c
CROSS JOIN LATERAL generate_series(0, c.cant_cuotas - 1) AS gs(idx)
"""

DOWNGRADE_V_CUOTAS_MENSUALES_SQL = """
CREATE VIEW negocio.v_cuotas_mensuales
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
    """Expose nullable `medio_pago_id` on `negocio.v_cuotas_mensuales`."""
    op.execute(UPGRADE_V_CUOTAS_MENSUALES_SQL)


def downgrade() -> None:
    """Restore previous `negocio.v_cuotas_mensuales` definition without `medio_pago_id`."""
    # PostgreSQL forbids dropping a view column via `CREATE OR REPLACE VIEW`.
    op.execute("DROP VIEW IF EXISTS negocio.v_cuotas_mensuales")
    op.execute(DOWNGRADE_V_CUOTAS_MENSUALES_SQL)
