"""CLI to load 6 months of synthetic demo data into an empty database.

Usage:
    uv run python scripts/seed_demo.py
    uv run python scripts/seed_demo.py --allow-non-empty
"""

import argparse
import sys

from sqlalchemy.orm import Session

from core.config import get_settings
from core.db import create_db_engine
from core.exceptions import DomainError
from services.demo_seed import seed_demo_data


def main(argv: list[str] | None = None) -> int:
    """Populate synthetic demo records and report a summary."""
    parser = argparse.ArgumentParser(
        description="Carga 6 meses de datos sintéticos de ejemplo para demo/portfolio."
    )
    parser.add_argument(
        "--allow-non-empty",
        action="store_true",
        help="Permite insertar datos de ejemplo aunque ya existan movimientos en la base.",
    )
    args = parser.parse_args(argv)

    engine = create_db_engine(get_settings().database_url.get_secret_value())
    try:
        with Session(engine) as session, session.begin():
            summary = seed_demo_data(session, allow_non_empty=args.allow_non_empty)
    except DomainError as error:
        print(f"Aviso: {error}")
        return 0
    finally:
        engine.dispose()

    print(
        "Datos de ejemplo cargados correctamente:\n"
        f"  • Ingresos:          {summary.incomes}\n"
        f"  • Gastos fijos:      {summary.fixed_expense_rows} vigencias (SCD2)\n"
        f"  • Gastos variables:  {summary.variable_expenses}\n"
        f"  • Compras en cuotas: {summary.installment_purchases}\n"
        f"  • Cotizaciones:      {summary.exchange_rates}\n"
        f"  • Viajes / ítems:    {summary.trips} / {summary.trip_items}\n"
        "\nSiguiente paso para ver los gráficos de Análisis:\n"
        "  uv run --env-file .env dbt build --project-dir dbt --profiles-dir dbt"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
