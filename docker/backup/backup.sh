#!/usr/bin/env sh
# Atomic, verified PostgreSQL backup of schema `negocio` with safe retention and Telegram alerts.
# Runs as the non-superuser schema owner (`chanchito_migrator`) — never requires superuser.
set -eu

umask 077

BACKUP_DIR="${BACKUP_DIR:-/backups}"
RETENTION="${BACKUP_RETENTION_COUNT:-7}"
PGHOST="${POSTGRES_HOST:-db}"
PGPORT="${POSTGRES_PORT:-5432}"
PGDATABASE="${POSTGRES_DB:?POSTGRES_DB debe estar definido}"
PGUSER="${BACKUP_DB_USER:?BACKUP_DB_USER debe estar definido}"
PGPASSWORD="${BACKUP_DB_PASSWORD:?BACKUP_DB_PASSWORD debe estar definido}"
export PGHOST PGPORT PGDATABASE PGUSER PGPASSWORD

send_telegram_alert() {
    alert_text="$1"
    if [ -z "${TELEGRAM_BOT_TOKEN:-}" ] || [ -z "${TELEGRAM_ALLOWED_CHAT_ID:-}" ]; then
        echo "[backup] Telegram no configurado; alerta omitida." >&2
        return 0
    fi
    # Never echo token or verbose curl output to logs.
    if curl -fsS --max-time 10 \
        -X POST "https://api.telegram.org/bot${TELEGRAM_BOT_TOKEN}/sendMessage" \
        --data-urlencode "chat_id=${TELEGRAM_ALLOWED_CHAT_ID}" \
        --data-urlencode "text=${alert_text}" >/dev/null 2>&1; then
        echo "[backup] Alerta enviada por Telegram." >&2
    else
        echo "[backup] No se pudo enviar la alerta por Telegram." >&2
    fi
}

mkdir -p "${BACKUP_DIR}"
TIMESTAMP="$(date +%Y%m%d_%H%M%S)"
FINAL_FILE="${BACKUP_DIR}/chanchito_${TIMESTAMP}.dump"
TMP_FILE="${FINAL_FILE}.tmp"

cleanup_tmp() {
    rm -f "${TMP_FILE}"
}
trap cleanup_tmp EXIT

echo "[backup] Iniciando respaldo de ${PGDATABASE} (esquema negocio)..."

if ! pg_dump \
    --format=custom \
    --compress=9 \
    --no-owner \
    --no-privileges \
    --schema=negocio \
    --file="${TMP_FILE}"; then
    send_telegram_alert "[ERROR] el-chanchito · Falló pg_dump al respaldar '${PGDATABASE}' (${TIMESTAMP})."
    echo "[backup] ERROR: pg_dump falló." >&2
    exit 1
fi

if ! pg_restore --list "${TMP_FILE}" >/dev/null 2>&1; then
    send_telegram_alert "[ERROR] el-chanchito · El archivo de backup generado resultó inválido (${TIMESTAMP})."
    echo "[backup] ERROR: pg_restore --list falló sobre el respaldo temporal." >&2
    exit 1
fi

mv "${TMP_FILE}" "${FINAL_FILE}"
chmod 600 "${FINAL_FILE}"
SIZE="$(du -h "${FINAL_FILE}" | cut -f1)"
echo "[backup] Respaldo verificado OK: $(basename "${FINAL_FILE}") (${SIZE})."

# Apply retention ONLY AFTER the new backup succeeded and passed integrity verification.
if [ "${RETENTION}" -gt 0 ]; then
    OLD_FILES="$(ls -1t "${BACKUP_DIR}"/chanchito_*.dump 2>/dev/null | tail -n +"$((RETENTION + 1))" || true)"
    if [ -n "${OLD_FILES}" ]; then
        echo "${OLD_FILES}" | while IFS= read -r old_file; do
            rm -f "${old_file}"
            echo "[backup] Rotación (retención ${RETENTION}): eliminado $(basename "${old_file}")."
        done
    fi
fi

KEPT_COUNT="$(ls -1 "${BACKUP_DIR}"/chanchito_*.dump 2>/dev/null | wc -l | tr -d ' ')"
echo "[backup] Completado. Respaldos conservados: ${KEPT_COUNT}/${RETENTION}."
