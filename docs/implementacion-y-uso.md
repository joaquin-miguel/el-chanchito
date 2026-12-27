# Guía de implementación y uso — el-chanchito

Esta guía está pensada para cualquier persona que quiera descargar este repositorio, levantar su propia instancia privada de **el-chanchito** (en su computadora o en la nube) y empezar a usarla todos los días.

## Contenido

1. [Elegí cómo levantarla](#1-elegí-cómo-levantarla)
2. [Opción A · Instalación rápida en local con Docker Compose](#2-opción-a--instalación-rápida-en-local-con-docker-compose)
3. [Opción B · Despliegue en la nube gratis (Render + Neon)](#3-opción-b--despliegue-en-la-nube-gratis-render--neon)
4. [Primeros pasos: cómo usar la app en el día a día](#4-primeros-pasos-cómo-usar-la-app-en-el-día-a-día)
5. [Instalar la app en el celular o escritorio (PWA)](#5-instalar-la-app-en-el-celular-o-escritorio-pwa)
6. [Bot de Telegram (opcional): carga rápida y `/saldo`](#6-bot-de-telegram-opcional-carga-rápida-y-saldo)
7. [Backups, restauración y alertas opcionales](#7-backups-restauración-y-alertas-opcionales)
8. [Extras: datos de ejemplo, actualizaciones y modo desarrollo](#8-extras-datos-de-ejemplo-actualizaciones-y-modo-desarrollo)

---

## 1. Elegí cómo levantarla

**el-chanchito** funciona bajo el modelo de **un solo dueño por instancia**: no hay registro público ni cuentas compartidas. Vos elegís dónde corren la app y tu base de datos PostgreSQL:

| Escenario | Ideal si querés... | Qué necesitás |
| --- | --- | --- |
| **Local con Docker Compose** | Probarla o usarla en tu PC sin depender de servicios externos. | Git, Docker y Docker Compose. |
| **Nube gratuita (Render + Neon)** | Acceder desde el celular y cualquier lugar del mundo con HTTPS y PWA instalable, sin pagar servidor. | Cuenta en GitHub, [Neon](https://neon.tech) y [Render](https://render.com), más `uv` en tu PC para inicializar la base. |
| **VPS propio con Docker** | Tenerla 24/7 en tu propio servidor. | Docker Compose detrás de un proxy con HTTPS (ej. Caddy o Traefik). |
| **Desarrollo local (host)** | Modificar el código con hot-reload. | Docker (para Postgres), Python 3.15+ (`uv`) y Node.js 22+. |

---

## 2. Opción A · Instalación rápida en local con Docker Compose

Este camino levanta **PostgreSQL 18.7**, la **API FastAPI** y la **interfaz web (Nginx + React)** en un único puerto local (`http://127.0.0.1:8080`), sin exponer la base de datos ni la API hacia afuera.

### Paso 1 · Clonar el repositorio y crear `.env`

```bash
git clone https://github.com/joaquin-miguel/el-chanchito.git
cd el-chanchito
cp .env.example .env
```

Abrí `.env` y reemplazá al menos estos valores:
- `POSTGRES_PASSWORD` y `APP_DB_PASSWORD`: elegí dos contraseñas distintas.
- `DATABASE_URL` y `MIGRATIONS_DATABASE_URL`: actualizá las contraseñas dentro de ambas URLs para que coincidan con `APP_DB_PASSWORD` y `POSTGRES_PASSWORD` respectivamente (dejá `@db:5432` tal como viene).
- `JWT_SECRET_KEY`: generá un secreto aleatorio de al menos 32 caracteres, por ejemplo con:
  ```bash
  openssl rand -hex 32
  ```

> **Nota sobre HTTP local:** para usarla en `http://127.0.0.1:8080` sin HTTPS, dejá `APP_ENV=development` y `COOKIE_SECURE=false`. En `APP_ENV=production` la API exige obligatoriamente `COOKIE_SECURE=true` (HTTPS).

### Paso 2 · Construir y levantar los contenedores

```bash
docker compose up --build -d
docker compose ps
```

Esperá unos segundos hasta que `db`, `api` y `web` aparezcan como `healthy`. En el primer arranque, Postgres ejecuta automáticamente `backend/scripts/bootstrap_pg.sql` para crear el esquema `negocio`, habilitar `btree_gist` y configurar el rol de mínimo privilegio `chanchito_app`.

### Paso 3 · Aplicar migraciones y crear tu cuenta de dueño

```bash
# 1. Crear tablas y vistas en PostgreSQL (usa el contenedor efímero `migrate`)
docker compose --profile tools run --rm migrate

# 2. Crear tu único usuario dueño (te va a pedir la contraseña de forma oculta, mín. 8 caracteres)
docker compose exec api python scripts/create_owner.py --username tu_usuario
```

### Paso 4 · Entrar a la aplicación

Abrí **[http://127.0.0.1:8080](http://127.0.0.1:8080)** en tu navegador e iniciá sesión con el usuario y contraseña que acabás de crear. *(Si querés cambiar el puerto `8080`, editá `WEB_PORT` en `.env`.)*

### Recuperar o cambiar tu contraseña más adelante

Como no existe recuperación por email, si olvidás la contraseña o querés rotarla la cambiás directamente desde la terminal (esto además cierra automáticamente todas las sesiones abiertas en otros dispositivos):

```bash
docker compose exec api python scripts/create_owner.py --rotate-password
```

---

## 3. Opción B · Despliegue en la nube gratis (Render + Neon)

Esta configuración te permite usar la app desde el celular en cualquier parte del mundo con HTTPS gratis, usando **Neon** para PostgreSQL y **Render** para la API y el frontend.

### ¿Por qué desplegar `web` como Docker (Nginx) y no como *Static Site*?
En Render, dos subdominios `*.onrender.com` se consideran *cross-site* para las cookies del navegador y los *Static Sites* no soportan reverse proxy hacia URLs externas. Al servir el frontend con `frontend/Dockerfile` (Nginx), el navegador habla siempre con un único dominio (`https://<tu-web>.onrender.com`), Nginx reenvía `/api/*` hacia tu API y la cookie de sesión `HttpOnly; Secure; SameSite=Lax` funciona sin problemas en Chrome, Safari y PWA móvil sin comprar dominio propio.

> **Sobre el plan gratuito de Render:** los Web Services gratuitos se duermen tras 15 minutos sin tráfico (~30–60 s al despertar), comparten 750 horas/mes y no tienen terminal interactiva. Por eso las migraciones y la creación de usuario se corren desde tu PC por TLS contra Neon — lo cual además tiene la ventaja de que la contraseña dueño (`MIGRATIONS_DATABASE_URL`) **nunca** se guarda en Render.

### Paso 1 · Preparar tu base de datos en Neon (desde tu PC)

1. Creá un proyecto nuevo en [Neon](https://neon.tech) (PostgreSQL 18).
2. En **Neon Console → Roles → New role**, creá el rol `chanchito_app` y guardá su contraseña.
3. Abrí el **Neon SQL Editor** conectado como `neondb_owner` sobre `neondb`, pegá el contenido completo de [`backend/scripts/bootstrap_pg.sql`](../backend/scripts/bootstrap_pg.sql) y ejecutalo.
   - Esto habilita `btree_gist`, crea el esquema `negocio` y le da a `chanchito_app` permisos solo DML (`SELECT, INSERT, UPDATE, DELETE`, sin DDL).
4. En tu PC, creá o editá `.env` con las dos URLs de Neon (manteniendo `?sslmode=require`):
   ```env
   # API en runtime: usar el endpoint pooled (-pooler) con chanchito_app
   DATABASE_URL=postgresql+psycopg://chanchito_app:<PASSWORD_APP>@<ENDPOINT-POOLER>.neon.tech/neondb?sslmode=require

   # Migraciones Alembic: usar el endpoint directo (sin -pooler) con neondb_owner
   MIGRATIONS_DATABASE_URL=postgresql+psycopg://neondb_owner:<PASSWORD_OWNER>@<ENDPOINT-DIRECTO>.neon.tech/neondb?sslmode=require
   ```
5. Desde la carpeta `backend/` (con [`uv`](https://docs.astral.sh/uv/) instalado), verificá permisos, aplicá las migraciones y creá tu cuenta:
   ```bash
   cd backend
   uv sync
   uv run python scripts/check_db.py
   uv run alembic upgrade head
   uv run python scripts/create_owner.py --username tu_usuario
   ```

*(Si usás **Supabase** u otro PostgreSQL gestionado, el flujo es equivalente: crear `chanchito_app` sin permisos DDL, ejecutar `bootstrap_pg.sql` con el rol dueño y usar `?sslmode=require`.)*

### Paso 2 · Crear el servicio `api` en Render

Hacé un fork de este repositorio en tu cuenta de GitHub y, en **Render Dashboard → New + → Web Service**, conectalo con estos parámetros:

| Campo | Valor |
| --- | --- |
| **Name** | `el-chanchito-api` *(o el nombre que prefieras)* |
| **Branch** | `main` |
| **Root Directory** | `backend` |
| **Runtime** | `Docker` |
| **Health Check Path** | `/health` |

Cargá estas **variables de entorno** en `api` *(nunca cargues `MIGRATIONS_DATABASE_URL` en Render)*:

| Variable | Valor |
| --- | --- |
| `APP_ENV` | `production` |
| `COOKIE_SECURE` | `true` |
| `TZ` | `America/Argentina/Buenos_Aires` |
| `DATABASE_URL` | Tu URL `-pooler` de Neon con `chanchito_app` y `?sslmode=require` |
| `JWT_SECRET_KEY` | Secreto aleatorio de al menos 32 caracteres (`openssl rand -hex 32`) |
| `CORS_ORIGINS` | `https://<tu-servicio-web>.onrender.com` *(la URL exacta del Paso 3)* |
| `FORWARDED_ALLOW_IPS` | `10.0.0.0/8,172.16.0.0/12` |
| `TELEGRAM_BOT_TOKEN` | *(Opcional)* Token de `@BotFather` |
| `TELEGRAM_WEBHOOK_SECRET` | *(Opcional)* `openssl rand -hex 24` |
| `TELEGRAM_ALLOWED_CHAT_ID` | *(Opcional)* Tu `chat_id` numérico |
| `TELEGRAM_ALERTS_ENABLED` | *(Opcional)* `true` para recibir alertas `5xx` por Telegram |

Cuando quede en estado **Live**, comprobá que `https://<tu-api>.onrender.com/health` devuelva `{"status":"ok","database":"ok"}` y que `/docs` responda `404` (Swagger se deshabilita automáticamente en producción).

### Paso 3 · Crear el servicio `web` en Render

Creá un segundo **Web Service** conectado al mismo repositorio:

| Campo | Valor |
| --- | --- |
| **Name** | `el-chanchito-web` *(o el nombre que prefieras)* |
| **Branch** | `main` |
| **Root Directory** | `frontend` |
| **Runtime** | `Docker` |
| **Health Check Path** | `/index.html` |

Agregá esta única variable de entorno *(Render inyecta `PORT` automáticamente; asegurate de **no** poner `/` al final)*:

| Variable | Valor |
| --- | --- |
| `API_UPSTREAM` | `https://<tu-servicio-api>.onrender.com` |

*(Si Render le agregó un sufijo aleatorio a la URL de `web`, actualizá `CORS_ORIGINS` en el servicio `api` para que coincida exactamente.)*

### Paso 4 · Verificación final

1. Abrí `https://<tu-servicio-web>.onrender.com` e iniciá sesión con tu usuario.
2. Recargá la página (`F5`) → la sesión tiene que mantenerse activa sin pedirte login otra vez.
3. Comprobá `https://<tu-servicio-web>.onrender.com/health` → debe responder `200`.

### Tip opcional: evitar *cold-starts* en Render Free con `/live`

La API expone `GET` / `HEAD /live`, un endpoint liviano que responde `200 {"status":"ok"}` **sin consultar PostgreSQL** (así no despierta Neon ni consume CU-hours). Si querés mantener tu instancia despierta en cierta franja horaria, podés configurar un cron gratuito (por ejemplo en [cron-job.org](https://cron-job.org)) que haga ping cada 12 minutos a `https://<tu-servicio-web>.onrender.com/live` únicamente en el horario en que solés usar la app, cuidando de no superar las 750 h/mes gratuitas de Render entre ambos servicios.

### Variante: Docker local apuntando a Neon

Si ya tenés tu base en Neon y querés correr `api` + `web` en tu PC sin levantar el contenedor de Postgres local:

```bash
docker compose up --build --no-deps -d api web
```

---

## 4. Primeros pasos: cómo usar la app en el día a día

Una vez que iniciaste sesión por primera vez, este es el orden más cómodo para dejar la app lista en 5 minutos:

1. **Ajustá tus preferencias en `Configuración`:**
   - Elegí tu **dólar de referencia** (`MEP` por defecto, u `Oficial`) y revisá la regla de distribución del panel de Inicio (por defecto `40%` fijos/cuotas, `40%` variables y `20%` ahorro).
   - Revisá las **10 categorías iniciales** (*Vivienda, Servicios, Comida, Transporte, Salud, Salidas y ocio, Suscripciones, Compras, Educación, Otros*): podés renombrar, sumar nuevas o desactivar las que no uses sin romper históricos.
   - *(Opcional)* Cargá tu **tope de gasto mensual global** y topes por categoría en la pestaña **Presupuestos** para ver barras de avance, margen diario y proyección de cierre.
2. **Cargá tus medios de pago y compromisos en `Tarjetas y fijos`:**
   - Creá tus tarjetas de crédito (con últimos 4 dígitos, cierre y vencimiento informativos) y otros medios como débito o efectivo.
   - Cargá tus **gastos fijos** (alquiler, internet, gym, suscripciones). Cuando algún servicio aumente, usá la acción de **actualizar monto** con la fecha desde la que rige el nuevo precio: los meses anteriores quedan intactos.
   - Cargá las **compras en cuotas** que tengas en curso para que aparezcan en el resumen mensual y en la proyección futura.
3. **Rutina diaria:**
   - Tocá **Carga rápida** (botón en la barra lateral en compu o el botón central `+` en el celular) para registrar un gasto variable, una compra en cuotas o un ingreso en pocos segundos.
   - Consultá **Inicio** para seguir el saldo del mes, las barras de ingresos vs. egresos y tus próximos compromisos. Si abrís la app en un lugar público, activá el botón del **ojito** para ocultar los montos.
   - Usá **Movimientos** para filtrar, buscar, editar o eliminar registros del mes.
   - Usá **Análisis** para ver la evolución de `6m` o `12m` y hacé clic sobre cualquier mes o categoría para aplicar filtro cruzado sobre todo el tablero.
4. **Planificá tus viajes en `Viajes`:**
   - Armá presupuestos por viaje en distintas monedas (`ARS`, `USD`, `EUR`, `BRL`, `CLP`, `UYU`) separando ítems *estimados*, *reservados* y *pagados*, sin mezclarlos con tu flujo mensual cotidiano.

---

## 5. Instalar la app en el celular o escritorio (PWA)

Cuando la app corre sobre **HTTPS** (por ejemplo en Render o en un VPS con TLS), podés instalarla como aplicación nativa (*Progressive Web App*):

- **Android (Chrome / Edge):** abrí la URL de tu instancia → menú `⋮` → **Instalar aplicación** / **Agregar a la pantalla principal**.
- **iPhone / iPad (Safari):** abrí la URL → botón **Compartir** → **Agregar a inicio**.
- **Escritorio (Chrome / Edge):** hacé clic en el ícono de instalación a la derecha de la barra de direcciones.

Una vez instalada, se abre en pantalla completa (`standalone`) e incluye el acceso directo **Carga rápida** (`/?quick=1`) para anotar gastos al instante. Por seguridad, el *Service Worker* solo cachea archivos estáticos y **nunca** guarda respuestas de `/api/*` ni datos financieros en el dispositivo.

---

## 6. Bot de Telegram (opcional): carga rápida y `/saldo`

El bot es 100% opcional (la app funciona igual si no lo configurás). Te permite anotar gastos, ingresos o cuotas y consultar `/saldo` desde Telegram, restringido estrictamente a tu único `chat_id`.

### Paso 1 · Crear el bot y obtener tu `chat_id`

1. En Telegram buscá a **`@BotFather`** y enviale `/newbot`. Seguí las instrucciones y guardá el token en `TELEGRAM_BOT_TOKEN` dentro de tu `.env` (o en las variables de Render).
2. *(Opcional recomendado)* En `@BotFather` corré `/setcommands`, elegí tu bot y pegá:
   ```text
   saldo - Ver el saldo restante del mes actual
   ayuda - Mostrar ejemplos de carga rápida
   ```
3. Abrí el chat con tu bot nuevo y mandale cualquier mensaje (por ejemplo `hola`).
4. Abrí en tu navegador `https://api.telegram.org/bot<TU_TOKEN>/getUpdates`, buscá `"chat":{"id": 123456789}` y guardá ese número en `TELEGRAM_ALLOWED_CHAT_ID`.

### Paso 2 · Elegir modo de conexión

- **Si estás en la nube con HTTPS (modo webhook 24/7):**
  1. Generá un secreto aleatorio (`openssl rand -hex 24`) y cargalo en `TELEGRAM_WEBHOOK_SECRET` junto con `TELEGRAM_BOT_TOKEN` y `TELEGRAM_ALLOWED_CHAT_ID`.
  2. Registrá el webhook apuntando a tu instancia:
     ```bash
     curl -X POST "https://api.telegram.org/bot<TU_TOKEN>/setWebhook" \
       -H "Content-Type: application/json" \
       -d '{"url":"https://<tu-dominio>/api/v1/telegram/webhook","secret_token":"<TU_TELEGRAM_WEBHOOK_SECRET>","allowed_updates":["message","callback_query"]}'
     ```
- **Si estás probando en local (sin dominio público, modo long-polling):**
  ```bash
  cd backend
  uv run python scripts/run_telegram_polling.py
  ```
  *(Al iniciar limpia cualquier webhook anterior automáticamente. Agregá `--drop-pending` si querés descartar mensajes viejos acumulados. Detenelo con `Ctrl+C`.)*

### Comandos y sintaxis para el uso diario

| Qué querés hacer | Qué escribís en Telegram | Qué hace el bot |
| --- | --- | --- |
| **Gasto variable (`ARS`)** | `2500 comida café` | Guarda `$ 2.500,00` en **Comida** con concepto `café` (fecha hoy ART) y responde con el saldo restante. |
| **Gasto sin concepto** | `18000 transporte` | Guarda `$ 18.000,00` en **Transporte** y devuelve el saldo restante. |
| **Gasto sin escribir categoría** | `2500 café` *(o solo `2500`)* | Muestra botones con tus categorías activas + *Cancelar* (vigencia 10 min). Tocás una y se guarda. |
| **Ingreso (`ARS`)** | `+500000 sueldo` *(o `+500000 sueldo abril`)* | Guarda el ingreso (`sueldo`, `bono` u `otro`; si omitís tipo, usa `otro`). |
| **Ingreso (`USD`)** | `+1200 usd bono cliente` | Guarda el ingreso en `USD` (también acepta `u$s` o `us$` justo después del monto). |
| **Compra en cuotas** | `85000 compras 6c zapatillas` | Crea 6 cuotas sin interés desde el mes actual en **Compras** y responde con el valor mensual + saldo. |
| **Cuotas en USD o sin categoría** | `300 usd compras 3c vuelo` · `85000 6c zapatillas` | Soporta `usd` y abre los botones de categoría si no la escribiste. |
| **Ver resumen del mes** | `/saldo` | Muestra ingresos, egresos (fijos, variables y cuotas), sobrante y consolidado al dólar de referencia. |
| **Ayuda rápida** | `/ayuda` *(o `/start`)* | Envía una chuleta de ejemplos directamente en el chat. |

**Tips prácticos:**
- Acepta formatos como `2500`, `2500,50`, `2500.50`, `85.000`, `1.250.000,75` y signo `$` opcional.
- Las categorías ignoran mayúsculas y tildes (`educacion` matchea **Educación**) y en nombres largos alcanza con la primera palabra si es única (`salidas` → **Salidas y ocio**).
- Los gastos variables son solo en `ARS`; para editar o borrar registros se usa la app web / PWA.

---

## 7. Backups, restauración y alertas opcionales

### Hacer un backup manual con retención de 7 copias

El script `backend/scripts/backup_db.py` genera un dump comprimido del esquema `negocio` (usa `MIGRATIONS_DATABASE_URL`, conexión directa si estás en Neon), valida su integridad con `pg_restore --list`, guarda el archivo en `backups/` con permisos `0600` (ignorado por Git) y conserva automáticamente los últimos **7** respaldos:

```bash
cd backend
uv run python scripts/backup_db.py backup
```

*(Si no tenés `pg_dump` 18+ instalado en el sistema, el script usa automáticamente un contenedor efímero de `postgres:18.7-alpine` sin exponer contraseñas en los argumentos del proceso. Para respaldar tu Postgres local de Docker, levantalo con `docker-compose.dev.yml` y usá `@localhost:5432` en `MIGRATIONS_DATABASE_URL`.)*

### Automatizar backups diarios (ejemplo `cron` en Linux / VPS)

```cron
0 3 * * * cd /ruta/a/el-chanchito/backend && uv run python scripts/backup_db.py backup >> /ruta/a/el-chanchito/backups/backup.log 2>&1
```

### Probar una restauración en una base vacía

Para validar que un archivo `.dump` realmente se restaura bien sin tocar tus datos reales:

```bash
# 1. Levantar un PostgreSQL 18.7 temporal en el puerto 55432
docker run -d --name chanchito-restore-test \
  -p 127.0.0.1:55432:5432 \
  -e POSTGRES_DB=el_chanchito_restore \
  -e POSTGRES_USER=chanchito_owner \
  -e POSTGRES_PASSWORD=restore_owner_pass \
  -e TZ=America/Argentina/Buenos_Aires \
  -e PGTZ=America/Argentina/Buenos_Aires \
  postgres:18.7-alpine -c timezone=America/Argentina/Buenos_Aires

# 2. Inicializar esquema vacío y rol mínimo privilegio
cd backend
MIGRATIONS_DATABASE_URL="postgresql+psycopg://chanchito_owner:restore_owner_pass@127.0.0.1:55432/el_chanchito_restore" \
APP_DB_USER=chanchito_app \
APP_DB_PASSWORD=restore_app_pass \
uv run python scripts/ci_db.py bootstrap

# 3. Restaurar el backup de forma atómica
RESTORE_TEST_DATABASE_URL="postgresql+psycopg://chanchito_owner:restore_owner_pass@127.0.0.1:55432/el_chanchito_restore" \
uv run python scripts/backup_db.py restore ../backups/el_chanchito_<TIMESTAMP>_ART.dump \
  --target-url-env RESTORE_TEST_DATABASE_URL \
  --confirm-restore

# 4. Verificar permisos y cero drift de esquema
DATABASE_URL="postgresql+psycopg://chanchito_app:restore_app_pass@127.0.0.1:55432/el_chanchito_restore" \
MIGRATIONS_DATABASE_URL="postgresql+psycopg://chanchito_owner:restore_owner_pass@127.0.0.1:55432/el_chanchito_restore" \
uv run python scripts/check_db.py

DATABASE_URL="postgresql+psycopg://chanchito_app:restore_app_pass@127.0.0.1:55432/el_chanchito_restore" \
MIGRATIONS_DATABASE_URL="postgresql+psycopg://chanchito_owner:restore_owner_pass@127.0.0.1:55432/el_chanchito_restore" \
uv run alembic check

# 5. Eliminar el contenedor temporal
docker rm -f chanchito-restore-test
```

### Alertas por Telegram ante errores `5xx` o backup fallido

Si ya configuraste `TELEGRAM_BOT_TOKEN` y `TELEGRAM_ALLOWED_CHAT_ID`, podés activar `TELEGRAM_ALERTS_ENABLED=true` en tu instancia productiva (y en el entorno del cron de backups). Las alertas tienen cooldown anti-spam (`TELEGRAM_ALERT_COOLDOWN_SECONDS=300`) y nunca incluyen tokens, cookies, credenciales ni payloads sensibles.

---

## 8. Extras: datos de ejemplo, actualizaciones y modo desarrollo

### Poblar datos de ejemplo (Modo Demo)

Si querés ver la app con **8 meses de datos sintéticos realistas** (movimientos, tarjetas, fijos, cuotas, presupuestos y viajes) antes de cargar los tuyos —o montar tu propia instancia de prueba—, podés usar `scripts/seed_demo.py` contra una base vacía con `APP_ENV=development` (nunca corre sobre `APP_ENV=production` ni pisa bases que ya tengan datos sin confirmación explícita):

```bash
cd backend
uv run python scripts/seed_demo.py --dry-run
uv run python scripts/seed_demo.py --apply
```

Para resetear y refrescar una base de prueba más adelante (conservando el usuario dueño y las categorías):

```bash
uv run python scripts/seed_demo.py --apply --reset --confirm-reset-demo
```

- Si querés mostrar un cartel informativo con credenciales en la pantalla de Login exclusivamente en una instancia de prueba, definí `DEMO_LOGIN_BANNER_ENABLED=true`, `DEMO_LOGIN_USERNAME` y `DEMO_LOGIN_PASSWORD` (nunca en tu instancia personal).
- El repositorio también incluye [`.github/workflows/demo-refresh.yml`](../.github/workflows/demo-refresh.yml) por si querés refrescar automáticamente una instancia demo en Neon los días 1 y 15 de cada mes configurando el secreto `DEMO_DATABASE_URL` en GitHub Actions.

### Actualizar tu instancia cuando haya cambios nuevos

1. Traé los últimos cambios del repositorio (`git pull`).
2. Aplicá migraciones pendientes de Alembic antes de levantar el código nuevo:
   - En Docker local: `docker compose --profile tools run --rm migrate` y luego `docker compose up --build -d`.
   - En Render + Neon: corré `uv run alembic upgrade head` desde tu PC apuntando a tu base de Neon y dejá que Render reconstruya desde `main`.

### Desarrollo local en el host (hot-reload)

Si querés modificar el proyecto en local con recarga instantánea:

1. **Variables de entorno y Postgres en loopback:** copiá `.env.example` a `.env`, cambiá `@db:5432` por `@localhost:5432` en `DATABASE_URL` y `MIGRATIONS_DATABASE_URL`, y levantá solo la base de datos:
   ```bash
   docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d db
   ```
   *(Tip: gracias a `.gitignore`, podés mantener perfiles locales como `.env.local` y `.env.nube` fuera de Git y copiar el que necesites a `.env`, verificando siempre con `uv run python scripts/check_db.py` antes de migrar.)*

2. **Backend (FastAPI + `uv`):**
   ```bash
   cd backend
   uv sync
   uv run python scripts/check_db.py
   uv run alembic upgrade head
   uv run python scripts/create_owner.py --username tu_usuario
   uv run uvicorn main:app --app-dir src --reload
   ```
   - API / Health: `http://127.0.0.1:8000/health`
   - Swagger UI (solo en `APP_ENV=development`): `http://127.0.0.1:8000/docs`

3. **Frontend (Vite + React + OpenAPI):**
   ```bash
   cd frontend
   npm install
   npm run api:gen   # regenera src/shared/api/schema.d.ts desde http://127.0.0.1:8000/openapi.json
   npm run dev
   ```
   - App web local: `http://localhost:5173` (el proxy de Vite reenvía `/api` a `http://127.0.0.1:8000`).
   - Si modificaste schemas en FastAPI y querés regenerar `schema.d.ts` **sin levantar Uvicorn ni PostgreSQL**:
     ```bash
     uv --directory backend run python scripts/export_openapi.py --output /tmp/openapi.json
     npm --prefix frontend exec --no -- openapi-typescript /tmp/openapi.json -o frontend/src/shared/api/schema.d.ts
     ```
   - Para probar el Service Worker y el manifest de la PWA en local: `npm run build && npm run preview` en `http://localhost:4173`.

4. **Chequeos de calidad (mismos que corre CI):**
   ```bash
   # Backend
   cd backend
   uv run ruff check .
   uv run ruff format --check .
   uv run mypy src tests scripts
   uv run pytest -v

   # Frontend
   cd ../frontend
   npm run typecheck
   npm run lint
   npm run build
   ```

Para entender cómo está organizado el código por dentro, las tablas de PostgreSQL y las reglas de negocio, seguí en **[docs/arquitectura.md](arquitectura.md)**.
