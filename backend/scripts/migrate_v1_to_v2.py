"""Local CLI to migrate personal finance data from el-chanchito v1 into v2 (`negocio`).

Safety guarantees:
- Reads v1 strictly inside a PostgreSQL `READ ONLY` session (`SOURCE_V1_DATABASE_URL`).
- Writes v2 inside a single atomic transaction using the least-privilege app role (`DATABASE_URL`).
- Runs in `--dry-run` mode by default unless `--apply` is passed explicitly.
- Blocks duplicate runs by requiring empty transactional tables in v2 (unless `--reset-target`
  is explicitly supplied for local/branch re-runs).
- Runs cent-exact reconciliation (`negocio.v_cuotas_mensuales` vs `installments/domain.py`)
  inside the open transaction and rolls back completely if even 1 cent differs.

Usage (from `backend/`):
    uv run python scripts/migrate_v1_to_v2.py --dry-run
    uv run python scripts/migrate_v1_to_v2.py --apply
    uv run python scripts/migrate_v1_to_v2.py --apply --reset-target
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Sequence
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlsplit

BACKEND_ROOT = Path(__file__).resolve().parents[1]
BACKEND_SRC = BACKEND_ROOT / "src"
for _path in (str(BACKEND_SRC), str(BACKEND_ROOT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import psycopg  # noqa: E402
from dotenv import load_dotenv  # noqa: E402
from psycopg.rows import TupleRow  # noqa: E402

from core.clock import APP_TIMEZONE_NAME  # noqa: E402
from core.money import ZERO_AMOUNT, to_decimal  # noqa: E402
from scripts.v1_migration import (  # noqa: E402
    AuditSnapshot,
    ExistingV2Category,
    MigrationPlan,
    OmittedTableSummary,
    V1CategoryRow,
    V1Dataset,
    V1FixedExpenseRow,
    V1IncomeRow,
    V1InstallmentRow,
    V1RateRow,
    V1SettingRow,
    V1TripItemRow,
    V1TripRow,
    V1VariableExpenseRow,
    build_migration_plan,
    compare_audit_snapshots,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
ENV_FILE = REPO_ROOT / ".env"

SQLALCHEMY_PSYCOPG_PREFIX = "postgresql+psycopg://"
LIBPQ_PREFIX = "postgresql://"

SOURCE_ENV_VAR = "SOURCE_V1_DATABASE_URL"
TARGET_ENV_VAR = "DATABASE_URL"

TRANSACTIONAL_TARGET_TABLES: tuple[str, ...] = (
    "ingresos",
    "gastos_variables",
    "gastos_fijos",
    "compras_cuotas",
    "viajes",
    "viaje_items",
)

# Deletion order respects foreign keys (`viaje_items` -> `viajes`) using DML `DELETE` only
# so the least-privilege app role never requires `TRUNCATE` or DDL permissions.
RESET_DELETE_ORDER: tuple[str, ...] = (
    "viaje_items",
    "viajes",
    "gastos_variables",
    "gastos_fijos",
    "compras_cuotas",
    "ingresos",
    "cotizaciones",
)

REQUIRED_V2_TABLES: tuple[str, ...] = (
    "categorias",
    "configuracion",
    "cotizaciones",
    "ingresos",
    "gastos_variables",
    "gastos_fijos",
    "compras_cuotas",
    "viajes",
    "viaje_items",
)


class MigrationError(RuntimeError):
    """Raised when schema checks, safety guards, or cent-exact reconciliation fail."""


# ---------------------------------------------------------------------------
# Strict runtime narrowing helpers for psycopg rows (zero float tolerance)
# ---------------------------------------------------------------------------


def _as_int(value: object, *, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise MigrationError(f"Expected integer for {label}, got {type(value).__name__}.")
    return value


def _as_str(value: object, *, label: str) -> str:
    if not isinstance(value, str):
        raise MigrationError(f"Expected string for {label}, got {type(value).__name__}.")
    return value


def _as_opt_str(value: object, *, label: str) -> str | None:
    if value is None:
        return None
    return _as_str(value, label=label)


def _as_date(value: object, *, label: str) -> date:
    if isinstance(value, datetime) or not isinstance(value, date):
        raise MigrationError(f"Expected date for {label}, got {type(value).__name__}.")
    return value


def _as_opt_date(value: object, *, label: str) -> date | None:
    if value is None:
        return None
    return _as_date(value, label=label)


def _as_datetime(value: object, *, label: str) -> datetime:
    if not isinstance(value, datetime):
        raise MigrationError(f"Expected datetime for {label}, got {type(value).__name__}.")
    return value


def _as_decimal(value: object, *, label: str) -> Decimal:
    if isinstance(value, (bool, float)) or not isinstance(value, (Decimal, int, str)):
        raise MigrationError(f"Expected Decimal for {label}, got {type(value).__name__}.")
    return to_decimal(value)


def _as_opt_decimal(value: object, *, label: str) -> Decimal | None:
    if value is None:
        return None
    return _as_decimal(value, label=label)


# ---------------------------------------------------------------------------
# DSN utilities & schema safeguards
# ---------------------------------------------------------------------------


def to_psycopg_dsn(database_url: str) -> str:
    """Convert a SQLAlchemy psycopg URL into a libpq DSN accepted by `psycopg.connect`."""
    cleaned = database_url.strip()
    if cleaned.startswith(SQLALCHEMY_PSYCOPG_PREFIX):
        return LIBPQ_PREFIX + cleaned.removeprefix(SQLALCHEMY_PSYCOPG_PREFIX)
    return cleaned


def redact_dsn(database_url: str) -> str:
    """Render a safe human-readable connection target without passwords or query secrets."""
    parsed = urlsplit(to_psycopg_dsn(database_url))
    user = parsed.username or "<user>"
    host = parsed.hostname or "<host>"
    port = f":{parsed.port}" if parsed.port else ""
    db_name = parsed.path.lstrip("/") or "<db>"
    return f"{user}@{host}{port}/{db_name}"


def resolve_database_url(cli_value: str | None, *, env_var: str) -> str:
    """Resolve a database URL from explicit CLI override or environment variable."""
    raw = cli_value if cli_value is not None else os.environ.get(env_var, "")
    cleaned = raw.strip()
    if not cleaned:
        raise MigrationError(
            f"Missing database URL: set '{env_var}' in .env/environment or pass its CLI flag."
        )
    return to_psycopg_dsn(cleaned)


def _table_exists(conn: psycopg.Connection[TupleRow], qualified_name: str) -> bool:
    row = conn.execute("SELECT to_regclass(%s) IS NOT NULL", (qualified_name,)).fetchone()
    return bool(row is not None and row[0])


def _column_exists(
    conn: psycopg.Connection[TupleRow],
    *,
    schema: str,
    table: str,
    column: str,
) -> bool:
    row = conn.execute(
        """
        SELECT 1
        FROM information_schema.columns
        WHERE table_schema = %s AND table_name = %s AND column_name = %s
        """,
        (schema, table, column),
    ).fetchone()
    return row is not None


def verify_source_v1_schema(source_conn: psycopg.Connection[TupleRow]) -> None:
    """Ensure the source session is strictly READ ONLY and matches v1 (`negocio.categorias.id`)."""
    ro_row = source_conn.execute("SHOW transaction_read_only").fetchone()
    if ro_row is None or str(ro_row[0]).lower() != "on":
        raise MigrationError("Refusing to read v1: source session is not in READ ONLY mode.")

    if not _table_exists(source_conn, "negocio.categorias"):
        raise MigrationError("Source database is missing 'negocio.categorias'.")

    has_v1_id = _column_exists(source_conn, schema="negocio", table="categorias", column="id")
    has_v2_id = _column_exists(
        source_conn, schema="negocio", table="categorias", column="id_categoria"
    )
    if not has_v1_id or has_v2_id:
        raise MigrationError(
            "Source database does not look like el-chanchito v1 "
            "(expected 'negocio.categorias.id' without 'id_categoria'). "
            "Verify SOURCE_V1_DATABASE_URL and DATABASE_URL are not swapped."
        )


def verify_target_v2_schema(target_conn: psycopg.Connection[TupleRow]) -> None:
    """Ensure the target database is migrated to v2 (`negocio.*` + `v_cuotas_mensuales`)."""
    missing_tables = [
        table for table in REQUIRED_V2_TABLES if not _table_exists(target_conn, f"negocio.{table}")
    ]
    if missing_tables:
        raise MigrationError(
            "Target v2 database is missing required tables in 'negocio': "
            f"{', '.join(missing_tables)}. Run 'uv run alembic upgrade head' first."
        )

    if not _column_exists(target_conn, schema="negocio", table="categorias", column="id_categoria"):
        raise MigrationError(
            "Target database does not look like el-chanchito v2 "
            "(missing 'negocio.categorias.id_categoria')."
        )

    if not _table_exists(target_conn, "negocio.v_cuotas_mensuales"):
        raise MigrationError(
            "Target v2 database is missing view 'negocio.v_cuotas_mensuales'. "
            "Run 'uv run alembic upgrade head' first."
        )


# ---------------------------------------------------------------------------
# Read-only extraction from v1 (`v1.negocio.*`)
# ---------------------------------------------------------------------------


def extract_v1_dataset(source_conn: psycopg.Connection[TupleRow]) -> V1Dataset:
    """Extract all source tables from `v1.negocio.*` in read-only mode."""
    categories = tuple(
        V1CategoryRow(
            id=_as_int(r[0], label="categorias.id"),
            nombre=_as_str(r[1], label="categorias.nombre"),
        )
        for r in source_conn.execute(
            "SELECT id, nombre FROM negocio.categorias ORDER BY id"
        ).fetchall()
    )

    settings: tuple[V1SettingRow, ...] = ()
    if _table_exists(source_conn, "negocio.configuracion"):
        settings = tuple(
            V1SettingRow(
                clave=_as_str(r[0], label="configuracion.clave"),
                valor=_as_str(r[1], label="configuracion.valor"),
                actualizado_en=_as_datetime(r[2], label="configuracion.actualizado_en"),
            )
            for r in source_conn.execute(
                "SELECT clave, valor, actualizado_en FROM negocio.configuracion ORDER BY clave"
            ).fetchall()
        )

    rates: tuple[V1RateRow, ...] = ()
    if _table_exists(source_conn, "negocio.cotizaciones"):
        rates = tuple(
            V1RateRow(
                id=_as_int(r[0], label="cotizaciones.id"),
                fecha=_as_date(r[1], label="cotizaciones.fecha"),
                moneda=_as_str(r[2], label="cotizaciones.moneda"),
                tipo=_as_str(r[3], label="cotizaciones.tipo"),
                compra=_as_opt_decimal(r[4], label="cotizaciones.compra"),
                venta=_as_decimal(r[5], label="cotizaciones.venta"),
                fuente=_as_str(r[6], label="cotizaciones.fuente"),
                actualizado_en=_as_datetime(r[7], label="cotizaciones.actualizado_en"),
            )
            for r in source_conn.execute(
                """
                SELECT id, fecha, moneda, tipo, compra, venta, fuente, actualizado_en
                FROM negocio.cotizaciones
                ORDER BY fecha, id
                """
            ).fetchall()
        )

    incomes = tuple(
        V1IncomeRow(
            id=_as_int(r[0], label="ingresos.id"),
            fecha=_as_date(r[1], label="ingresos.fecha"),
            concepto=_as_str(r[2], label="ingresos.concepto"),
            tipo=_as_str(r[3], label="ingresos.tipo"),
            monto=_as_decimal(r[4], label="ingresos.monto"),
            moneda=_as_str(r[5], label="ingresos.moneda"),
        )
        for r in source_conn.execute(
            """
            SELECT id, fecha, concepto, tipo, monto, moneda
            FROM negocio.ingresos
            ORDER BY id
            """
        ).fetchall()
    )

    variable_expenses = tuple(
        V1VariableExpenseRow(
            id=_as_int(r[0], label="gastos_variables.id"),
            fecha=_as_date(r[1], label="gastos_variables.fecha"),
            concepto=_as_opt_str(r[2], label="gastos_variables.concepto"),
            categoria_id=_as_int(r[3], label="gastos_variables.categoria_id"),
            monto=_as_decimal(r[4], label="gastos_variables.monto"),
        )
        for r in source_conn.execute(
            """
            SELECT id, fecha, concepto, categoria_id, monto
            FROM negocio.gastos_variables
            ORDER BY id
            """
        ).fetchall()
    )

    fixed_expenses = tuple(
        V1FixedExpenseRow(
            id=_as_int(r[0], label="gastos_fijos.id"),
            concepto=_as_str(r[1], label="gastos_fijos.concepto"),
            categoria_id=_as_int(r[2], label="gastos_fijos.categoria_id"),
            monto=_as_decimal(r[3], label="gastos_fijos.monto"),
            moneda=_as_str(r[4], label="gastos_fijos.moneda"),
            vigente_desde=_as_date(r[5], label="gastos_fijos.vigente_desde"),
            vigente_hasta=_as_opt_date(r[6], label="gastos_fijos.vigente_hasta"),
        )
        for r in source_conn.execute(
            """
            SELECT id, concepto, categoria_id, monto, moneda, vigente_desde, vigente_hasta
            FROM negocio.gastos_fijos
            ORDER BY id
            """
        ).fetchall()
    )

    installments = tuple(
        V1InstallmentRow(
            id=_as_int(r[0], label="compras_cuotas.id"),
            concepto=_as_str(r[1], label="compras_cuotas.concepto"),
            categoria_id=_as_int(r[2], label="compras_cuotas.categoria_id"),
            monto_total=_as_decimal(r[3], label="compras_cuotas.monto_total"),
            moneda=_as_str(r[4], label="compras_cuotas.moneda"),
            cant_cuotas=_as_int(r[5], label="compras_cuotas.cant_cuotas"),
            mes_primera_cuota=_as_date(r[6], label="compras_cuotas.mes_primera_cuota"),
            tasa_interes_pct=_as_decimal(r[7], label="compras_cuotas.tasa_interes_pct"),
            monto_cuota_real=_as_opt_decimal(r[8], label="compras_cuotas.monto_cuota_real"),
            fecha_compra=_as_opt_date(r[9], label="compras_cuotas.fecha_compra"),
        )
        for r in source_conn.execute(
            """
            SELECT
                id,
                concepto,
                categoria_id,
                monto_total,
                moneda,
                cant_cuotas,
                mes_primera_cuota,
                tasa_interes_pct,
                monto_cuota_real,
                fecha_compra
            FROM negocio.compras_cuotas
            ORDER BY id
            """
        ).fetchall()
    )

    trips: tuple[V1TripRow, ...] = ()
    trip_items: tuple[V1TripItemRow, ...] = ()
    if _table_exists(source_conn, "negocio.viajes"):
        trips = tuple(
            V1TripRow(
                id=_as_int(r[0], label="viajes.id"),
                nombre=_as_str(r[1], label="viajes.nombre"),
                destino=_as_str(r[2], label="viajes.destino"),
                fecha_inicio=_as_date(r[3], label="viajes.fecha_inicio"),
                fecha_fin=_as_opt_date(r[4], label="viajes.fecha_fin"),
                notas=_as_opt_str(r[5], label="viajes.notas"),
            )
            for r in source_conn.execute(
                """
                SELECT id, nombre, destino, fecha_inicio, fecha_fin, notas
                FROM negocio.viajes
                ORDER BY id
                """
            ).fetchall()
        )
    if _table_exists(source_conn, "negocio.viaje_items"):
        trip_items = tuple(
            V1TripItemRow(
                id=_as_int(r[0], label="viaje_items.id"),
                viaje_id=_as_int(r[1], label="viaje_items.viaje_id"),
                categoria=_as_str(r[2], label="viaje_items.categoria"),
                concepto=_as_str(r[3], label="viaje_items.concepto"),
                monto=_as_decimal(r[4], label="viaje_items.monto"),
                moneda=_as_str(r[5], label="viaje_items.moneda"),
                estado=_as_str(r[6], label="viaje_items.estado"),
                tipo_cambio_manual=_as_opt_decimal(r[7], label="viaje_items.tipo_cambio_manual"),
            )
            for r in source_conn.execute(
                """
                SELECT
                    id,
                    viaje_id,
                    categoria,
                    concepto,
                    monto,
                    moneda,
                    estado,
                    tipo_cambio_manual
                FROM negocio.viaje_items
                ORDER BY id
                """
            ).fetchall()
        )

    omitted: list[OmittedTableSummary] = []
    if _table_exists(source_conn, "negocio.inversiones"):
        inv_row = source_conn.execute(
            """
            SELECT
                COUNT(*),
                COALESCE(SUM(monto_ars), 0),
                COALESCE(SUM(monto_usd), 0),
                MIN(fecha),
                MAX(fecha)
            FROM negocio.inversiones
            """
        ).fetchone()
        if inv_row is not None:
            inv_min = _as_opt_date(inv_row[3], label="inversiones.min_fecha")
            inv_max = _as_opt_date(inv_row[4], label="inversiones.max_fecha")
            omitted.append(
                OmittedTableSummary(
                    table_name="negocio.inversiones",
                    reason="Eliminada en v2 por decisión de producto (migración b2b3049b285a).",
                    row_count=_as_int(inv_row[0], label="inversiones.count"),
                    totals={
                        "ARS": _as_decimal(inv_row[1], label="inversiones.sum_ars"),
                        "USD": _as_decimal(inv_row[2], label="inversiones.sum_usd"),
                    },
                    date_range=(inv_min, inv_max) if inv_min and inv_max else None,
                )
            )

    if _table_exists(source_conn, "negocio.historico_gastos_mensuales"):
        hist_row = source_conn.execute(
            """
            SELECT
                COUNT(*),
                COALESCE(SUM(gasto_total), 0),
                MIN(mes),
                MAX(mes)
            FROM negocio.historico_gastos_mensuales
            """
        ).fetchone()
        if hist_row is not None:
            hist_min = _as_opt_date(hist_row[2], label="historico.min_mes")
            hist_max = _as_opt_date(hist_row[3], label="historico.max_mes")
            omitted.append(
                OmittedTableSummary(
                    table_name="negocio.historico_gastos_mensuales",
                    reason="Omitida en T4.4 (el módulo `history` todavía no existe en v2).",
                    row_count=_as_int(hist_row[0], label="historico.count"),
                    totals={"ARS": _as_decimal(hist_row[1], label="historico.sum_gasto_total")},
                    date_range=(hist_min, hist_max) if hist_min and hist_max else None,
                )
            )

    return V1Dataset(
        categories=categories,
        settings=settings,
        rates=rates,
        incomes=incomes,
        variable_expenses=variable_expenses,
        fixed_expenses=fixed_expenses,
        installments=installments,
        trips=trips,
        trip_items=trip_items,
        omitted_tables=tuple(omitted),
    )


# ---------------------------------------------------------------------------
# Target v2 state inspection, atomic persistence, and in-transaction audit
# ---------------------------------------------------------------------------


def read_existing_v2_categories(
    target_conn: psycopg.Connection[TupleRow],
) -> tuple[ExistingV2Category, ...]:
    """Read current `negocio.categorias` catalog from target v2."""
    rows = target_conn.execute(
        "SELECT id_categoria, nombre FROM negocio.categorias ORDER BY id_categoria"
    ).fetchall()
    return tuple(
        ExistingV2Category(
            id_categoria=_as_int(r[0], label="v2.categorias.id_categoria"),
            nombre=_as_str(r[1], label="v2.categorias.nombre"),
        )
        for r in rows
    )


def read_target_transactional_counts(
    target_conn: psycopg.Connection[TupleRow],
) -> dict[str, int]:
    """Count existing rows in every transactional v2 table for idempotency safety."""
    counts: dict[str, int] = {}
    for table_name in TRANSACTIONAL_TARGET_TABLES:
        row = target_conn.execute(f"SELECT COUNT(*) FROM negocio.{table_name}").fetchone()
        counts[table_name] = _as_int(row[0], label=f"v2.{table_name}.count") if row else 0
    return counts


def read_target_audit_snapshot(
    target_conn: psycopg.Connection[TupleRow],
) -> AuditSnapshot:
    """Query cent-exact totals directly from PostgreSQL v2 inside the open transaction."""
    row_counts: dict[str, int] = {}
    for table_name in ("cotizaciones", *TRANSACTIONAL_TARGET_TABLES):
        row = target_conn.execute(f"SELECT COUNT(*) FROM negocio.{table_name}").fetchone()
        row_counts[table_name] = _as_int(row[0], label=f"audit.{table_name}.count") if row else 0

    settings_by_key = {
        _as_str(r[0], label="audit.configuracion.clave"): _as_str(
            r[1], label="audit.configuracion.valor"
        )
        for r in target_conn.execute("SELECT clave, valor FROM negocio.configuracion").fetchall()
    }

    rates_by_key: dict[tuple[date, str, str], tuple[Decimal | None, Decimal]] = {
        (
            _as_date(r[0], label="audit.cotizaciones.fecha"),
            _as_str(r[1], label="audit.cotizaciones.moneda"),
            _as_str(r[2], label="audit.cotizaciones.tipo"),
        ): (
            _as_opt_decimal(r[3], label="audit.cotizaciones.compra"),
            _as_decimal(r[4], label="audit.cotizaciones.venta"),
        )
        for r in target_conn.execute(
            "SELECT fecha, moneda, tipo, compra, venta FROM negocio.cotizaciones"
        ).fetchall()
    }

    incomes_by_currency = {
        _as_str(r[0], label="audit.ingresos.moneda"): _as_decimal(r[1], label="audit.ingresos.sum")
        for r in target_conn.execute(
            "SELECT moneda, COALESCE(SUM(monto), 0) FROM negocio.ingresos GROUP BY moneda"
        ).fetchall()
    }

    var_total_row = target_conn.execute(
        "SELECT COALESCE(SUM(monto), 0) FROM negocio.gastos_variables"
    ).fetchone()
    variable_expenses_total = (
        _as_decimal(var_total_row[0], label="audit.gastos_variables.sum")
        if var_total_row
        else ZERO_AMOUNT
    )

    fixed_by_currency = {
        _as_str(r[0], label="audit.gastos_fijos.moneda"): _as_decimal(
            r[1], label="audit.gastos_fijos.sum"
        )
        for r in target_conn.execute(
            "SELECT moneda, COALESCE(SUM(monto), 0) FROM negocio.gastos_fijos GROUP BY moneda"
        ).fetchall()
    }

    inst_principal_by_currency: dict[str, Decimal] = {}
    inst_real_quota_by_currency: dict[str, Decimal] = {}
    for r in target_conn.execute(
        """
        SELECT
            moneda,
            COALESCE(SUM(monto_total), 0),
            COALESCE(SUM(monto_cuota_real), 0)
        FROM negocio.compras_cuotas
        GROUP BY moneda
        """
    ).fetchall():
        curr = _as_str(r[0], label="audit.compras_cuotas.moneda")
        inst_principal_by_currency[curr] = _as_decimal(
            r[1], label="audit.compras_cuotas.sum_principal"
        )
        real_sum = _as_decimal(r[2], label="audit.compras_cuotas.sum_real_quota")
        if real_sum > ZERO_AMOUNT:
            inst_real_quota_by_currency[curr] = real_sum

    schedule_by_month_currency = {
        (
            _as_date(r[0], label="audit.v_cuotas.mes"),
            _as_str(r[1], label="audit.v_cuotas.moneda"),
        ): _as_decimal(r[2], label="audit.v_cuotas.sum")
        for r in target_conn.execute(
            """
            SELECT mes, moneda, COALESCE(SUM(monto), 0)
            FROM negocio.v_cuotas_mensuales
            GROUP BY mes, moneda
            """
        ).fetchall()
    }

    var_by_category = {
        _as_str(r[0], label="audit.var_cat.nombre"): _as_decimal(r[1], label="audit.var_cat.sum")
        for r in target_conn.execute(
            """
            SELECT lower(c.nombre), COALESCE(SUM(gv.monto), 0)
            FROM negocio.gastos_variables AS gv
            JOIN negocio.categorias AS c ON c.id_categoria = gv.categoria_id
            GROUP BY lower(c.nombre)
            """
        ).fetchall()
    }

    fixed_by_category_currency = {
        (
            _as_str(r[0], label="audit.fixed_cat.nombre"),
            _as_str(r[1], label="audit.fixed_cat.moneda"),
        ): _as_decimal(r[2], label="audit.fixed_cat.sum")
        for r in target_conn.execute(
            """
            SELECT lower(c.nombre), gf.moneda, COALESCE(SUM(gf.monto), 0)
            FROM negocio.gastos_fijos AS gf
            JOIN negocio.categorias AS c ON c.id_categoria = gf.categoria_id
            GROUP BY lower(c.nombre), gf.moneda
            """
        ).fetchall()
    }

    inst_by_category_currency = {
        (
            _as_str(r[0], label="audit.inst_cat.nombre"),
            _as_str(r[1], label="audit.inst_cat.moneda"),
        ): _as_decimal(r[2], label="audit.inst_cat.sum")
        for r in target_conn.execute(
            """
            SELECT lower(c.nombre), cc.moneda, COALESCE(SUM(cc.monto_total), 0)
            FROM negocio.compras_cuotas AS cc
            JOIN negocio.categorias AS c ON c.id_categoria = cc.categoria_id
            GROUP BY lower(c.nombre), cc.moneda
            """
        ).fetchall()
    }

    trip_items_by_currency_status = {
        (
            _as_str(r[0], label="audit.viaje_items.moneda"),
            _as_str(r[1], label="audit.viaje_items.estado"),
        ): _as_decimal(r[2], label="audit.viaje_items.sum")
        for r in target_conn.execute(
            """
            SELECT moneda, estado, COALESCE(SUM(monto), 0)
            FROM negocio.viaje_items
            GROUP BY moneda, estado
            """
        ).fetchall()
    }

    return AuditSnapshot(
        row_counts=row_counts,
        settings_by_key=settings_by_key,
        rates_by_key=rates_by_key,
        incomes_by_currency=dict(sorted(incomes_by_currency.items())),
        variable_expenses_total=variable_expenses_total,
        fixed_expenses_by_currency=dict(sorted(fixed_by_currency.items())),
        installments_principal_by_currency=dict(sorted(inst_principal_by_currency.items())),
        installments_real_quota_sum_by_currency=dict(sorted(inst_real_quota_by_currency.items())),
        installment_schedule_by_month_currency=dict(sorted(schedule_by_month_currency.items())),
        variable_expenses_by_category=dict(sorted(var_by_category.items())),
        fixed_expenses_by_category_currency=dict(sorted(fixed_by_category_currency.items())),
        installments_by_category_currency=dict(sorted(inst_by_category_currency.items())),
        trip_items_by_currency_status=dict(sorted(trip_items_by_currency_status.items())),
    )


def apply_migration_plan(
    target_conn: psycopg.Connection[TupleRow],
    plan: MigrationPlan,
    *,
    reset_target: bool,
) -> AuditSnapshot:
    """Persist the validated plan in one atomic transaction and verify totals before COMMIT."""
    with target_conn.transaction():
        # Set ART timezone inside the transaction (compatible with Neon PgBouncer pooling).
        target_conn.execute(f"SET LOCAL TIME ZONE '{APP_TIMEZONE_NAME}'")

        if reset_target:
            for table_name in RESET_DELETE_ORDER:
                target_conn.execute(f"DELETE FROM negocio.{table_name}")
        else:
            existing_counts = read_target_transactional_counts(target_conn)
            non_empty = {k: v for k, v in existing_counts.items() if v > 0}
            if non_empty:
                details = ", ".join(f"{table}={count}" for table, count in non_empty.items())
                raise MigrationError(
                    f"Target v2 transactional tables are not empty ({details}). "
                    "Aborting to prevent duplicate rows. Re-run with --reset-target ONLY on a "
                    "local database or Neon test branch."
                )

        # 1. Insert missing categories and resolve complete v1_id -> v2_id map.
        created_category_ids: dict[str, int] = {}
        for category_name in plan.categories_to_create:
            inserted = target_conn.execute(
                "INSERT INTO negocio.categorias (nombre) VALUES (%s) RETURNING id_categoria",
                (category_name,),
            ).fetchone()
            if inserted is None:
                raise MigrationError(f"Failed to insert category '{category_name}'.")
            created_category_ids[category_name.lower()] = _as_int(
                inserted[0], label="v2.categorias.id_categoria"
            )

        v1_to_v2_category_id: dict[int, int] = {}
        for v1_id, resolution in plan.category_resolutions.items():
            if resolution.existing_v2_id is not None:
                v1_to_v2_category_id[v1_id] = resolution.existing_v2_id
            else:
                v1_to_v2_category_id[v1_id] = created_category_ids[
                    resolution.v2_canonical_name.lower()
                ]

        # 2. Upsert supported settings (whitelist: `dolar_referencia`).
        for setting in plan.settings:
            target_conn.execute(
                """
                INSERT INTO negocio.configuracion (clave, valor, updated_at)
                VALUES (%s, %s, %s)
                ON CONFLICT (clave) DO UPDATE
                SET valor = EXCLUDED.valor,
                    updated_at = EXCLUDED.updated_at
                """,
                (setting.clave, setting.valor, setting.updated_at),
            )

        # 3. Upsert daily USD (mep / oficial) exchange-rate snapshots.
        for rate in plan.rates:
            target_conn.execute(
                """
                INSERT INTO negocio.cotizaciones (
                    fecha, moneda, tipo, compra, venta, fuente, actualizado_en
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (fecha, moneda, tipo) DO UPDATE
                SET compra = EXCLUDED.compra,
                    venta = EXCLUDED.venta,
                    fuente = EXCLUDED.fuente,
                    actualizado_en = EXCLUDED.actualizado_en
                """,
                (
                    rate.fecha,
                    rate.moneda,
                    rate.tipo,
                    rate.compra,
                    rate.venta,
                    rate.fuente,
                    rate.actualizado_en,
                ),
            )

        # 4. Insert incomes.
        for inc in plan.incomes:
            target_conn.execute(
                """
                INSERT INTO negocio.ingresos (fecha, concepto, tipo, monto, moneda)
                VALUES (%s, %s, %s, %s, %s)
                """,
                (inc.fecha, inc.concepto, inc.tipo, inc.monto, inc.moneda),
            )

        # 5. Insert variable expenses with remapped category_id.
        for exp in plan.variable_expenses:
            target_conn.execute(
                """
                INSERT INTO negocio.gastos_variables (fecha, concepto, categoria_id, monto)
                VALUES (%s, %s, %s, %s)
                """,
                (
                    exp.fecha,
                    exp.concepto,
                    v1_to_v2_category_id[exp.v1_categoria_id],
                    exp.monto,
                ),
            )

        # 6. Insert SCD2 fixed expenses (already pre-checked for overlaps).
        for fx in plan.fixed_expenses:
            target_conn.execute(
                """
                INSERT INTO negocio.gastos_fijos (
                    concepto, categoria_id, monto, moneda, vigente_desde, vigente_hasta
                )
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    fx.concepto,
                    v1_to_v2_category_id[fx.v1_categoria_id],
                    fx.monto,
                    fx.moneda,
                    fx.vigente_desde,
                    fx.vigente_hasta,
                ),
            )

        # 7. Insert installment purchases.
        for inst in plan.installments:
            target_conn.execute(
                """
                INSERT INTO negocio.compras_cuotas (
                    concepto,
                    categoria_id,
                    monto_total,
                    moneda,
                    cant_cuotas,
                    mes_primera_cuota,
                    tasa_interes_pct,
                    monto_cuota_real,
                    fecha_compra
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    inst.concepto,
                    v1_to_v2_category_id[inst.v1_categoria_id],
                    inst.monto_total,
                    inst.moneda,
                    inst.cant_cuotas,
                    inst.mes_primera_cuota,
                    inst.tasa_interes_pct,
                    inst.monto_cuota_real,
                    inst.fecha_compra,
                ),
            )

        # 8. Insert trips and remap viaje_id for trip items.
        v1_to_v2_trip_id: dict[int, int] = {}
        for trip in plan.trips:
            inserted_trip = target_conn.execute(
                """
                INSERT INTO negocio.viajes (nombre, destino, fecha_inicio, fecha_fin, notas)
                VALUES (%s, %s, %s, %s, %s)
                RETURNING id_viaje
                """,
                (trip.nombre, trip.destino, trip.fecha_inicio, trip.fecha_fin, trip.notas),
            ).fetchone()
            if inserted_trip is None:
                raise MigrationError(f"Failed to insert trip '{trip.nombre}'.")
            v1_to_v2_trip_id[trip.source_id] = _as_int(inserted_trip[0], label="v2.viajes.id_viaje")

        for item in plan.trip_items:
            target_conn.execute(
                """
                INSERT INTO negocio.viaje_items (
                    viaje_id, categoria, concepto, monto, moneda, estado, tipo_cambio_manual
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    v1_to_v2_trip_id[item.v1_viaje_id],
                    item.categoria,
                    item.concepto,
                    item.monto,
                    item.moneda,
                    item.estado,
                    item.tipo_cambio_manual,
                ),
            )

        # 9. Cent-exact audit inside the same transaction; any mismatch triggers full ROLLBACK.
        actual_audit = read_target_audit_snapshot(target_conn)
        mismatches = compare_audit_snapshots(plan.expected_audit, actual_audit)
        if mismatches:
            diff_text = "\n  - ".join(mismatches)
            raise MigrationError(
                "Cent-exact reconciliation FAILED (transaction rolled back):\n  - " + diff_text
            )

        return actual_audit


# ---------------------------------------------------------------------------
# Human-readable reporting & CLI entrypoint
# ---------------------------------------------------------------------------


def _format_currency_totals(totals: dict[str, Decimal] | object) -> str:
    if not isinstance(totals, dict) or not totals:
        return "0.00"
    return ", ".join(f"{currency} {amount:,.2f}" for currency, amount in sorted(totals.items()))


def print_migration_report(
    plan: MigrationPlan,
    *,
    source_label: str,
    target_label: str,
    target_counts: dict[str, int],
    mode_label: str,
) -> None:
    """Print a concise, secret-free summary of planned transforms, warnings, and totals."""
    audit = plan.expected_audit
    print(f"=== el-chanchito v1 -> v2 migration ({mode_label}) ===")
    print(f"Source (READ ONLY): {source_label}")
    print(f"Target (v2)       : {target_label}")
    print(f"Timezone          : {APP_TIMEZONE_NAME}")
    print()

    print("Planned rows & exact Decimal totals:")
    reused_cats = sum(1 for r in plan.category_resolutions.values() if r.existing_v2_id is not None)
    print(
        f"  - categorias       : {len(plan.category_resolutions)} v1 "
        f"({reused_cats} matched in v2, {len(plan.categories_to_create)} new to create)"
    )
    if plan.categories_to_create:
        print(f"      new categories : {', '.join(plan.categories_to_create)}")
    print(
        f"  - configuracion    : {len(plan.settings)} supported key(s)"
        + (
            f" (ignored keys: {', '.join(plan.skipped_setting_keys)})"
            if plan.skipped_setting_keys
            else ""
        )
    )
    print(f"  - cotizaciones     : {len(plan.rates)} USD (mep/oficial) snapshot(s)")
    if plan.skipped_rates_by_reason:
        reasons = ", ".join(
            f"{reason}={count}" for reason, count in sorted(plan.skipped_rates_by_reason.items())
        )
        print(f"      skipped rates  : {reasons}")
    print(
        f"  - ingresos         : {len(plan.incomes)} row(s) | "
        f"{_format_currency_totals(dict(audit.incomes_by_currency))}"
    )
    print(
        f"  - gastos_variables : {len(plan.variable_expenses)} row(s) | "
        f"ARS {audit.variable_expenses_total:,.2f}"
    )
    print(
        f"  - gastos_fijos     : {len(plan.fixed_expenses)} row(s) | "
        f"{_format_currency_totals(dict(audit.fixed_expenses_by_currency))}"
    )
    schedule_totals: dict[str, Decimal] = {}
    for (_mes, curr), amt in audit.installment_schedule_by_month_currency.items():
        schedule_totals[curr] = schedule_totals.get(curr, ZERO_AMOUNT) + amt
    print(
        f"  - compras_cuotas   : {len(plan.installments)} row(s) | "
        f"principal: {_format_currency_totals(dict(audit.installments_principal_by_currency))} | "
        f"financed schedule: {_format_currency_totals(schedule_totals)}"
    )
    print(f"  - viajes           : {len(plan.trips)} row(s)")
    trip_totals_by_curr: dict[str, Decimal] = {}
    for (curr, _status), amt in audit.trip_items_by_currency_status.items():
        trip_totals_by_curr[curr] = trip_totals_by_curr.get(curr, ZERO_AMOUNT) + amt
    print(
        f"  - viaje_items      : {len(plan.trip_items)} row(s) | "
        f"{_format_currency_totals(trip_totals_by_curr)}"
    )

    if plan.omitted_tables:
        print("\nOmitted v1 tables (not migrated):")
        for omitted in plan.omitted_tables:
            range_str = (
                f" [{omitted.date_range[0]}..{omitted.date_range[1]}]"
                if omitted.date_range is not None
                else ""
            )
            totals_str = _format_currency_totals(dict(omitted.totals))
            print(
                f"  - {omitted.table_name}: {omitted.row_count} row(s){range_str} | "
                f"{totals_str} -- {omitted.reason}"
            )

    non_empty_target = {k: v for k, v in target_counts.items() if v > 0}
    if non_empty_target:
        details = ", ".join(f"{k}={v}" for k, v in non_empty_target.items())
        print(f"\n[WARN] Target v2 transactional tables currently have rows: {details}")

    if plan.issues:
        print(
            f"\nValidation diagnostics "
            f"(errors={len(plan.errors)}, warnings={len(plan.warnings)}, "
            f"total={len(plan.issues)}):"
        )
        for issue in plan.issues:
            tag = issue.severity.upper()
            print(f"  [{tag}] {issue.table} ({issue.row_ref}): {issue.message}")


def build_parser() -> argparse.ArgumentParser:
    """Build CLI flags with `--dry-run` as the safe default mode."""
    parser = argparse.ArgumentParser(
        prog="migrate_v1_to_v2.py",
        description=(
            "Migrate personal finance records from el-chanchito v1 (READ ONLY) "
            "to v2 (`negocio`) with Decimal precision, ART timezone, and cent-exact audit."
        ),
    )
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate and report the full migration plan without modifying v2 (default).",
    )
    mode_group.add_argument(
        "--apply",
        action="store_true",
        help="Execute the migration in one atomic transaction with cent-exact verification.",
    )
    parser.add_argument(
        "--reset-target",
        action="store_true",
        help=(
            "Delete existing rows in v2 transactional tables and cotizaciones inside the same "
            "atomic transaction before importing. Use ONLY on local DBs or Neon test branches."
        ),
    )
    parser.add_argument(
        "--source-url",
        type=str,
        default=None,
        help=f"Optional v1 database URL override (default: env {SOURCE_ENV_VAR}).",
    )
    parser.add_argument(
        "--target-url",
        type=str,
        default=None,
        help=f"Optional v2 database URL override (default: env {TARGET_ENV_VAR}).",
    )
    return parser


def run_cli(argv: Sequence[str] | None = None) -> int:
    """Execute `--dry-run` or `--apply` migration workflow."""
    args = build_parser().parse_args(argv)
    apply_mode: bool = bool(args.apply)
    reset_target: bool = bool(args.reset_target)

    load_dotenv(ENV_FILE, override=False)
    source_dsn = resolve_database_url(args.source_url, env_var=SOURCE_ENV_VAR)
    target_dsn = resolve_database_url(args.target_url, env_var=TARGET_ENV_VAR)

    source_label = redact_dsn(source_dsn)
    target_label = redact_dsn(target_dsn)

    with psycopg.connect(source_dsn) as source_conn:
        # Enforce PostgreSQL server-level READ ONLY before reading a single byte from v1.
        source_conn.read_only = True
        source_conn.execute(f"SET LOCAL TIME ZONE '{APP_TIMEZONE_NAME}'")
        verify_source_v1_schema(source_conn)
        dataset = extract_v1_dataset(source_conn)

    with psycopg.connect(target_dsn) as target_conn:
        target_conn.execute(f"SET LOCAL TIME ZONE '{APP_TIMEZONE_NAME}'")
        verify_target_v2_schema(target_conn)
        existing_v2_categories = read_existing_v2_categories(target_conn)
        target_counts = read_target_transactional_counts(target_conn)
        # Close the read-only inspection transaction cleanly before opening an atomic apply tx.
        target_conn.rollback()

        plan = build_migration_plan(dataset, existing_v2_categories=existing_v2_categories)
        mode_label = "APPLY" if apply_mode else "DRY-RUN"
        print_migration_report(
            plan,
            source_label=source_label,
            target_label=target_label,
            target_counts=target_counts,
            mode_label=mode_label,
        )

        if plan.has_errors:
            print(
                f"\n[FAIL] Found {len(plan.errors)} blocking validation error(s). "
                "Target v2 database was NOT modified.",
                file=sys.stderr,
            )
            return 1

        if not apply_mode:
            print("\n[OK] Dry-run completed with 0 blocking errors. No data was written to v2.")
            if reset_target:
                print("[INFO] --reset-target has no effect in --dry-run mode.")
            return 0

        apply_migration_plan(target_conn, plan, reset_target=reset_target)
        print(
            "\n[OK] Migration applied and cent-exact reconciliation passed "
            "(counts, totals by currency/category, and v_cuotas_mensuales schedule). "
            "Transaction committed."
        )
        return 0


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint mapping migration and database errors to clean exit statuses."""
    try:
        return run_cli(argv)
    except (MigrationError, psycopg.Error, ValueError) as exc:
        print(f"\n[FAIL] {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nAborted.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
