-- =============================================================================
-- el-chanchito · least-privilege bootstrap (runs once, on an empty volume)
--
--   superuser (POSTGRES_USER) -> maintenance only, never used by the code
--   migrator                  -> owns schema `app`, runs Alembic (DDL)
--   app                       -> DML only on `app` (no DDL, no superuser)
--   dbt                       -> read-only on `app`, owns schema `analytics`
-- =============================================================================

-- Single timezone policy for every session opened against this database.
ALTER DATABASE :"db_name" SET timezone TO 'America/Argentina/Buenos_Aires';

-- Lock down defaults: nobody connects or creates objects unless granted.
REVOKE ALL ON DATABASE :"db_name" FROM PUBLIC;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;

-- Needed for the non-overlapping validity constraint on gastos_fijos
-- (EXCLUDE USING gist with equality on text columns).
CREATE EXTENSION IF NOT EXISTS btree_gist WITH SCHEMA public;

-- -----------------------------------------------------------------------------
-- Roles
-- -----------------------------------------------------------------------------
CREATE ROLE :"migrator_user" WITH LOGIN PASSWORD :'migrator_password'
    NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION;
CREATE ROLE :"app_user" WITH LOGIN PASSWORD :'app_password'
    NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION;
CREATE ROLE :"dbt_user" WITH LOGIN PASSWORD :'dbt_password'
    NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION;

GRANT CONNECT ON DATABASE :"db_name" TO :"migrator_user", :"app_user", :"dbt_user";

-- -----------------------------------------------------------------------------
-- Schemas
-- -----------------------------------------------------------------------------
CREATE SCHEMA app AUTHORIZATION :"migrator_user";
CREATE SCHEMA analytics AUTHORIZATION :"dbt_user";

GRANT USAGE ON SCHEMA app TO :"app_user", :"dbt_user";

-- Objects created later by Alembic (as migrator) inherit these grants.
ALTER DEFAULT PRIVILEGES FOR ROLE :"migrator_user" IN SCHEMA app
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO :"app_user";
ALTER DEFAULT PRIVILEGES FOR ROLE :"migrator_user" IN SCHEMA app
    GRANT USAGE, SELECT ON SEQUENCES TO :"app_user";
ALTER DEFAULT PRIVILEGES FOR ROLE :"migrator_user" IN SCHEMA app
    GRANT SELECT ON TABLES TO :"dbt_user";

-- -----------------------------------------------------------------------------
-- Session defaults per role
-- -----------------------------------------------------------------------------
ALTER ROLE :"migrator_user" SET search_path TO app, public;
ALTER ROLE :"app_user" SET search_path TO app, public;
ALTER ROLE :"dbt_user" SET search_path TO analytics, app, public;

