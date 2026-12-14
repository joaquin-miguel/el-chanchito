# Operación y Arranque — el-chanchito (v2)

Guía operativa para levantar, migrar, inicializar y verificar **el-chanchito** con PostgreSQL **18.7** y mínimo privilegio, tanto en **local (Docker Compose)** como en **la nube (Neon / Supabase)**, alternando entre entornos cambiando únicamente `.env`.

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

---

## 5. Migraciones con Alembic y arranque de la API

Todos los comandos siguientes se ejecutan desde `backend/` con `uv`:

### Migraciones de esquema (usa `MIGRATIONS_DATABASE_URL`)
```bash
uv run alembic current          # ver revisión aplicada actualmente
uv run alembic upgrade head     # aplicar todas las migraciones pendientes
uv run alembic check            # confirmar cero drift entre ORM y PostgreSQL
uv run alembic downgrade -1     # revertir la última migración (o `base` para volver a cero)
```

Alembic inspecciona exclusivamente el esquema `negocio` (y guarda su tabla de control `alembic_version` dentro de `negocio`). Gracias a `ALTER DEFAULT PRIVILEGES` de `bootstrap_pg.sql`, cada tabla nueva queda accesible para `chanchito_app` con permisos solo DML.

### Levantar la API local y verificar `/health` (usa `DATABASE_URL`)
```bash
uv run uvicorn main:app --app-dir src --reload
```
Verificar en navegador o terminal:
- `GET http://127.0.0.1:8000/health` → debe responder `200 {"status": "ok", "database": "ok"}` (o `503` con `"database": "unavailable"` si Postgres no responde).
- Swagger UI en `http://127.0.0.1:8000/docs`.

---

## 6. Inicialización y rotación de la cuenta única del dueño

El sistema no tiene registro público. La cuenta del dueño único (`negocio.owner_account`) se inicializa y administra exclusivamente por CLI, usando el rol de mínimo privilegio (`DATABASE_URL`) y leyendo la contraseña con `getpass` (nunca se pasa como argumento para evitar dejarla en el historial del shell).

- **Política actual:** `username` normalizado a minúsculas (3–64 caracteres: `a-z`, `0-9`, `.`, `_`, `-`) y contraseña de mínimo **8 caracteres** hasheada con **Argon2id** (`argon2-cffi`).
- **Garantía de dueño único:** además de la validación en servicio, PostgreSQL aplica `CHECK (id_owner_account = 1)`, por lo que es imposible insertar una segunda cuenta.

### Crear la cuenta inicial (una sola vez por instancia)
```bash
cd backend
uv run python scripts/create_owner.py --username tu_usuario
```
Si ya existe un dueño, el comando falla con error de conflicto (`exit 1`) y rechaza crear una segunda cuenta.

### Rotar o recuperar la contraseña del dueño (si la olvidaste)
Como no existe registro público ni recuperación por email, si olvidás tu contraseña o querés cambiarla se rota directamente desde la terminal del host (o vía `docker compose exec` en producción):
```bash
cd backend
uv run python scripts/create_owner.py --rotate-password
```
*(Opcional: agregar `--username tu_usuario` como verificación extra.)*
- **No solicita la contraseña anterior** (tener acceso al servidor/contenedor ya acredita ser el dueño de la instancia).
- Actualiza el hash Argon2id y **revoca todas las sesiones activas** en `negocio.refresh_sessions` dentro de la misma transacción, cerrando cualquier sesión abierta en otros dispositivos.

---

## 7. Autenticación HTTP (`/api/v1/auth/*`) y verificación en Swagger

Variables de entorno requeridas en `.env` (plantilla en `.env.example`):
- `JWT_SECRET_KEY`: secreto HMAC para firmar Access JWT (`HS256`), mínimo **32 caracteres**. En `APP_ENV=production` se rechaza arrancar si empieza con `change_me`.
- `ACCESS_TOKEN_EXPIRE_MINUTES`: vigencia del Access JWT (por defecto `15`).
- `REFRESH_TOKEN_EXPIRE_DAYS`: vigencia del Refresh Token (por defecto `30`).
- `COOKIE_SECURE`: `false` en desarrollo local (`http://127.0.0.1`), `true` en producción (HTTPS).

Endpoints disponibles:
- `POST /api/v1/auth/login` *(público, rate limit 5 intentos fallidos / 60s por IP → `429`)*: devuelve `access_token` (`Bearer`) y setea la cookie `HttpOnly` `chanchito_refresh_token` (`SameSite=Lax`, `Path=/api/v1/auth`).
- `POST /api/v1/auth/refresh` *(público, lee la cookie `HttpOnly`)*: rota la sesión en `refresh_sessions` y entrega un nuevo Access JWT + nueva cookie. Reusar un token ya revocado invalida todas las sesiones activas y responde `401`.
- `POST /api/v1/auth/logout` *(público, lee la cookie `HttpOnly`)*: revoca la sesión actual, borra la cookie y responde `204`.
- `GET /api/v1/auth/me` *(protegido por la dependencia única de `/api/v1`)*: devuelve el perfil del dueño autenticado (`401` si falta o venció el `Bearer` JWT).

**Exposición de Swagger / OpenAPI según entorno:**
- En `APP_ENV=development` (y `staging`), `/docs`, `/redoc` y `/openapi.json` permanecen activos para pruebas locales y generación de tipos TypeScript (`npm run api:gen`).
- En `APP_ENV=production`, FastAPI deshabilita automáticamente `/docs`, `/redoc` y `/openapi.json` (`404`) para no exponer públicamente el mapa de endpoints y schemas.

### Prueba manual rápida desde Swagger UI
1. Asegurá tener la cuenta creada (`scripts/create_owner.py`) y la API levantada en `http://127.0.0.1:8000/docs`.
2. Ejecutá `GET /api/v1/auth/me` sin token → debe devolver `401`.
3. Ejecutá `POST /api/v1/auth/login` con tus credenciales → copiá `access_token` y pegalo en el botón **Authorize** de Swagger.
4. Ejecutá `GET /api/v1/auth/me` → debe devolver `200` con tu `username`.
5. Ejecutá `POST /api/v1/auth/refresh` → devuelve un nuevo `access_token` y rota la cookie automáticamente.
6. Ejecutá `POST /api/v1/auth/logout` (`204`) y volvé a probar `POST /api/v1/auth/refresh` → debe devolver `401`.

---

## 8. Frontend (Vite + contrato OpenAPI + sesión en navegador)

Requisitos locales: Node.js `>= 20.19` (o `>= 22.12`) y npm.

### Arranque en desarrollo
Con PostgreSQL y FastAPI corriendo en `http://127.0.0.1:8000`:
```bash
cd frontend
npm install
npm run dev
```
Abrí `http://localhost:5173` en el navegador.

- **Proxy local (`/api` → `http://127.0.0.1:8000`):** Vite reenvía `/api/*` a FastAPI para que las cookies `HttpOnly` (`SameSite=Lax`, `Path=/api/v1/auth`) operen bajo el mismo origen en desarrollo, espejando el reverse proxy de Nginx en producción.
- **Variables opcionales en `frontend/.env.local`** *(no necesarias en desarrollo local estándar)*:
  - `VITE_DEV_API_TARGET`: destino del proxy de Vite en dev (por defecto `http://127.0.0.1:8000`).
  - `VITE_API_BASE_URL`: URL base explícita de la API cuando el frontend se despliega en un origen distinto al backend (por defecto vacío para usar rutas relativas `/api/...`; el cliente siempre envía `credentials: "include"`).

### Regenerar tipos OpenAPI (`npm run api:gen`)
Cada vez que agregues o modifiques endpoints o schemas Pydantic en FastAPI (con la API levantada en `APP_ENV=development`):
```bash
cd frontend
npm run api:gen
```
Esto regenera `frontend/src/shared/api/schema.d.ts` desde `http://127.0.0.1:8000/openapi.json`.

### Verificación de calidad del frontend
```bash
cd frontend
npm run typecheck
npm run lint
npm run build
```

### Verificación e instalación de la PWA (local)
El Service Worker y el manifest de producción (`dist/manifest.webmanifest` y `dist/sw.js`) se generan con `vite-plugin-pwa` durante el build y solo se activan en `npm run preview` (o despliegue HTTPS en producción), no en `npm run dev`:
```bash
cd frontend
npm run build
npm run preview
```
Abrí `http://localhost:4173` (con FastAPI corriendo en `http://127.0.0.1:8000`; `vite preview` también aplica el proxy `/api` → `VITE_DEV_API_TARGET`):
1. En Chrome/Edge DevTools → pestaña **Application**:
   - **Manifest:** confirmar nombre `el-chanchito — Finanzas personales`, `display: standalone`, `theme_color: #007a55`, los 3 íconos (`192`, `512`, `maskable`) y el acceso directo `/?quick=1`.
   - **Service Workers:** confirmar `sw.js` en estado `activated and is running`.
   - **Cache Storage:** verificar que solo existen assets estáticos del bundle (`workbox-precache-*`) y **ninguna** respuesta de `/api/*` (el SW aplica `NetworkOnly` y `navigateFallbackDenylist` sobre `/api/*`, `/health`, `/docs`, `/redoc` y `/openapi.json` para no persistir datos financieros ni cookies/tokens).
2. En el navegador de escritorio o celular (vía HTTPS en producción o túnel local): usar **Instalar aplicación** / **Agregar a pantalla de inicio** y validar apertura en modo `standalone` y carga rápida de un gasto desde `Inicio`.

---

## 9. Cotizaciones USD (DolarAPI, caché TTL y fallback)

Variables opcionales en `.env` (plantilla en `.env.example`, con valores por defecto seguros si se omiten):
- `DOLARAPI_BASE_URL`: URL base de DolarAPI (por defecto `https://dolarapi.com/v1`).
- `DOLARAPI_TIMEOUT_SECONDS`: timeout HTTP en segundos (por defecto `5`).
- `RATES_CACHE_TTL_SECONDS`: duración en segundos del caché en memoria por `(moneda, tipo)` (por defecto `300`, es decir 5 minutos; `0` deshabilita el caché).

### Prueba manual del fallback sin desconectar internet
1. Con la API levantada y al menos una consulta exitosa a `GET /api/v1/rates` (esto persiste el snapshot diario de `mep` y `oficial` en `negocio.cotizaciones`).
2. Cambiá temporalmente en `.env` `DOLARAPI_BASE_URL=http://127.0.0.1:1` y reiniciá `uvicorn` (para vaciar el caché en memoria).
3. Consultá `GET /api/v1/rates` o recargá `/settings` en el navegador → debe responder `200` con el último snapshot guardado (`source: "db_fallback"`, `is_fallback: true`) y mostrar el aviso en la UI sin romperse.
4. Restaurá `DOLARAPI_BASE_URL=https://dolarapi.com/v1` en `.env`.
