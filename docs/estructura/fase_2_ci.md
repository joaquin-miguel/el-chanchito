# Fase 2 · Calidad e Integración Continua (`pre-commit` + GitHub Actions)

Guía de lo implementado en el **Paso 14** (`chore/ci-and-quality`): hooks automáticos locales antes
de cada commit, pipeline de integración continua en GitHub Actions contra un PostgreSQL 18.7
limpio, badge de estado en el `README` y centralización de helpers UI en `src/app/components.py`.

---

## 1. Qué archivos se agregaron o actualizaron

| Archivo | Qué hace |
| --- | --- |
| `src/app/components.py` | Centraliza `get_api_client()`, `render_kpi_card()`, `as_date()` y `as_optional_date()` reutilizados por todas las vistas de Streamlit |
| `.pre-commit-config.yaml` | Hooks rápidos (< 1 s) que corren en `git commit`: espacios sobrantes, YAML/TOML válidos, conflictos de merge, archivos grandes (> 500 KB), detección de claves privadas y `ruff` (versión fijada en `uv.lock`) |
| `pyproject.toml` + `uv.lock` | Suma `pre-commit>=4.0` al grupo `dev` |
| `.github/workflows/ci.yml` | Workflow de GitHub Actions con 2 jobs en paralelo en cada `push` a `main` y en cada Pull Request |
| `README.md` | Agrega badge de estado de CI y actualiza arquitectura/estado a **Fase 2 completa** |

---

## 2. Cómo funciona el pipeline de GitHub Actions (`ci.yml`)

Cada vez que subís cambios a un PR o mergeás a `main`, GitHub ejecuta **gratis** dos jobs en
paralelo sobre `ubuntu-latest` con `permissions: contents: read` (mínimo privilegio):

### Job 1 · `quality` (sin base de datos, ~20 s)
1. Instala Python 3.12 + `uv sync --locked` (usa exactamente `uv.lock`).
2. `uv run ruff format --check .`
3. `uv run ruff check .`
4. `uv run mypy src tests scripts`

### Job 2 · `test-and-dbt` (PostgreSQL 18.7 vacío)
1. Levanta un servicio `postgres:18.7-alpine` con healthcheck y zona horaria
   `America/Argentina/Buenos_Aires`.
2. Ejecuta **exactamente el mismo SQL de bootstrap** de Docker
   (`docker/postgres/initdb/sql/01_roles_and_schemas.sql`) con credenciales dummy exclusivas de CI,
   creando `chanchito_migrator`, `chanchito_app` y `chanchito_dbt`.
3. Corre `uv run alembic upgrade head` y `uv run alembic check` desde cero (garantiza que las
   migraciones `0001 → 0002 → 0003` aplican sin errores y sin deriva contra el ORM).
4. Corre `uv run dbt build --project-dir dbt --profiles-dir dbt` (construye seeds + `staging` +
   `intermediate` + `marts` y pasa los 132 tests de dbt).
5. Corre `uv run pytest --cov` (todos los tests Python contra ese Postgres + marts recién creados).
6. Ejecuta un smoke test de Streamlit (`AppTest`) verificando 0 excepciones al arrancar la app.

---

## 3. Cómo activar `pre-commit` en tu compu (una sola vez)

```bash
# Instalar el hook en .git/hooks/pre-commit (una sola vez por clon)
uv run pre-commit install
```

A partir de ese momento, cada `git commit` corre automáticamente los chequeos rápidos. Si algún
hook falla (por ejemplo, formato de `ruff`), corregís y volvés a hacer `git add` + `git commit`.

Comandos útiles:

```bash
# Correr todos los hooks manualmente sobre todo el repo
uv run pre-commit run --all-files

# Desactivar temporalmente (solo para emergencias, no recomendado)
git commit --no-verify -m "..."
```

---

## 4. Cómo ver los resultados en GitHub

- En cualquier Pull Request vas a ver la sección **Checks** al final con dos tildes verdes:
  - `CI / Lint & Typecheck (ruff + mypy)`
  - `CI / Migrations, dbt build & pytest (PostgreSQL 18.7)`
- También podés disparar una corrida manual en la pestaña **Actions → CI → Run workflow**.
- El badge verde arriba de `README.md` refleja automáticamente el estado del último run en `main`.
