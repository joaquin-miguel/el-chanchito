# Operación de Base de Datos — el-chanchito (v2)

Guía para levantar y verificar PostgreSQL **18.7** con mínimo privilegio, tanto en **local (Docker Compose)** como en **la nube (Neon / Supabase)**, alternando entre entornos cambiando únicamente `.env`.

---

## 1. Modelo de roles (mínimo privilegio)

El sistema separa estrictamente dos conexiones:

| Variable en `.env` | Rol típico | Uso permitido | Permisos en `negocio` |
| --- | --- | --- | --- |
| `MIGRATIONS_DATABASE_URL` | `chanchito_owner` (local) / `neondb_owner` (Neon) | Solo `bootstrap_pg.sql` y migraciones **Alembic** | Dueño completo (DDL + DML) |
| `DATABASE_URL` | `chanchito_app` | API FastAPI en tiempo de ejecución | Solo `SELECT, INSERT, UPDATE, DELETE` + secuencias (`USAGE, SELECT`). **Cero DDL** |

**Por qué importa:** si un error en la API expusiera una consulta inesperada, el rol `chanchito_app` no puede crear, alterar ni borrar tablas ni esquemas. Además, `bootstrap_pg.sql` configura `ALTER DEFAULT PRIVILEGES` para que toda tabla nueva creada por Alembic herede automáticamente esos permisos DML.

---

## 2. Opción A · PostgreSQL 18.7 local (Docker Compose)

1. Copiá la plantilla de variables (el archivo `.env` nunca se sube a Git):
   ```bash
   cp .env.example .env
   ```
   Editá `POSTGRES_PASSWORD`, `APP_DB_PASSWORD` y las dos URLs locales en `.env` para que coincidan las contraseñas.

2. Levantá el contenedor de PostgreSQL 18.7:
   ```bash
   docker compose up -d db
   docker compose ps
   ```
   Esperá a que el estado figure como `healthy`.

   > **Nota sobre PostgreSQL 18+:** la imagen oficial `postgres:18.7-alpine` monta el volumen persistente en `/var/lib/postgresql` (no `/var/lib/postgresql/data`). En el primer arranque con volumen vacío, `backend/scripts/init_local_db.sh` ejecuta automáticamente `backend/scripts/bootstrap_pg.sql`.

3. Verificá que la extensión `btree_gist`, el esquema `negocio` y los permisos de mínimo privilegio estén activos:
   ```bash
   cd backend
   uv run python scripts/check_db.py
   ```

### Re-ejecutar `bootstrap_pg.sql` sobre un volumen local ya existente
Si ya tenías el volumen creado y querés re-aplicar permisos de forma idempotente:
```bash
docker compose exec -T db /docker-entrypoint-initdb.d/01-bootstrap-pg.sh
```

---

## 3. Opción B · PostgreSQL en Neon (bases demo y personal)

> **Recomendación de trabajo:** usá tu base **local** o la base **demo de Neon** durante el desarrollo. Reservá tu base **personal de Neon** para cuando el esquema y las migraciones estén estables.

### Paso 1 · Limpiar una base demo con estructura vieja (solo si aplica)
Si tu base demo de Neon tenía tablas de v1 y querés empezar desde cero en el esquema `negocio` (conectado como `neondb_owner` en el **Neon SQL Editor**):
```sql
DROP SCHEMA IF EXISTS negocio CASCADE;
```
*(Hacé esto únicamente sobre una base sin datos valiosos o con backup previo.)*

### Paso 2 · Crear el rol `chanchito_app` en Neon Console
1. Abrí tu proyecto en la consola de Neon → **Roles** → **New role**.
2. Creá el rol `chanchito_app` y guardá la contraseña generada de forma segura.

### Paso 3 · Ejecutar `bootstrap_pg.sql`
1. Abrí el **Neon SQL Editor** conectado como `neondb_owner` sobre la base correspondiente (`neondb`).
2. Pegá el contenido completo de `backend/scripts/bootstrap_pg.sql` y ejecutalo.
   - Al detectar que `chanchito_app` ya existe, el script no necesita `CREATEROLE`: habilita `btree_gist`, crea `negocio` y aplica todos los permisos de mínimo privilegio + `ALTER DEFAULT PRIVILEGES`.

### Paso 4 · Configurar `.env` para Neon
Reemplazá únicamente las dos URLs en tu `.env` local (manteniendo `?sslmode=require`):
```env
# App: puede usar el endpoint pooled (-pooler) de Neon
DATABASE_URL=postgresql+psycopg://chanchito_app:<PASSWORD_APP>@<ENDPOINT-POOLER>.neon.tech/neondb?sslmode=require

# Migraciones Alembic: usar el endpoint directo (sin -pooler) con neondb_owner
MIGRATIONS_DATABASE_URL=postgresql+psycopg://neondb_owner:<PASSWORD_OWNER>@<ENDPOINT-DIRECTO>.neon.tech/neondb?sslmode=require
```

### Paso 5 · Verificar contra Neon
```bash
cd backend
uv run python scripts/check_db.py
```
El script validará la conexión TLS, la extensión `btree_gist`, el esquema `negocio`, los permisos DML de `chanchito_app` y el rechazo de `CREATE TABLE`. *(En Neon puede mostrar un `[WARN]` informativo si el timezone por defecto del servidor es `UTC`; la aplicación en T0.3 fuerza `America/Argentina/Buenos_Aires` explícitamente.)*

*(En **Supabase** el procedimiento es análogo: crear `chanchito_app` sin permisos DDL, ejecutar `bootstrap_pg.sql` con el usuario dueño y usar `?sslmode=require` en ambas URLs.)*

---

## 4. Cómo alternar entre local, demo y personal

Gracias a la regla `.env.*` en `.gitignore`, podés mantener perfiles locales **fuera de Git** sin riesgo de subir credenciales:
- `.env.local` → apunta a `localhost:5432` (Docker)
- `.env.demo` → apunta a tu base demo en Neon
- `.env.personal` → apunta a tu base personal en Neon

Para cambiar de entorno, simplemente copiá el perfil deseado a `.env` (por ejemplo, `cp .env.local .env` o `cp .env.demo .env`) y corré `uv run python scripts/check_db.py` para confirmar contra qué base estás conectado antes de migrar.
