"""Guarded CLI to wipe and re-seed a PUBLIC DEMO database atomically.

Safety interlock: requires BOTH the environment variable ``ALLOW_DEMO_RESET=true``
AND the explicit flag ``--confirm-reset-demo`` so it can never wipe a personal DB by
accident.

Usage (CI / public demo only):
    ALLOW_DEMO_RESET=true uv run python scripts/reset_demo.py --confirm-reset-demo
"""

import argparse
import os
import sys

from sqlalchemy.orm import Session

from core.config import get_settings
from core.db import create_db_engine
from services.demo_seed import reset_demo_data


def main(argv: list[str] | None = None) -> int:
    """Reset the demo database after verifying both explicit safety locks."""
    parser = argparse.ArgumentParser(
        description="Reinicia la base de DEMO pública y recarga los 6 meses sintéticos."
    )
    parser.add_argument(
        "--confirm-reset-demo",
        action="store_true",
        help="Confirmación obligatoria para borrar y recargar los datos de la base DEMO.",
    )
    args = parser.parse_args(argv)

    if not args.confirm_reset_demo:
        print(
            "Error: falta --confirm-reset-demo. Este script borra todos los movimientos "
            "de la base destino y solo debe usarse en entornos de demo.",
            file=sys.stderr,
        )
        return 2

    if os.environ.get("ALLOW_DEMO_RESET") != "true":
        print(
            "Error: ALLOW_DEMO_RESET debe valer exactamente 'true' para habilitar el reinicio "
            "de la demo (protección contra ejecución accidental sobre tu base personal).",
            file=sys.stderr,
        )
        return 2

    engine = create_db_engine(get_settings().database_url.get_secret_value())
    try:
        with Session(engine) as session, session.begin():
            summary = reset_demo_data(session)
    finally:
        engine.dispose()

    print(
        "Base DEMO reiniciada correctamente:\n"
        f"  • Ingresos:          {summary.incomes}\n"
        f"  • Gastos fijos:      {summary.fixed_expense_rows} vigencias (SCD2)\n"
        f"  • Gastos variables:  {summary.variable_expenses}\n"
        f"  • Compras en cuotas: {summary.installment_purchases}\n"
        f"  • Cotizaciones:      {summary.exchange_rates}\n"
        f"  • Viajes / ítems:    {summary.trips} / {summary.trip_items}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
