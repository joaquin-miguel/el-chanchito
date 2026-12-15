# el-chanchito (v2)

Gestor de finanzas personales open-source, self-hosted y de **un solo dueño por instancia** (sin multiusuario ni base compartida).

## Stack principal

- **Base de datos:** PostgreSQL 18.7 (Docker local o nube vía `.env`), esquema `negocio` y roles de mínimo privilegio (`owner` solo para migraciones Alembic; `chanchito_app` sin DDL para la API).
- **Backend:** Python 3.15+ (`uv`), FastAPI, Pydantic v2, SQLAlchemy 2.0 (síncrono + `psycopg` 3), Alembic, Argon2id (`argon2-cffi`), `ruff`, `mypy --strict`, `pytest`.
- **Frontend:** React + TypeScript + Vite (PWA instalable con `vite-plugin-pwa`), Tailwind CSS, shadcn/ui, TanStack Query, React Router, Recharts y cliente tipado generado desde OpenAPI (`openapi-typescript` + `openapi-fetch`).

## Arranque rápido (Docker completo · 1 comando)

Para levantar PostgreSQL 18.7, FastAPI y Nginx/React en un único puerto local (`http://127.0.0.1:8080`, sin exponer Postgres ni la API):

```bash
cp .env.example .env
# Editá contraseñas y JWT_SECRET_KEY en .env (por defecto apunta a @db:5432)
docker compose up --build -d
docker compose --profile tools run --rm migrate
docker compose exec api python scripts/create_owner.py --username tu_usuario
```

- Aplicación web + proxy `/api`: `http://127.0.0.1:8080` (configurable vía `WEB_PORT`).
- Si usás **Neon** en vez de Postgres local: `docker compose up --build --no-deps -d api web`.
- Para desplegar **Demo y Personal en Render + Neon**, seguí la guía paso a paso en [docs/operacion.md](docs/operacion.md#13-despliegue-en-la-nube-con-render--neon-demo-y-personal).

## Arranque en desarrollo local (host con hot-reload)

### 1. Configurar variables de entorno y PostgreSQL (puerto `5432` solo en dev)
```bash
cp .env.example .env
# Editá contraseñas y cambiá `@db:5432` por `@localhost:5432` en DATABASE_URL / MIGRATIONS_DATABASE_URL
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d db
```

### 2. Instalar dependencias del backend y verificar la base
```bash
cd backend
uv sync
uv run python scripts/check_db.py
```

### 3. Aplicar migraciones e inicializar la cuenta única del dueño
```bash
uv run alembic upgrade head
uv run python scripts/create_owner.py --username tu_usuario
```
*(Para rotar la contraseña más adelante y revocar sesiones activas: `uv run python scripts/create_owner.py --rotate-password`.)*

### 4. Levantar la API y verificar `/health`
```bash
uv run uvicorn main:app --app-dir src --reload
```
- Health check: `http://127.0.0.1:8000/health`
- OpenAPI / Swagger UI: `http://127.0.0.1:8000/docs`

### 5. Levantar el frontend y sincronizar tipos OpenAPI
Con la API corriendo en `http://127.0.0.1:8000`:
```bash
cd frontend
npm install
npm run api:gen   # regenera src/shared/api/schema.d.ts cuando cambien schemas en FastAPI
npm run dev
```
- Aplicación web local: `http://localhost:5173` (el proxy de Vite reenvía `/api` a `http://127.0.0.1:8000`).

## Verificación de calidad e Integración Continua (CI)

El workflow [.github/workflows/ci.yml](.github/workflows/ci.yml) ejecuta automáticamente esta misma batería en cada Pull Request y push a `main` (con un servicio PostgreSQL `18.7` inicializado con mínimo privilegio y Node `22`). Para correr los mismos chequeos en local:

### Backend
```bash
cd backend
uv run ruff check .
uv run ruff format --check .
uv run mypy src tests scripts
uv run pytest -v
```
*(Con tu `.env` apuntando a tu PostgreSQL **local** de desarrollo, también podés validar esquema y mínimo privilegio con `uv run python scripts/check_db.py`, `uv run alembic upgrade head` y `uv run alembic check`; evitá correr `upgrade head` sin confirmar antes contra qué base apunta `.env`.)*

### Frontend
```bash
cd frontend
npm run typecheck
npm run lint
npm run build
```

## Documentación del proyecto

- [docs/architecture_v2.md](docs/architecture_v2.md): arquitectura modular, modelo de datos y reglas de negocio.
- [docs/operacion.md](docs/operacion.md): operación de PostgreSQL local/Neon, mínimo privilegio, migraciones, Docker Compose productivo, despliegue en Render + Neon y CI en GitHub Actions.
- [docs/prompt_guide_v2.md](docs/prompt_guide_v2.md): hoja de ruta de tickets por fase.
- [AGENTS.md](AGENTS.md): reglas obligatorias de código, arquitectura, testing y documentación viva.
