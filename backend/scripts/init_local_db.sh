#!/bin/sh
# Executed automatically by the official Postgres entrypoint on first initialization
# of an empty local Docker volume. Uses psql literal escaping (:'var') so passwords
# with quotes or special characters are passed safely to bootstrap_pg.sql.
set -eu

psql \
  -v ON_ERROR_STOP=1 \
  --username "$POSTGRES_USER" \
  --dbname "$POSTGRES_DB" \
  --set=app_user="${APP_DB_USER:-chanchito_app}" \
  --set=app_password="${APP_DB_PASSWORD:?APP_DB_PASSWORD must be set}" <<'SQL'
SELECT set_config('chanchito.app_user', :'app_user', false);
SELECT set_config('chanchito.app_password', :'app_password', false);
\i /opt/chanchito/bootstrap_pg.sql
SQL
