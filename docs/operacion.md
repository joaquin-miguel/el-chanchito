# Operación y Arranque — el-chanchito (v2)

Guía operativa para levantar, migrar, inicializar y verificar **el-chanchito** con PostgreSQL **18.7** y mínimo privilegio, tanto en **local (Docker Compose)** como en **la nube (Neon / Supabase)**, alternando entre entornos cambiando únicamente `.env`.

---

## 1. Modelo de roles (mínimo privilegio)

El sistema separa estrictamente dos conexiones:

| Variable en `.env` | Rol típico | Uso permitido | Permisos en `negocio` |
| --- | --- | --- | --- |
| `MIGRATIONS_DATABASE_URL` | `chanchito_owner` (local) / `neondb_owner` (Neon) | Solo `bootstrap_pg.sql` y migraciones **Alembic** *(opcional en runtime de la API)* | Dueño completo (DDL + DML) |
| `DATABASE_URL` | `chanchito_app` | API FastAPI en tiempo de ejecución | Solo `SELECT, INSERT, UPDATE, DELETE` + secuencias (`USAGE, SELECT`). **Cero DDL** |

**Por qué importa:** si un error en la API expusiera una consulta inesperada, el rol `chanchito_app` no puede crear, alterar ni borrar tablas ni esquemas. Además, `bootstrap_pg.sql` configura `ALTER DEFAULT PRIVILEGES` para que toda tabla nueva creada por Alembic herede automáticamente esos permisos DML.

---

## 2. Opción A · PostgreSQL 18.7 local (Docker Compose)

1. Copiá la plantilla de variables (el archivo `.env` nunca se sube a Git):
   ```bash
   cp .env.example .env
   ```
   Editá `POSTGRES_PASSWORD`, `APP_DB_PASSWORD` y las dos URLs en `.env` para que coincidan las contraseñas (para desarrollo desde el host con `uv run`, usá `@localhost:5432`; para stack completo en Docker dejá `@db:5432`).

2. Levantá el contenedor de PostgreSQL 18.7 exponiendo `127.0.0.1:5432` **solo para desarrollo desde el host** (`docker-compose.yml` no expone Postgres por defecto; `docker-compose.dev.yml` habilita el puerto en loopback):
   ```bash
   docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d db
   docker compose ps
   ```
   Esperá a que el estado figure como `healthy`. *(Si vas a levantar todo el stack en Docker — `db` + `api` + `web` — usá directamente `docker compose up --build` según la [sección 12](#12-stack-completo-con-docker-compose-db--api--web).)*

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
- `COOKIE_SECURE`: `false` en desarrollo local (`http://127.0.0.1`), `true` **obligatorio** en `APP_ENV=production` (la API rechaza arrancar si `COOKIE_SECURE=false` en producción).

Endpoints disponibles:
- `POST /api/v1/auth/login` *(público, rate limit 5 intentos fallidos / 60s por IP con limpieza periódica y tope en memoria → `429`)*: devuelve `access_token` (`Bearer`) y setea la cookie `HttpOnly` `chanchito_refresh_token` (`SameSite=Lax`, `Path=/api/v1/auth`). Detrás de Nginx/proxy confiable, `uvicorn` preserva la IP real del cliente usando `--proxy-headers` y `FORWARDED_ALLOW_IPS`.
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

Si preferís regenerar o verificar el contrato **sin levantar Uvicorn ni PostgreSQL** (mismo flujo que usa CI):
```bash
uv --directory backend run python scripts/export_openapi.py --output /tmp/openapi.json
npm --prefix frontend exec --no -- openapi-typescript /tmp/openapi.json -o frontend/src/shared/api/schema.d.ts
git status --porcelain -- frontend/src/shared/api/schema.d.ts
```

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
   - **Manifest:** confirmar nombre `el-chanchito — Finanzas personales`, `display: standalone`, `theme_color: #ffe0eb`, los 3 íconos (`192`, `512`, `maskable`) y el acceso directo `/?quick=1`.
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

---

## 10. Bot de Telegram (carga rápida, `/saldo` y uso desde el celular)

El módulo `backend/src/modules/telegram/` es opcional (la API levanta normalmente aunque no lo configures) y opera únicamente contra los servicios internos (`categories`, `movements`, `installments` y `analytics`), restringido estrictamente a un único `TELEGRAM_ALLOWED_CHAT_ID`.

### Variables de entorno en `.env` (plantilla en `.env.example`)
- `TELEGRAM_BOT_TOKEN`: token del bot emitido por `@BotFather`.
- `TELEGRAM_ALLOWED_CHAT_ID`: tu ID numérico de chat de Telegram (único chat autorizado).
- `TELEGRAM_WEBHOOK_SECRET`: secreto aleatorio propio (requerido solo para modo webhook; entre 16 y 256 caracteres `[A-Za-z0-9_-]`, y en `APP_ENV=production` se rechaza cualquier valor que empiece con `change_me`).
- `TELEGRAM_API_BASE_URL` *(opcional, default `https://api.telegram.org`)* y `TELEGRAM_TIMEOUT_SECONDS` *(opcional, default `10`)*.

### Paso 1 · Crear el bot y obtener tu `chat_id`
1. Abrí Telegram en tu celular, buscá `@BotFather` y ejecutá `/newbot`. Seguí las instrucciones y guardá el token en `TELEGRAM_BOT_TOKEN` dentro de tu `.env` (nunca en Git).
2. *(Opcional recomendado para tener autocompletado con `/` en el celular)* En `@BotFather` ejecutá `/setcommands`, elegí tu bot y pegá:
   ```text
   saldo - Ver el saldo restante del mes actual
   ayuda - Mostrar ejemplos de carga rápida
   ```
3. Abrí el chat con tu bot nuevo y mandale un mensaje cualquiera (por ejemplo `hola`).
4. Consultá tu `chat_id` consultando `https://api.telegram.org/bot<TU_TOKEN>/getUpdates` en el navegador (buscá `"chat":{"id": 123456789}`) y copiá ese número en `TELEGRAM_ALLOWED_CHAT_ID`.

### Paso 2A · Prueba y uso local (long-polling, sin exponer puertos)
Con PostgreSQL levantado y las variables `TELEGRAM_BOT_TOKEN` y `TELEGRAM_ALLOWED_CHAT_ID` cargadas en `.env`:
```bash
cd backend
uv run python scripts/run_telegram_polling.py
```
- Al iniciar limpia automáticamente cualquier webhook previo (`deleteWebhook`) para evitar errores HTTP `409 Conflict` con `getUpdates`.
- Si querés descartar mensajes viejos acumulados mientras el bot estaba apagado, agregá `--drop-pending`.
- Detenelo limpiamente con `Ctrl+C`.

### Paso 2B · Despliegue 24/7 en nube (webhook autenticado)
El endpoint `POST /api/v1/telegram/webhook` queda fuera del guard Bearer JWT y exige el header `X-Telegram-Bot-Api-Secret-Token` igual a `TELEGRAM_WEBHOOK_SECRET` (validación en tiempo constante; responde `503` si el bot no está configurado y `401` si el secreto no coincide):
```bash
# 1. Generar un secreto aleatorio seguro y colocarlo en TELEGRAM_WEBHOOK_SECRET
openssl rand -hex 24

# 2. Registrar el webhook en Telegram apuntando a tu instancia HTTPS
curl -X POST "https://api.telegram.org/bot<TU_TOKEN>/setWebhook" \
  -H "Content-Type: application/json" \
  -d '{"url":"https://tu-dominio.com/api/v1/telegram/webhook","secret_token":"<TU_TELEGRAM_WEBHOOK_SECRET>","allowed_updates":["message","callback_query"]}'
```

#### Prueba manual rápida del webhook en local (`curl`)
Con `uvicorn` levantado y `TELEGRAM_BOT_TOKEN`, `TELEGRAM_WEBHOOK_SECRET` y `TELEGRAM_ALLOWED_CHAT_ID` definidos en `.env`:
```bash
# Secreto inválido -> debe responder 401
curl -i -X POST http://127.0.0.1:8000/api/v1/telegram/webhook \
  -H "Content-Type: application/json" \
  -H "X-Telegram-Bot-Api-Secret-Token: secreto-incorrecto" \
  -d '{"update_id": 1, "message": {"message_id": 1, "chat": {"id": 999999}, "text": "/saldo"}}'

# Secreto válido pero chat_id no autorizado -> responde 200 ignored_unauthorized sin tocar DB ni contestar
curl -i -X POST http://127.0.0.1:8000/api/v1/telegram/webhook \
  -H "Content-Type: application/json" \
  -H "X-Telegram-Bot-Api-Secret-Token: <TU_TELEGRAM_WEBHOOK_SECRET>" \
  -d '{"update_id": 2, "message": {"message_id": 2, "chat": {"id": 999999}, "text": "/saldo"}}'
```
*(El endpoint responde `200` para chats no autorizados a propósito: si devolviera 4xx/5xx tras validar el secreto, Telegram reintentaría el mismo update durante 24 horas. Además, como los borradores temporales de selección de categoría y la deduplicación viven en memoria del proceso, ejecutá `uvicorn` con **1 solo worker**, estándar para una instancia personal self-hosted.)*

### Uso diario desde el celular · Guía de comandos y sintaxis

Una vez activo el bot (en local con `run_telegram_polling.py` o en nube con webhook), abrí el chat con tu bot en Telegram desde el celular y escribí directamente:

| Qué querés hacer | Qué escribís en Telegram | Qué guarda / responde el bot |
| --- | --- | --- |
| **Gasto variable (ARS)** | `2500 comida café` | Guarda `$ 2.500,00` en **Comida** con concepto `café` (fecha hoy ART) y responde con el **saldo restante del mes**. |
| **Gasto sin concepto** | `18000 transporte` | Guarda `$ 18.000,00` en **Transporte** (concepto vacío) y devuelve el saldo restante. |
| **Gasto sin escribir categoría** | `2500 café` *(o solo `2500`)* | Abre un **teclado con botones** de tus categorías vigentes + *Cancelar* (vigencia 10 min). Tocás la categoría y se guarda al instante. |
| **Ingreso en ARS** | `+500000 sueldo` *(o `+500000 sueldo abril`)* | Guarda el ingreso de tipo `sueldo` (también acepta `bono` u `otro`; si omitís tipo, ej. `+45000 venta silla`, usa `otro`). |
| **Ingreso en USD** | `+1200 usd bono cliente` | Guarda el ingreso en `USD` (también acepta `u$s` o `us$`, siempre inmediatamente después del monto para no confundir conceptos como `+50000 venta dolares`). |
| **Compra en cuotas (ARS)** | `85000 compras 6c zapatillas` | Crea una compra de `$ 85.000,00` en 6 cuotas sin interés desde el mes actual ART en **Compras** y responde con el monto mensual + saldo restante. |
| **Compra en cuotas (USD o sin categoría)** | `300 usd compras 3c vuelo` · `85000 6c zapatillas` | Soporta `usd` y, si falta la categoría, abre los mismos botones inline para elegirla con un toque. |
| **Ver saldo del mes** | `/saldo` | Muestra el resumen en vivo del mes actual: ingresos, egresos (fijos, variables y cuotas), sobrante ARS/USD y consolidado al dólar de referencia. |
| **Recordar formatos** | `/ayuda` *(o `/start`)* | Envía una chuleta rápida con ejemplos directamente en el chat. |

**Tips prácticos para el celular:**
- **Formatos numéricos aceptados:** `2500`, `2500,50`, `2500.50`, `85.000`, `1.250.000,75` y con signo `$` opcional (`$2500 comida café`).
- **Categorías flexibles:** el matching ignora mayúsculas y tildes (`educacion` matchea **Educación**), y en categorías de varias palabras alcanza con la primera palabra si es única (`salidas` matchea **Salidas y ocio**).
- **Moneda en gastos variables:** los gastos variables son solo en ARS; si mandás `50 usd comida`, el bot lo rechaza explícitamente en vez de guardarlo como pesos.
- **Edición y borrado:** por seguridad y simplicidad, el bot solo realiza carga rápida y `/saldo`; para corregir o borrar un registro se usa la app web / PWA.

---

## 11. Migración de datos personales `v1 → v2` (`migrate_v1_to_v2.py`)

El script `backend/scripts/migrate_v1_to_v2.py` (respaldado por el motor puro `backend/scripts/v1_migration.py`) importa tus datos reales desde `v1.negocio.*` hacia una base **v2** ya inicializada con `bootstrap_pg.sql` y `alembic upgrade head`.

### Garantías de seguridad e integridad
- **Origen v1 estrictamente `READ ONLY`:** activa `conn.read_only = True` y valida `SHOW transaction_read_only = on` + identidad de esquema (`v1` tiene `categorias.id` y `v2` tiene `categorias.id_categoria`) para impedir modificar v1 o invertir origen/destino por error.
- **Mínimo privilegio en v2:** escribe usando `DATABASE_URL` (`chanchito_app`, solo DML) en una **única transacción atómica** con `SET LOCAL TIME ZONE 'America/Argentina/Buenos_Aires'`.
- **Idempotencia segura:** exige que las tablas transaccionales de v2 (`ingresos`, `gastos_variables`, `gastos_fijos`, `compras_cuotas`, `viajes`, `viaje_items`) estén vacías antes de aplicar. Si ya contienen filas, aborta para nunca duplicar gastos. Para re-pruebas en local o en un *branch* de Neon existe `--reset-target` (usa `DELETE`, nunca `TRUNCATE`, y no toca `owner_account`, `refresh_sessions`, `categorias`, `configuracion` ni `alembic_version`).
- **Auditoría automática al centavo antes de `COMMIT`:** dentro de la misma transacción compara conteos, sumas `Decimal` por moneda y por categoría normalizada, `cotizaciones` por clave, `configuracion` y el cronograma completo de `negocio.v_cuotas_mensuales` contra `modules/installments/domain.py`. Ante 1 centavo de diferencia hace `ROLLBACK` total.

### Reglas de transformación aplicadas
- **Ignoradas de v1:** esquema `analytics.*` (dbt), `alembic_version`, `negocio.inversiones` (eliminada en v2) y `negocio.historico_gastos_mensuales` (pendiente del módulo `history`; se reporta su conteo y total en el resumen).
- **`categorias`:** empatadas por `lower(btrim(nombre))` contra las 10 categorías sembradas en v2, creando solo las faltantes y reescribiendo `categoria_id` en `gastos_variables`, `gastos_fijos` y `compras_cuotas`.
- **`gastos_fijos` (SCD2):** pre-valida solapamientos inclusivos case-insensitive (`EXCLUDE USING gist`) y aborta en `--dry-run` listando IDs y rangos conflictivos antes de tocar v2.
- **`cotizaciones`:** migra `moneda = 'USD'` con `tipo IN ('mep', 'oficial')`, mapea `'bolsa' → 'mep'` (priorizando `'mep'` nativo si ambos existen en la misma fecha) y omite otros tipos/monedas detallándolos en el reporte.
- **`configuracion`:** migra solo claves soportadas (`dolar_referencia`) vía `UPSERT` e informa las claves viejas ignoradas sin imprimir sus valores.
- **`viaje_items`:** remapea `viaje_id`, valida monedas (`ARS/USD/EUR/BRL/CLP/UYU`) y normaliza a `NULL` cualquier `tipo_cambio_manual` heredado en ítems `ARS` (con aviso explícito).
- **Textos y precisión:** limpia espacios, convierte textos opcionales vacíos (`gastos_variables.concepto`, `viajes.notas`) a `NULL` y redondea montos/tasas con `Decimal` (`ROUND_HALF_UP`) avisando si algún valor v1 tenía decimales extra.

### Paso a paso recomendado (primero local o *branch* de Neon)
1. Prepará la base destino **v2** limpia (local Docker o un *branch* de Neon con `bootstrap_pg.sql` + `uv run alembic upgrade head` + `uv run python scripts/create_owner.py`).
2. Configurá `SOURCE_V1_DATABASE_URL` (apuntando a v1, con `?sslmode=require` en Neon) y `DATABASE_URL` (apuntando a v2) en tu `.env` local *(nunca subir a Git)*.
3. Ejecutá primero el ensayo sin escritura (`--dry-run`, modo por defecto) para revisar advertencias, filas omitidas y posibles solapamientos SCD2:
   ```bash
   cd backend
   uv run python scripts/migrate_v1_to_v2.py --dry-run
   ```
4. Cuando el `--dry-run` cierre con `0 blocking errors`, aplicá la migración con auditoría al centavo:
   ```bash
   uv run python scripts/migrate_v1_to_v2.py --apply
   ```
   *(Solo si necesitás repetir el ensayo en local o en un **branch** de prueba de Neon: `uv run python scripts/migrate_v1_to_v2.py --apply --reset-target`.)*
5. Verificá los totales en la API/web (`/api/v1/analytics/summary`, Fijos y cuotas, Viajes) sobre el branch de prueba antes de ejecutar el mismo flujo contra tu base personal definitiva de Neon.
6. Una vez migrada la base final, comentá o eliminá `SOURCE_V1_DATABASE_URL` de tu `.env`.

---

## 12. Stack completo con Docker Compose (`db` + `api` + `web`)

`docker-compose.yml` unifica los tres servicios productivos en dos redes aisladas:
- `backend_net` *(interna, sin salida a internet ni puertos publicados)*: conecta solo `db` ↔ `api`.
- `edge_net`: conecta `web` (Nginx no-root) ↔ `api` (FastAPI/uvicorn no-root con 1 worker) y permite tráfico saliente HTTPS (`Neon`, `DolarAPI`, `Telegram`).
- **Único puerto expuesto:** `127.0.0.1:${WEB_PORT:-8080}:8080` en `web`. Postgres (`5432`) y FastAPI (`8000`) nunca quedan expuestos al host.

### Variables relevantes en `.env`
- `WEB_PORT`: puerto local donde escucha Nginx (por defecto `8080`).
- `FORWARDED_ALLOW_IPS`: IPs/CIDR de proxies confiables para `uvicorn --proxy-headers` (por defecto `127.0.0.1,::1,172.16.0.0/12` en Compose).
- **Mínimo privilegio en contenedores:** `api` recibe únicamente una lista explícita de variables de runtime (sin `env_file: .env`, nunca recibe `MIGRATIONS_DATABASE_URL` ni `POSTGRES_PASSWORD`). Para correr migraciones Alembic dentro de Docker existe el servicio efímero `migrate` bajo el perfil `tools`.
- **Nota HTTP local vs `APP_ENV=production`:** para probar localmente en `http://127.0.0.1:8080` sin TLS, mantené `APP_ENV=development` y `COOKIE_SECURE=false` en `.env`. En `APP_ENV=production` la API exige `COOKIE_SECURE=true` (requiere HTTPS).

### Modo A · Todo local en Docker (`db` + `api` + `web`)
1. Copiá `.env.example` a `.env` y editá `POSTGRES_PASSWORD`, `APP_DB_PASSWORD`, `JWT_SECRET_KEY` y las contraseñas en `DATABASE_URL` / `MIGRATIONS_DATABASE_URL` *(por defecto ya apuntan a `@db:5432`)*.
2. Construí y levantá el stack completo:
   ```bash
   docker compose up --build -d
   docker compose ps
   ```
3. Aplicá migraciones (con el runner efímero `migrate`) y creá el dueño único (primera vez sobre volumen vacío):
   ```bash
   docker compose --profile tools run --rm migrate
   docker compose exec api python scripts/create_owner.py --username tu_usuario
   ```
4. Abrí `http://127.0.0.1:8080` en el navegador.

### Modo B · `api` + `web` en Docker conectados a Neon (sin levantar Postgres local)
Con `DATABASE_URL` apuntando a Neon (`?sslmode=require`) y sin necesidad de definir `POSTGRES_PASSWORD`/`APP_DB_PASSWORD`:
```bash
docker compose up --build --no-deps -d api web
```
*(Si también querés aplicar migraciones de Neon vía Docker: `docker compose --profile tools run --rm --no-deps migrate`.)*

### Verificación rápida de Nginx, PWA y contenedores no-root
```bash
# Confirmar ejecución no-root y que api no recibe credenciales owner
docker compose exec api id    # uid=10001(appuser)
docker compose exec web id    # uid=101(nginx)
docker compose exec api sh -c 'env | grep -E "MIGRATIONS_DATABASE_URL|POSTGRES_PASSWORD" || echo "OK: sin credenciales owner"'

# Confirmar healthcheck proxeado con Cache-Control: no-store
curl -i http://127.0.0.1:8080/health

# Confirmar Cache-Control: no-cache + cabeceras de seguridad en PWA y SPA
curl -I http://127.0.0.1:8080/index.html
curl -I http://127.0.0.1:8080/sw.js
curl -I http://127.0.0.1:8080/registerSW.js
curl -I http://127.0.0.1:8080/manifest.webmanifest
```

---

## 13. Despliegue en la nube con Render + Neon (Demo y Personal)

Esta guía despliega dos instancias completamente independientes — **Demo** y **Personal (producción)** — usando **Render** (Web Services con los mismos `Dockerfile` de `backend/` y `frontend/`) y **Neon** (una base/proyecto PostgreSQL para cada entorno).

### Por qué usar `web` Docker (Nginx) y no *Render Static Site*
`*.onrender.com` pertenece a la *Public Suffix List* (dos subdominios `*.onrender.com` son **cross-site**) y los *Static Sites* de Render no soportan *reverse proxy* hacia URLs externas. Usando `frontend/Dockerfile` como Web Service Nginx, el navegador siempre habla con un único origen (`https://<tu-web>.onrender.com`), Nginx reenvía `/api/*` y `/health` hacia `https://<tu-api>.onrender.com`, y la cookie `HttpOnly; Secure; SameSite=Lax` funciona sin problemas en Chrome, Safari y PWA móvil sin comprar dominio propio.

> **Notas sobre el plan Free de Render:**
> 1. Los Web Services gratuitos se duermen tras 15 minutos sin tráfico (~30–60 s al despertar), comparten 750 horas/mes y no incluyen Shell interactivo. Como PostgreSQL vive en **Neon**, las migraciones y la gestión del dueño se ejecutan desde tu PC por TLS — y así **nunca** almacenás la contraseña `neondb_owner` (`MIGRATIONS_DATABASE_URL`) en Render.
> 2. **IP real y rate limiting en plan Free vs pago:** en plan Free no existe red privada entrante, por lo que `web` llama a `api` por su URL pública HTTPS (`https://<tu-api>.onrender.com`) desde la IP pública de egress de Render. Con `FORWARDED_ALLOW_IPS` acotado a redes privadas (`10.0.0.0/8,172.16.0.0/12`), `uvicorn` verá esa IP de egress de `web` como origen (todos los intentos vía `web` comparten el mismo bucket de rate limit en Demo, y en Personal sos el único usuario). En un plan pago de Render podés apuntar `API_UPSTREAM` a la dirección interna privada (`http://<api-private-host>:10000`) para conservar la IP individual de cada cliente sin doble salto público.

### Paso 1 · Preparar las dos bases en Neon (desde tu PC)
Repetí el flujo de la [sección 3](#3-opción-b--postgresql-en-neon-bases-demo-y-personal) una vez para tu base **Demo** y otra para tu base **Personal**:
1. Creá el rol `chanchito_app` en Neon Console y ejecutá `backend/scripts/bootstrap_pg.sql` como `neondb_owner`.
2. Desde tu PC, apuntando `.env` a esa base de Neon (`DATABASE_URL` con `-pooler` + `MIGRATIONS_DATABASE_URL` directo, ambos con `?sslmode=require`):
   ```bash
   cd backend
   uv run python scripts/check_db.py
   uv run alembic upgrade head
   uv run python scripts/create_owner.py --username <usuario_demo_o_personal>
   ```
   *(Para usar `demo` / `demo` exclusivamente en la base Demo desde tu `.env.demo` con `APP_ENV=development`, agregá `--allow-weak-demo-password` al crear o rotar: `uv run python scripts/create_owner.py --rotate-password --username demo --allow-weak-demo-password`. Para migrar tu histórico real a la base Personal antes de usarla, seguí la [sección 11](#11-migración-de-datos-personales-v1--v2-migrate_v1_to_v2py).)*
3. **Solo en la base Demo · poblar 8 meses de datos sintéticos (`seed_demo.py`):** con `.env` apuntando a Neon **Demo** (`APP_ENV=development`, nunca `production`; confirmá el `host/db` en `--dry-run`):
   ```bash
   cd backend
   uv run python scripts/seed_demo.py --dry-run
   uv run python scripts/seed_demo.py --apply
   ```
   - Usa `DATABASE_URL` (`chanchito_app`, solo DML) en una transacción atómica, rechaza correr si `APP_ENV=production` y **aborta automáticamente** si detecta datos previos en tablas transaccionales o `cotizaciones`.
   - Una vez aplicado, los datos quedan **fijos (freezados)** en Neon Demo; Render nunca ejecuta el seed.
   - Para refrescar la Demo más adelante con los últimos 8 meses actualizados (conserva `owner_account`, `refresh_sessions`, `categorias` y `alembic_version`; resetea `configuracion` a `mep` + `40/40/20` y pide confirmar escribiendo `RESET DEMO`):
     ```bash
     uv run python scripts/seed_demo.py --apply --reset --confirm-reset-demo
     ```
   - **Auto-refresh quincenal gratis en GitHub Actions ([`.github/workflows/demo-refresh.yml`](../.github/workflows/demo-refresh.yml)):** corre automáticamente los **días 1 y 15 de cada mes a las 03:00 ART** (cambia de mes al inicio y puebla la actividad de mitad de mes; también se puede disparar a mano desde **Actions → Demo Auto-Refresh → Run workflow**). Para habilitarlo, creá en GitHub (**Settings → Secrets and variables → Actions → New repository secret**) el secreto `DEMO_DATABASE_URL` con la URL `DATABASE_URL` (`chanchito_app`, solo DML, `?sslmode=require`) de tu base Neon **Demo** (acepta tanto `postgresql+psycopg://` como `postgresql://`).

### Paso 2 · Crear el servicio `api` en Render (repetir para Demo y Personal)
En el **Render Dashboard** → **New +** → **Web Service** → conectá tu repositorio de GitHub:

| Campo en Render | Demo | Personal (Producción) |
| --- | --- | --- |
| **Name** | `el-chanchito-demo-api` | `el-chanchito-api` |
| **Branch** | `main` | `main` |
| **Root Directory** | `backend` | `backend` |
| **Runtime** | `Docker` *(detecta `backend/Dockerfile`)* | `Docker` |
| **Health Check Path** | `/health` | `/health` |

**Variables de entorno en `api`** *(generar un `JWT_SECRET_KEY` distinto por entorno con `openssl rand -hex 32`; **no** cargar `MIGRATIONS_DATABASE_URL`)*:

| Variable | Demo | Personal (Producción) |
| --- | --- | --- |
| `APP_ENV` | `production` | `production` |
| `COOKIE_SECURE` | `true` | `true` |
| `TZ` | `America/Argentina/Buenos_Aires` | `America/Argentina/Buenos_Aires` |
| `DATABASE_URL` | URL `-pooler` de Neon **demo** (`chanchito_app`, `?sslmode=require`) | URL `-pooler` de Neon **personal** (`chanchito_app`, `?sslmode=require`) |
| `JWT_SECRET_KEY` | `<secreto aleatorio >= 32 chars>` | `<otro secreto aleatorio >= 32 chars>` |
| `CORS_ORIGINS` | `https://el-chanchito-demo-web.onrender.com` | `https://el-chanchito-web.onrender.com` |
| `FORWARDED_ALLOW_IPS` | `10.0.0.0/8,172.16.0.0/12` *(ajustar si tu proxy difiere)* | `10.0.0.0/8,172.16.0.0/12` |
| `TELEGRAM_BOT_TOKEN` | *(omitir en demo)* | Token de `@BotFather` *(opcional)* |
| `TELEGRAM_WEBHOOK_SECRET` | *(omitir en demo)* | `openssl rand -hex 24` *(opcional)* |
| `TELEGRAM_ALLOWED_CHAT_ID` | *(omitir en demo)* | Tu `chat_id` numérico *(opcional)* |
| `TELEGRAM_ALERTS_ENABLED` | *(omitir / `false`)* | `true` *(alertas `5xx` por Telegram, opcional)* |
| `DEMO_LOGIN_BANNER_ENABLED` | `true` *(muestra recuadro Demo en `/login` y footer Demo en la app)* | *(omitir / `false` — nunca activar en Personal)* |
| `DEMO_LOGIN_USERNAME` | `demo` | *(omitir en Personal)* |
| `DEMO_LOGIN_PASSWORD` | `demo` | *(omitir en Personal)* |

Esperá a que el deploy quede en **Live** y verificá que `https://<tu-api>.onrender.com/health` responda `{"status":"ok","database":"ok"}` y que `/docs` devuelva `404`.

### Paso 3 · Crear el servicio `web` en Render (repetir para Demo y Personal)
En el **Render Dashboard** → **New +** → **Web Service** → mismo repositorio de GitHub:

| Campo en Render | Demo | Personal (Producción) |
| --- | --- | --- |
| **Name** | `el-chanchito-demo-web` | `el-chanchito-web` |
| **Branch** | `main` | `main` |
| **Root Directory** | `frontend` | `frontend` |
| **Runtime** | `Docker` *(detecta `frontend/Dockerfile`)* | `Docker` |
| **Health Check Path** | `/index.html` *(independiente del cold-start de `api`)* | `/index.html` |

**Variable de entorno en `web`** *(importante: **sin `/` final**; Render inyecta `PORT` automáticamente)*:

| Variable | Demo | Personal (Producción) |
| --- | --- | --- |
| `API_UPSTREAM` | `https://el-chanchito-demo-api.onrender.com` | `https://el-chanchito-api.onrender.com` |

*(Si Render asigna un sufijo distinto a las URLs de tus servicios, actualizá `API_UPSTREAM` en `web` y `CORS_ORIGINS` en `api` para que coincidan exactamente.)*

### Paso 4 · Activar webhook de Telegram en Personal (opcional)
Una vez que `el-chanchito-web` y `el-chanchito-api` estén en **Live**, registrá el webhook contra la URL HTTPS de Personal:
```bash
curl -X POST "https://api.telegram.org/bot<TU_TOKEN>/setWebhook" \
  -H "Content-Type: application/json" \
  -d '{"url":"https://el-chanchito-web.onrender.com/api/v1/telegram/webhook","secret_token":"<TU_TELEGRAM_WEBHOOK_SECRET>","allowed_updates":["message","callback_query"]}'
```

### Paso 5 · Verificación en URL (Demo y Personal)
1. Abrí `https://el-chanchito-demo-web.onrender.com` (y luego `https://el-chanchito-web.onrender.com`). *(Si estaban dormidos en plan Free, la primera carga puede demorar ~30–60 s mientras despiertan `web` y `api`.)*
2. Iniciá sesión con el dueño correspondiente y recargá la página (`F5`) → la sesión debe mantenerse activa vía `POST /api/v1/auth/refresh`.
3. En DevTools → **Application → Cookies**, confirmá que `chanchito_refresh_token` tiene `HttpOnly`, `Secure`, `SameSite=Lax` y `Path=/api/v1/auth`.
4. Verificá `https://<tu-web>.onrender.com/health` (`200`) y `https://<tu-api>.onrender.com/docs` (`404`, OpenAPI deshabilitado en producción).
5. Desde el celular, instalá la PWA en la pantalla de inicio y probá cargar un gasto de prueba en Demo.

### Mantener despierta la Demo en horario laboral (opcional · `cron-job.org`)
La API expone dos sondas públicas sin autenticación:
- `GET /health`: readiness completo (verifica PostgreSQL; devuelve `200` o `503`).
- `GET` / `HEAD /live`: liveness liviano que responde `200 {"status": "ok"}` con `Cache-Control: no-store` **sin consultar PostgreSQL** (pensado para *keep-alive* externo sin despertar Neon).

En el plan Free de Render las **750 h/mes** se comparten entre todos los servicios del workspace, y Neon Free otorga **100 CU-hours/mes** (~400 h a `0.25 CU`). Para evitar *cold-starts* largos a recruiters sin agotar la cuota de tu instancia Personal ni despertar Neon:

1. Creá una cuenta gratuita en [cron-job.org](https://cron-job.org) → **Create cronjob**.
2. **URL:** `https://el-chanchito-demo-web.onrender.com/live` *(Nginx proxea `/live` a `demo-api`, así que un solo ping mantiene despiertos ambos servicios sin tocar PostgreSQL)*.
3. **Request method:** `GET` *(o `HEAD`)*.
4. **Execution schedule (Custom / Cron):** `*/12 9-18 * * 1-5` con **Timezone:** `America/Argentina/Buenos_Aires` *(cada 12 min — deja 3 min de margen ante el corte de 15 min de Render — de lunes a viernes, de 09:00 a 18:48 ART; los servicios quedan despiertos hasta ~19:03 ART)*.
   - **Consumo estimado en Render:** `~10.2 h × 22 días × 2 servicios ≈ 448 h/mes` *(quedan **~302 h/mes** libres para tu instancia Personal)*.
   - **Consumo estimado en Neon:** **0 CU-hours** adicionales *(Neon solo despierta en `<1 s` cuando alguien abre/usa realmente la Demo)*.
5. Verificá manualmente con `curl -i https://el-chanchito-demo-web.onrender.com/live` → debe responder `200 {"status":"ok"}` y `Cache-Control: no-store`.
6. *(Recomendado)* Revisá la barra de uso en **Render Dashboard → Billing** durante la primera semana para confirmar el margen real.

### Flujo para futuras actualizaciones de esquema (Alembic)
Cuando un nuevo release incluya una migración de Alembic:
1. Antes o al momento de mergear a `main`, corré desde tu PC `uv run alembic upgrade head` apuntando primero a Neon **Demo** y luego a Neon **Personal** (con `.env.demo` / `.env.personal`).
2. Render reconstruirá y redesplegará automáticamente los contenedores Docker desde `main`.

---

## 14. Integración Continua (GitHub Actions)

El repositorio incluye [`.github/workflows/ci.yml`](../.github/workflows/ci.yml), que se dispara en cada **Pull Request** y en cada **push a `main`**, con `permissions: contents: read` (mínimo privilegio) y `concurrency` para cancelar corridas superadas en ramas de PR sin interrumpir builds de `main`.

### Qué valida cada job (en paralelo)

1. **`Backend (PostgreSQL 18.7)`:**
   - Levanta un servicio `postgres:18.7-alpine` con healthcheck `pg_isready`, instala `uv 0.13.7` y Python `3.15` (desde `backend/.python-version` + `uv sync --frozen`, en paridad con `backend/Dockerfile`).
   - Ejecuta `uv run ruff check .`, `uv run ruff format --check .` y `uv run mypy src tests scripts`.
   - Inicializa la base efímera de CI mediante `uv run python scripts/ci_db.py bootstrap` (`ALTER DATABASE ... SET timezone` + `backend/scripts/bootstrap_pg.sql` creando `btree_gist`, `negocio` y el rol `chanchito_app` sin DDL con credenciales sintéticas).
   - `MIGRATIONS_DATABASE_URL` se acota **únicamente** a los 4 pasos owner (`ci_db.py bootstrap`, `scripts/check_db.py`, `alembic upgrade head` y `alembic check`); los pasos posteriores corren estrictamente sin credenciales de dueño.
   - Valida el esquema migrado en tiempo de ejecución como `chanchito_app` con `uv run python scripts/ci_db.py smoke-check` (`GET /health` → `200`, 10 filas sembradas en `negocio.categorias` y consulta sobre la vista `negocio.v_cuotas_mensuales` con `security_invoker = true`) y cierra con `uv run pytest -v`.

2. **`Frontend (Node 22)`:**
   - Instala dependencias limpias con `npm ci` (en paridad con `frontend/Dockerfile`) y corre `npm run typecheck`, `npm run lint` y `npm run build`.

3. **`OpenAPI ↔ TypeScript Drift`:**
   - Corre en paralelo sin necesidad de PostgreSQL (`uv sync --frozen --no-dev` + `npm ci`).
   - Exporta el esquema OpenAPI en memoria mediante `backend/scripts/export_openapi.py`, regenera `frontend/src/shared/api/schema.d.ts` con `openapi-typescript` y falla con `git diff --exit-code` si algún schema o endpoint de FastAPI cambió sin actualizar el cliente tipado del frontend.

### Recomendación en GitHub (Rulesets)
En **Settings → Rules → Rulesets → New branch ruleset** (apuntando a *Include default branch*, con *Required approvals* en `0` si sos dueño único), marcá como checks obligatorios antes de mergear:
- `Backend (PostgreSQL 18.7)`
- `Frontend (Node 22)`
- `OpenAPI ↔ TypeScript Drift`

---

## 15. Backups automáticos, prueba de restauración y alertas por Telegram

### 1. Ejecutar un backup manual con retención de 7 copias (`backup_db.py`)
El CLI `backend/scripts/backup_db.py` vuelca únicamente el esquema `negocio` en formato custom de PostgreSQL 18 (`--format=custom --compress=9 --no-owner --no-privileges`), usando `MIGRATIONS_DATABASE_URL` (conexión directa, no `-pooler` en Neon):

```bash
cd backend
uv run python scripts/backup_db.py backup
```

- **Detección automática de cliente:** usa `pg_dump`/`pg_restore` 18+ locales si están instalados; si no, ejecuta automáticamente `docker run --rm --network host postgres:18.7-alpine` pasando `PGPASSWORD` únicamente por variable de entorno (nunca en argumentos visibles en `ps`) y preservando todos los parámetros de conexión (como `sslmode` y `options` de Neon).
- **Seguridad e integridad:** escribe de forma atómica en `backups/el_chanchito_YYYYMMDD_HHMMSS_ART.dump` con permisos `0600` (`backups/` y `*.dump` están excluidos en `.gitignore`), valida la tabla de contenidos con `pg_restore --list` y **solo después** poda los dumps viejos conservando los últimos **7** (`--keep 7`).
- **Nota para Docker local:** para correr `backup_db.py` desde el host contra tu Postgres de Docker, levantalo con `docker-compose.dev.yml` y asegurate de que `MIGRATIONS_DATABASE_URL` apunte a `@localhost:5432` (no `@db:5432`).

### 2. Automatizar backups diarios (ejemplo `cron` en Linux / VPS)
Para correr un backup diario a las 03:00 ART apuntando a tu perfil `.env` (con `TELEGRAM_ALERTS_ENABLED=true` para recibir aviso en Telegram si falla):

```cron
0 3 * * * cd /ruta/a/el-chanchito/backend && uv run python scripts/backup_db.py backup >> /ruta/a/el-chanchito/backups/backup.log 2>&1
```

### 3. Prueba reproducible de restauración en una base vacía
Un backup que nunca se restauró no cuenta como respaldo. Para validar un `.dump` sin tocar tus bases reales:

1. Levantá un PostgreSQL `18.7` temporal y vacío en un puerto libre (ej. `55432`):
   ```bash
   docker run -d --name chanchito-restore-test \
     -p 127.0.0.1:55432:5432 \
     -e POSTGRES_DB=el_chanchito_restore \
     -e POSTGRES_USER=chanchito_owner \
     -e POSTGRES_PASSWORD=restore_owner_pass \
     -e TZ=America/Argentina/Buenos_Aires \
     -e PGTZ=America/Argentina/Buenos_Aires \
     postgres:18.7-alpine -c timezone=America/Argentina/Buenos_Aires
   ```
2. Inicializá el esquema vacío y el rol de mínimo privilegio con `bootstrap_pg.sql`:
   ```bash
   cd backend
   MIGRATIONS_DATABASE_URL="postgresql+psycopg://chanchito_owner:restore_owner_pass@127.0.0.1:55432/el_chanchito_restore" \
   APP_DB_USER=chanchito_app \
   APP_DB_PASSWORD=restore_app_pass \
   uv run python scripts/ci_db.py bootstrap
   ```
3. Restaurá el backup dentro de una única transacción atómica (el script exige `--confirm-restore`, verifica que `negocio` esté vacío y omite `CREATE SCHEMA negocio` del TOC para preservar `ALTER DEFAULT PRIVILEGES`):
   ```bash
   RESTORE_TEST_DATABASE_URL="postgresql+psycopg://chanchito_owner:restore_owner_pass@127.0.0.1:55432/el_chanchito_restore" \
   uv run python scripts/backup_db.py restore ../backups/el_chanchito_<TIMESTAMP>_ART.dump \
     --target-url-env RESTORE_TEST_DATABASE_URL \
     --confirm-restore
   ```
4. Confirmá los conteos de filas impresos al final y que el rol `chanchito_app` heredó correctamente los permisos DML (sin DDL) y sin drift de Alembic:
   ```bash
   DATABASE_URL="postgresql+psycopg://chanchito_app:restore_app_pass@127.0.0.1:55432/el_chanchito_restore" \
   MIGRATIONS_DATABASE_URL="postgresql+psycopg://chanchito_owner:restore_owner_pass@127.0.0.1:55432/el_chanchito_restore" \
   uv run python scripts/check_db.py

   DATABASE_URL="postgresql+psycopg://chanchito_app:restore_app_pass@127.0.0.1:55432/el_chanchito_restore" \
   MIGRATIONS_DATABASE_URL="postgresql+psycopg://chanchito_owner:restore_owner_pass@127.0.0.1:55432/el_chanchito_restore" \
   uv run alembic check
   ```
5. Eliminá el contenedor efímero al terminar:
   ```bash
   docker rm -f chanchito-restore-test
   ```

### 4. Alertas mínimas por Telegram (`5xx` en la API y backup fallido)
- **Activación opt-in:** definí `TELEGRAM_ALERTS_ENABLED=true` (junto con `TELEGRAM_BOT_TOKEN` y `TELEGRAM_ALLOWED_CHAT_ID`) en tu instancia **Personal** (en Render o Docker Compose) y en el entorno que corre `backup_db.py`. Dejalo en `false` en desarrollo local y en **Demo**.
- **Anti-spam (`TELEGRAM_ALERT_COOLDOWN_SECONDS=300`):** el servicio `core/alerts.py` deduplica alertas idénticas por firma `(ruta, excepción)` o `(etapa_backup)` durante 5 minutos con memoria acotada.
- **Privacidad y resiliencia:** las alertas `5xx` se envían en segundo plano (`BackgroundTask`) tras responder `500 {"detail": "Internal server error.", "code": "internal_server_error"}` y solo incluyen entorno, método, ruta sin *query string*, tipo de excepción y hora ART (nunca tokens, cookies, DSNs ni payloads). En `backup_db.py`, cualquier URL con credenciales se redacta automáticamente antes de enviar.
