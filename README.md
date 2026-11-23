# el-chanchito 🐷

Gestor de finanzas personales que reemplaza la planilla de Excel por una app de carga diaria y un
pipeline de datos reproducible. Calcula la capacidad de ahorro mensual, las cuotas comprometidas a
futuro y la evolución de las inversiones en dólares.

> Estado: **Fase 1 · Día 1** — Postgres en Docker, esquema versionado con Alembic y motor de cuotas
> con tests. Ver el brief completo en [`docs/el-chanchito.md`](docs/el-chanchito.md).

## Arquitectura

```
Streamlit (Hoy / Análisis) ─┐
Bot de Telegram (Fase 2) ───┴─> API FastAPI ─> services ─> domain (reglas puras)
                                                 └──────> repositories ─> PostgreSQL ─> dbt ─> marts
```

| Carpeta              | Responsabilidad                                                         |
| -------------------- | ----------------------------------------------------------------------- |
| `src/core/`          | Configuración (`.env`), reloj con zona horaria única, sesión de DB, excepciones |
| `src/domain/`        | Modelos Pydantic y reglas puras (por ejemplo, `installments.py`)        |
| `src/repositories/`  | Modelos ORM y acceso a datos con SQLAlchemy 2.0                         |
| `src/services/`      | Casos de uso: única puerta de entrada a las reglas                      |
| `src/api/`           | FastAPI: adaptador HTTP, sin reglas de negocio                          |
| `src/app/`           | Streamlit: cliente de la API, sin reglas de negocio                     |
| `migrations/`        | Migraciones versionadas de Alembic                                      |
| `docker/postgres/`   | Script de inicialización: roles de mínimo privilegio y esquemas         |
| `dbt/`               | Transformaciones (staging → intermediate → marts)                       |
| `docs/`              | Brief, glosario y decisiones                                            |

## Arranque rápido

Requisitos: [uv](https://docs.astral.sh/uv/) y Docker con Compose v2.

```bash
cp .env.example .env              # y cambiar las contraseñas
uv sync                           # crea .venv con Python 3.12 y dependencias exactas (uv.lock)
docker compose up -d --wait       # Postgres 18.7 con healthcheck
uv run alembic upgrade head       # crea el esquema `negocio` y carga categorías y configuración
uv run pytest                     # tests
```

Verificaciones de calidad:

```bash
uv run ruff check . && uv run ruff format --check .
uv run mypy src tests scripts
uv run pytest --cov
```

## Reglas del proyecto

- **Dinero:** `Decimal` en Python y `NUMERIC(14, 2)` en PostgreSQL. `float` está prohibido y se
  rechaza en la validación.
- **Zona horaria única:** `America/Argentina/Buenos_Aires` (contenedor, base, sesiones y código vía
  `core.clock`).
- **Idioma:** identificadores, docstrings y commits en inglés; interfaz y documentación en español.
  Ver [`docs/glosario.md`](docs/glosario.md).
- **Datos reales:** viven en `data/private/`, ignorada por git.

## Licencia

MIT.

