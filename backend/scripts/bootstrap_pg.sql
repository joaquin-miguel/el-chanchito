-- Idempotent PostgreSQL 18 bootstrap for el-chanchito (Docker local and cloud hosts like Neon).
-- Must be executed as the database owner role (MIGRATIONS_DATABASE_URL).
--
-- Optional custom session settings before running this file:
--   SELECT set_config('chanchito.app_user', 'chanchito_app', false);
--   SELECT set_config('chanchito.app_password', 'strong_password', false); -- Required only when creating the role.
--
-- On Neon: create the `chanchito_app` role from the Neon Console first, then run this script
-- as `neondb_owner`. Because the role already exists, only schema and least-privilege grants apply.

-- Required by fixed_expenses (SCD2) for non-overlapping daterange EXCLUDE USING gist constraints.
CREATE EXTENSION IF NOT EXISTS btree_gist;

-- Dedicated business schema to keep application tables isolated from PostgreSQL `public`.
CREATE SCHEMA IF NOT EXISTS negocio;

DO $$
DECLARE
    v_app_user text := COALESCE(NULLIF(current_setting('chanchito.app_user', true), ''), 'chanchito_app');
    v_app_password text := NULLIF(current_setting('chanchito.app_password', true), '');
    v_current_db text := current_database();
    v_owner_role text := current_user;
BEGIN
    -- Create the app role only if absent so pre-provisioned cloud roles (e.g. Neon Console)
    -- are respected and re-runs do not require CREATEROLE privileges.
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = v_app_user) THEN
        IF v_app_password IS NULL THEN
            RAISE EXCEPTION
                'Role "%" does not exist and chanchito.app_password is not set. '
                'Pass chanchito.app_password locally or create the role in your cloud console first.',
                v_app_user;
        END IF;

        EXECUTE format(
            'CREATE ROLE %I WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT PASSWORD %L',
            v_app_user,
            v_app_password
        );
    END IF;

    -- PostgreSQL 15+ already removes CREATE on `public` from PUBLIC by default; enforce it
    -- explicitly only when current_user owns `public` (avoids privilege errors on managed hosts).
    IF EXISTS (
        SELECT 1
        FROM pg_namespace AS n
        JOIN pg_roles AS r ON r.oid = n.nspowner
        WHERE n.nspname = 'public'
          AND pg_has_role(v_owner_role, r.rolname, 'MEMBER')
    ) THEN
        EXECUTE 'REVOKE CREATE ON SCHEMA public FROM PUBLIC';
        EXECUTE format('REVOKE CREATE ON SCHEMA public FROM %I', v_app_user);
    END IF;

    -- Lock down `negocio`: no PUBLIC access and no DDL (CREATE) for the app role.
    EXECUTE 'REVOKE ALL ON SCHEMA negocio FROM PUBLIC';
    EXECUTE format('REVOKE CREATE ON SCHEMA negocio FROM %I', v_app_user);

    -- Allow connecting to the current database and traversing `negocio`.
    EXECUTE format('GRANT CONNECT ON DATABASE %I TO %I', v_current_db, v_app_user);
    EXECUTE format('GRANT USAGE ON SCHEMA negocio TO %I', v_app_user);

    -- Converge existing objects in `negocio` to strict DML-only (no TRUNCATE, no DDL).
    EXECUTE format('REVOKE ALL ON ALL TABLES IN SCHEMA negocio FROM %I', v_app_user);
    EXECUTE format('REVOKE ALL ON ALL SEQUENCES IN SCHEMA negocio FROM %I', v_app_user);
    EXECUTE format(
        'GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA negocio TO %I',
        v_app_user
    );
    EXECUTE format(
        'GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA negocio TO %I',
        v_app_user
    );

    -- Ensure future tables and sequences created by Alembic (under the owner role) automatically
    -- inherit the same DML-only permissions for the app role.
    EXECUTE format(
        'ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA negocio '
        'GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO %I',
        v_owner_role,
        v_app_user
    );
    EXECUTE format(
        'ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA negocio '
        'GRANT USAGE, SELECT ON SEQUENCES TO %I',
        v_owner_role,
        v_app_user
    );
END
$$;
