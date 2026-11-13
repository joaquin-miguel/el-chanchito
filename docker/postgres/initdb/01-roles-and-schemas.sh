#!/usr/bin/env bash
# Bootstraps roles and schemas on the very first container start.
# Passwords are injected as psql variables (never interpolated by the shell into SQL)
# so that quoting is handled safely by psql itself.
set -euo pipefail

psql \
    --no-psqlrc \
    --set ON_ERROR_STOP=1 \
    --username "${POSTGRES_USER}" \
    --dbname "${POSTGRES_DB}" \
    --set db_name="${POSTGRES_DB}" \
    --set migrator_user="${MIGRATOR_DB_USER}" \
    --set migrator_password="${MIGRATOR_DB_PASSWORD}" \
    --set app_user="${APP_DB_USER}" \
    --set app_password="${APP_DB_PASSWORD}" \
    --set dbt_user="${DBT_DB_USER}" \
    --set dbt_password="${DBT_DB_PASSWORD}" \
    --file /docker-entrypoint-initdb.d/sql/01_roles_and_schemas.sql

