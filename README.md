# el-chanchito 🐷

Gestor de finanzas personales que reemplaza la planilla de Excel por una app de carga diaria y un
pipeline de datos reproducible. Calcula la capacidad de ahorro mensual, las cuotas comprometidas a
futuro y la evolución de las inversiones en dólares.

> Estado: **Fase 1 completa (MVP local)** — PostgreSQL 18.7 con roles de mínimo privilegio,
> esquema versionado con Alembic, motor de cuotas en `Decimal`, API FastAPI protegida con Bearer
> token, interfaz Streamlit multipágina (Inicio, Gastos fijos SCD2, Configuración 50/30/20) y
> pipeline analítico completo en dbt (`staging` → `intermediate` → `marts`).
> Ver el brief completo en [`docs/el-chanchito.md`](docs/el-chanchito.md).

## Arquitectura

```
Streamlit (Inicio / Análisis / Configuración) ─┐
Bot de Telegram (Fase 2) ──────────────────────┴─> API FastAPI (Bearer) ─> services ─> domain (reglas puras)
                                                                              └──────> repositories ─> PostgreSQL (negocio)
                                                                                                             │
                                                                                                     dbt (chanchito_dbt)
                                                                                                             ▼
                                                                                                analytics (staging → int → marts)
```

| Carpeta | Responsabilidad |
| --- | --- |
| `src/core/` | Configuración (`.env`), reloj con zona horaria única, sesión de DB, excepciones |
| `src/domain/` | Modelos Pydantic y reglas puras (dinero `Decimal`, meses y motor de cuotas) |
| `src/repositories/` | Modelos ORM y acceso a datos con SQLAlchemy 2.0 (SCD2, UPSERT) |
| `src/services/` | Casos de uso: única puerta de entrada a las reglas |
| `src/api/` | FastAPI: adaptador HTTP con autenticación Bearer en un solo punto |
| `src/app/` | Streamlit: cliente HTTP de la API, sin SQL ni reglas de negocio |
| `migrations/` | Migraciones versionadas de Alembic |
| `docker/postgres/` | Script de inicialización: roles de mínimo privilegio (`migrator`, `app`, `dbt`) |
| `dbt/` | Transformaciones analíticas (`staging` → `intermediate` → `marts`), seeds y tests |
| `docs/` | Brief y guías paso a paso en `docs/estructura/` |

## Arranque rápido

Requisitos: [uv](https://docs.astral.sh/uv/) y Docker con Compose v2.

```bash
cp .env.example .env              # completar contraseñas y API_TOKEN (openssl rand -hex 32)
uv sync                           # crea .venv con Python 3.12 y dependencias exactas (uv.lock)
docker compose up -d --wait       # Postgres 18.7 con healthcheck
uv run alembic upgrade head       # crea el esquema `negocio` y carga categorías y configuración
```

Para usar la app (2 terminales):

```bash
# Terminal 1 · API FastAPI (Swagger en http://127.0.0.1:8000/docs)
uv run uvicorn api.main:app --reload

# Terminal 2 · Interfaz Streamlit (http://localhost:8501)
uv run streamlit run src/app/main.py
```

Para correr el pipeline analítico y ver el mapa de linaje en dbt:

```bash
uv run --env-file .env dbt build --project-dir dbt --profiles-dir dbt
uv run --env-file .env dbt docs generate --project-dir dbt --profiles-dir dbt
uv run --env-file .env dbt docs serve --project-dir dbt --profiles-dir dbt --port 8080
```

Verificaciones de calidad:

```bash
uv run ruff check . && uv run ruff format --check .
uv run mypy src tests scripts
uv run pytest --cov
```

## Reglas del proyecto

- **Dinero:** `Decimal` en Python y `NUMERIC(14, 2)` en PostgreSQL y dbt. `float` está prohibido.
- **Zona horaria única:** `America/Argentina/Buenos_Aires` (contenedor, base, sesiones, código y dbt).
- **Idioma:** identificadores, docstrings y commits en inglés; interfaz y documentación en español.
- **Datos reales:** viven en `data/private/`, ignorada por git.

## Licencia

MIT.
