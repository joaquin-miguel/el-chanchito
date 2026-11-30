#!/usr/bin/env sh
# Drops privileges to match /backups owner (or `postgres` user) and runs periodic backups.
set -eu

BACKUP_DIR="${BACKUP_DIR:-/backups}"
INTERVAL_HOURS="${BACKUP_INTERVAL_HOURS:-24}"

if [ "$(id -u)" = "0" ]; then
    mkdir -p "${BACKUP_DIR}"
    OWNER_UID="$(stat -c '%u' "${BACKUP_DIR}")"
    OWNER_GID="$(stat -c '%g' "${BACKUP_DIR}")"
    if [ "${OWNER_UID}" = "0" ]; then
        chown postgres:postgres "${BACKUP_DIR}"
        exec su-exec postgres "$0" "$@"
    fi
    exec su-exec "${OWNER_UID}:${OWNER_GID}" "$0" "$@"
fi

# Allow one-off manual commands (e.g. `docker compose run --rm backup /scripts/backup.sh`).
if [ "$#" -gt 0 ]; then
    exec "$@"
fi

INTERVAL_SECONDS="$((INTERVAL_HOURS * 3600))"
echo "[backup] Servicio iniciado (uid=$(id -u), intervalo=${INTERVAL_HOURS}h, retención=${BACKUP_RETENTION_COUNT:-7})."

while true; do
    /scripts/backup.sh || echo "[backup] Falló la ejecución programada; se reintentará en ${INTERVAL_HOURS}h." >&2
    sleep "${INTERVAL_SECONDS}"
done
