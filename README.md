# el-chanchito 🐷

[![CI](https://github.com/joaquin-miguel/el-chanchito/actions/workflows/ci.yml/badge.svg)](https://github.com/joaquin-miguel/el-chanchito/actions/workflows/ci.yml)

Gestor de finanzas personales que reemplaza la planilla de Excel por una app de carga diaria y un
pipeline de datos reproducible. Calcula la capacidad de ahorro mensual, las cuotas comprometidas a
futuro, cotizaciones en tiempo real y planificación de viajes multimoneda.

> Estado: **Fase 3 completa (`v1.0.0`)** — PostgreSQL 18.7 con roles de mínimo privilegio,
> migraciones Alembic (`0001`–`0003`), motor de cuotas y viajes en `Decimal`, API FastAPI protegida
> con Bearer token, interfaz Streamlit multipágina (`Inicio`, `Movimientos`, `Análisis`, `Viajes`,
> `Configuración`), integración con DolarAPI (caché + fallback), Bot de Telegram desacoplado,
> pipeline analítico completo en `dbt` (`staging` → `intermediate` → `marts`), CI con GitHub Actions,
> stack completo en Docker Compose multi-etapa con datos demo y backups automáticos verificados con
> retención de 7 copias y alertas por Telegram.
> Ver el brief completo en [`docs/el-chanchito.md`](docs/el-chanchito.md).

## Arquitectura

```
Streamlit (Inicio / Movimientos / Análisis / Viajes / Config) ─┐
Bot de Telegram (carga rápida + /saldo) ───────────────────────┴─> API FastAPI (Bearer) ─> services ─> domain (reglas puras)
                                                                                              └──────> repositories ─> PostgreSQL (negocio)
                                                                                                                            │
                                                                                                                    dbt (chanchito_dbt)
                                                                                                                            ▼
                                                                                                               analytics (staging → int → marts)
```

| Carpeta / Archivo | Responsabilidad |
| --- | --- |
| `src/core/` | Configuración (`.env`), reloj con zona horaria única, sesión de DB, excepciones |
| `src/domain/` | Modelos Pydantic y reglas puras (dinero `Decimal`, meses, cuotas y viajes) |
| `src/repositories/` | Modelos ORM y acceso a datos con SQLAlchemy 2.0 (SCD2, UPSERT) |
| `src/services/` | Casos de uso: única puerta de entrada a las reglas y cliente DolarAPI |
| `src/api/` | FastAPI: adaptador HTTP con autenticación Bearer en un solo punto |
| `src/app/` | Streamlit: cliente HTTP de la API, sin SQL ni reglas de negocio |
| `src/bot/` | Bot de Telegram: parser puro, atajos editables y long-polling por `chat_id` |
| `migrations/` | Migraciones versionadas de Alembic (`0001`–`0003`) |
| `scripts/` | Utilidades CLI (`check_db.py`, `seed_demo.py`, `send_alert.py`) |
| `Dockerfile` / `docker-compose.yml` | Imágenes multi-etapa con `uv` (no-root) y stack completo (`db`, `migrate`, `api`, `app`, `backup`, perfiles `bot`/`demo`/`tools`) |
| `docker/backup/` | Respaldos automáticos verificados de `negocio` (retención 7) y restauración en BD temporal |
| `docker/postgres/` | Script de inicialización: roles de mínimo privilegio (`migrator`, `app`, `dbt`) |
| `dbt/` | Transformaciones analíticas (`staging` → `intermediate` → `marts`), seeds y tests |
| `.github/workflows/ci.yml` | CI automático en GitHub Actions (`ruff`, `mypy`, Alembic, `dbt build`, `pytest`) |
| `.pre-commit-config.yaml` | Hooks rápidos locales de formato, lint e higiene en cada `git commit` |
| `docs/` | Especificación del proyecto (`el-chanchito.md`) y guía operativa (`operacion.md`) |

## Arranque rápido

### Opción A · Todo en Docker Compose (recomendado para probar con datos de ejemplo)

Requisito: Docker con Compose v2.

```bash
cp .env.example .env                             # completar contraseñas y API_TOKEN (openssl rand -hex 32)
docker compose --profile demo up --build -d      # Postgres + migraciones + 6 meses demo + dbt + API + Streamlit
```

Abrí **Streamlit** en `http://localhost:8501` y **Swagger** en `http://127.0.0.1:8000/docs`.  
Para uso personal sin datos de ejemplo: `docker compose up --build -d`. Perfiles opcionales:
`--profile bot` (Telegram) y `--profile tools` (Adminer en `http://127.0.0.1:8040`).

### Opción B · Desarrollo local con `uv`

Requisitos: [uv](https://docs.astral.sh/uv/) y Docker con Compose v2.

```bash
cp .env.example .env              # completar contraseñas y API_TOKEN (openssl rand -hex 32)
uv sync                           # crea .venv con Python 3.12 y dependencias exactas (uv.lock)
docker compose up -d db           # solo Postgres 18.7 con healthcheck
uv run alembic upgrade head       # crea el esquema `negocio` y carga categorías y configuración
```

Para usar la app:

```bash
# Terminal 1 · API FastAPI (Swagger en http://127.0.0.1:8000/docs)
uv run uvicorn api.main:app --reload

# Terminal 2 · Interfaz Streamlit (http://localhost:8501)
uv run streamlit run src/app/main.py

# Terminal 3 (opcional) · Bot de Telegram (requiere TELEGRAM_BOT_TOKEN y TELEGRAM_ALLOWED_CHAT_ID)
uv run python -m bot.main
```

Para correr el pipeline analítico y ver el mapa de linaje en dbt:

```bash
uv run --env-file .env dbt build --project-dir dbt --profiles-dir dbt
uv run --env-file .env dbt docs generate --project-dir dbt --profiles-dir dbt
uv run --env-file .env dbt docs serve --project-dir dbt --profiles-dir dbt --port 8080
```

## Calidad, backups y CI

Activar los hooks locales de `pre-commit` una sola vez por clon:

```bash
uv run pre-commit install
```

Verificaciones manuales equivalentes a lo que corre GitHub Actions en cada PR:

```bash
uv run ruff check . && uv run ruff format --check .
uv run mypy src tests scripts
uv run pytest --cov
```

Backups diarios automáticos (guardados en `data/private/backups/`, ignorado por git):

```bash
# Disparar un respaldo manual verificado ahora
docker compose exec backup /scripts/backup.sh
```

Ver guía de restauración verificable, bot de Telegram y despliegue seguro en [`docs/operacion.md`](docs/operacion.md).

## Reglas del proyecto

- **Dinero:** `Decimal` en Python y `NUMERIC(14, 2)` en PostgreSQL y dbt. `float` está prohibido.
- **Zona horaria única:** `America/Argentina/Buenos_Aires` (contenedor, base, sesiones, código y dbt).
- **Idioma:** identificadores, docstrings y commits en inglés; interfaz y documentación en español.
- **Datos reales:** viven en `data/private/`, ignorada por git.

## Licencia

MIT.
