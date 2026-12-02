-- =============================================================================
-- el-chanchito · idempotent bootstrap for managed PostgreSQL (e.g. Neon)
--
-- Managed providers grant a database-owner role (not superuser), so unlike
-- `docker/postgres/initdb/sql/01_roles_and_schemas.sql` this script avoids
-- cluster-level `CREATE ROLE` / `REVOKE ALL ON DATABASE` statements and only
-- prepares the extension and schemas required by Alembic and dbt.
-- =============================================================================

CREATE EXTENSION IF NOT EXISTS btree_gist WITH SCHEMA public;

CREATE SCHEMA IF NOT EXISTS negocio;
CREATE SCHEMA IF NOT EXISTS analytics;
