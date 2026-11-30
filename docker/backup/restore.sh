#!/usr/bin/env sh
# Safe restore & dry-run verification helper for el-chanchito `.dump` backups.
#
# Usage:
#   # 1. Verify latest backup in a temporary database (NEVER touches production data):
#   /scripts/restore.sh --verify
#   /scripts/restore.sh --verify /backups/chanchito_20261130_220000.dump
#
#   # 2. Restore a specific backup over the live database (requires explicit --yes):
#   /scripts/restore.sh --restore /backups/chanchito_20261130_220000.dump --yes
set -eu

BACKUP_DIR="${BACKUP_DIR:-/backups}"
PGHOST="${POSTGRES_HOST:-db}"
PGPORT="${POSTGRES_PORT:-5432}"
PGUSER="${POSTGRES_USER:?POSTGRES_USER (superusuario) requerido para restaurar}"
PGPASSWORD="${POSTGRES_PASSWORD:?POSTGRES_PASSWORD requerido para restaurar}"
LIVE_DB="${POSTGRES_DB:-chanchito}"
MIGRATOR_USER="${MIGRATOR_DB_USER:-chanchito_migrator}"
APP_USER="${APP_DB_USER:-chanchito_app}"
DBT_USER="${DBT_DB_USER:-chanchito_dbt}"
export PGHOST PGPORT PGUSER PGPASSWORD

MODE=""
DUMP_FILE=""
CONFIRMED="false"

while [ "$#" -gt 0 ]; do
    case "$1" in
        --verify)
            MODE="verify"
            shift
            if [ "$#" -gt 0 ] && [ "${1#--}" = "$1" ]; then
                DUMP_FILE="$1"
                shift
            fi
            ;;
        --restore)
            MODE="restore"
            shift
            if [ "$#" -gt 0 ] && [ "${1#--}" = "$1" ]; then
                DUMP_FILE="$1"
                shift
            fi
            ;;
        --yes)
            CONFIRMED="true"
            shift
            ;;
        *)
            echo "[restore] Opción no reconocida: $1" >&2
            exit 2
            ;;
    esac
done

if [ -z "${MODE}" ]; then
    echo "Uso:" >&2
    echo "  $0 --verify [archivo.dump]            # prueba en BD temporal (seguro)" >&2
    echo "  $0 --restore <archivo.dump> --yes     # restaura sobre '${LIVE_DB}'" >&2
    exit 2
fi

if [ -z "${DUMP_FILE}" ]; then
    DUMP_FILE="$(ls -1t "${BACKUP_DIR}"/chanchito_*.dump 2>/dev/null | head -n 1 || true)"
fi

if [ -z "${DUMP_FILE}" ] || [ ! -f "${DUMP_FILE}" ]; then
    echo "[restore] ERROR: no se encontró ningún archivo .dump válido." >&2
    exit 1
fi

echo "[restore] Verificando estructura del archivo $(basename "${DUMP_FILE}")..."
pg_restore --list "${DUMP_FILE}" >/dev/null

if [ "${MODE}" = "verify" ]; then
    TEST_DB="chanchito_restore_test"
    cleanup_test_db() {
        psql --no-psqlrc --dbname postgres \
            -c "DROP DATABASE IF EXISTS \"${TEST_DB}\" WITH (FORCE);" >/dev/null 2>&1 || true
    }
    trap cleanup_test_db EXIT

    echo "[restore] Creando base temporal '${TEST_DB}' (tu base '${LIVE_DB}' no se toca)..."
    psql --no-psqlrc --set ON_ERROR_STOP=1 --dbname postgres \
        -c "DROP DATABASE IF EXISTS \"${TEST_DB}\" WITH (FORCE);" \
        -c "CREATE DATABASE \"${TEST_DB}\";" >/dev/null

    psql --no-psqlrc --set ON_ERROR_STOP=1 --dbname "${TEST_DB}" \
        -c "CREATE EXTENSION IF NOT EXISTS btree_gist WITH SCHEMA public;" >/dev/null

    pg_restore --no-owner --no-privileges --exit-on-error --dbname "${TEST_DB}" "${DUMP_FILE}"

    echo "[restore] Restauración temporal EXITOSA. Conteo de filas recuperadas:"
    psql --no-psqlrc --set ON_ERROR_STOP=1 --dbname "${TEST_DB}" -c "
        SELECT 'categorias' AS tabla, count(*) AS filas FROM negocio.categorias
        UNION ALL SELECT 'ingresos', count(*) FROM negocio.ingresos
        UNION ALL SELECT 'gastos_fijos', count(*) FROM negocio.gastos_fijos
        UNION ALL SELECT 'gastos_variables', count(*) FROM negocio.gastos_variables
        UNION ALL SELECT 'compras_cuotas', count(*) FROM negocio.compras_cuotas
        UNION ALL SELECT 'viajes', count(*) FROM negocio.viajes
        UNION ALL SELECT 'cotizaciones', count(*) FROM negocio.cotizaciones;
    "
    echo "[restore] Limpiando base temporal '${TEST_DB}'..."
    exit 0
fi

if [ "${CONFIRMED}" != "true" ]; then
    echo "[restore] ERROR: restaurar sobre '${LIVE_DB}' sobreescribe el esquema 'negocio'." >&2
    echo "[restore] Agregá --yes para confirmar explícitamente." >&2
    exit 2
fi

echo "[restore] Restaurando $(basename "${DUMP_FILE}") sobre '${LIVE_DB}' (esquema negocio)..."
psql --no-psqlrc --set ON_ERROR_STOP=1 --dbname "${LIVE_DB}" \
    --set migrator_user="${MIGRATOR_USER}" \
    --set app_user="${APP_USER}" \
    --set dbt_user="${DBT_USER}" <<'SQL'
DROP SCHEMA IF EXISTS negocio CASCADE;
SQL

pg_restore --no-owner --no-privileges --single-transaction --exit-on-error \
    --dbname "${LIVE_DB}" "${DUMP_FILE}"

# Reassign ownership of schema `negocio` (and its tables/sequences) and restore grants.
psql --no-psqlrc --set ON_ERROR_STOP=1 --dbname "${LIVE_DB}" \
    --set migrator_user="${MIGRATOR_USER}" \
    --set app_user="${APP_USER}" \
    --set dbt_user="${DBT_USER}" <<'SQL'
ALTER SCHEMA negocio OWNER TO :"migrator_user";
SELECT set_config('chanchito.migrator_user', :'migrator_user', false);
DO $$
DECLARE
    obj record;
    target_owner text := current_setting('chanchito.migrator_user');
BEGIN
    FOR obj IN SELECT tablename FROM pg_tables WHERE schemaname = 'negocio' LOOP
        EXECUTE format('ALTER TABLE negocio.%I OWNER TO %I', obj.tablename, target_owner);
    END LOOP;
END $$;
GRANT USAGE ON SCHEMA negocio TO :"app_user", :"dbt_user";
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA negocio TO :"app_user";
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA negocio TO :"app_user";
GRANT SELECT ON ALL TABLES IN SCHEMA negocio TO :"dbt_user";
ALTER DEFAULT PRIVILEGES FOR ROLE :"migrator_user" IN SCHEMA negocio
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO :"app_user";
ALTER DEFAULT PRIVILEGES FOR ROLE :"migrator_user" IN SCHEMA negocio
    GRANT USAGE, SELECT ON SEQUENCES TO :"app_user";
ALTER DEFAULT PRIVILEGES FOR ROLE :"migrator_user" IN SCHEMA negocio
    GRANT SELECT ON TABLES TO :"dbt_user";
SQL

echo "[restore] Restauración completada. Recordá correr 'dbt build' para refrescar 'analytics'."
