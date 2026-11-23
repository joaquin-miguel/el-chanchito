# Fase 1 · Paso 2: Esquema `negocio`, Alembic y tests en verde

Guía de todo lo que se ajustó y verificó en la rama `fix/esquema-y-tests` para cerrar el Día 1
con la base migrada y todas las herramientas de calidad pasando.

---

## 1. Unificación del esquema operativo: `negocio`

Antes teníamos tres nombres distintos repartidos por el repo (`app`, `chanchito` y `negocio`).
Lo unificamos en **`negocio`** en una sola constante (`OPERATIONAL_SCHEMA` en `src/core/db.py`) y
en los lugares que la reflejan:

| Archivo | Qué se alineó |
| --- | --- |
| `src/core/db.py` | `OPERATIONAL_SCHEMA = "negocio"` + parámetro opcional `search_path` en `create_db_engine()` |
| `migrations/env.py` | Usa `OPERATIONAL_SCHEMA` y se conecta con `search_path="public"` |
| `migrations/versions/20261112_0001_initial_schema.py` | `SCHEMA = "negocio"` |
| `docker/postgres/initdb/sql/01_roles_and_schemas.sql` | Esquema `negocio`, permisos y `search_path` de cada rol |
| `scripts/check_db.py` | Prueba DDL contra `negocio.ddl_probe` |
| `tests/repositories/test_models_metadata.py` | Verifica las 7 tablas en `negocio.*` |
| `.env.example` | Actualizado a `18.7-alpine`, `POSTGRES_DB=chanchito`, `POSTGRES_HOST=localhost` y URLs compuestas con `${VAR}` |

### Por qué `migrations/env.py` usa `search_path="public"`

Detalle interesante de PostgreSQL + Alembic que descubrimos al correr `uv run alembic check`:

1. El rol `chanchito_migrator` tiene `search_path = negocio, public`.
2. Cuando Alembic inspecciona la base, al primer esquema del `search_path` lo trata como "esquema
   por defecto" y lo devuelve como **`None`** en vez de `"negocio"`.
3. En cambio, nuestros modelos ORM en Python declaran `schema="negocio"` de forma explícita.
4. Resultado: `alembic check` comparaba `None` contra `"negocio"` y creía que había que borrar y
   recrear todas las tablas.

**Solución:** solo durante las corridas de Alembic, conectamos con `search_path="public"`. Así
Alembic ve el esquema por su nombre real (`"negocio"`) y `uv run alembic check` confirma
`No new upgrade operations detected.` (el ORM y la base coinciden 100%).

### Comandos de verificación de la base

```bash
uv run alembic upgrade head        # aplica las migraciones pendientes
uv run alembic check               # verifica que los modelos ORM coincidan con la base
uv run python scripts/check_db.py  # confirma permisos mínimos de chanchito_app
```

---

## 2. Validación en Pydantic: `ValueError` vs `TypeError`

En `src/domain/money.py` (`reject_float`) y `src/domain/installments.py` (`_reject_datetime`)
habíamos lanzado `TypeError` cuando llegaba un `float` o un `datetime`.

**Por qué era un bug:** Pydantic v2 convierte en `ValidationError` solamente los `ValueError` y
`AssertionError`. Un `TypeError` se escapa sin envolver:
- En FastAPI, un `ValidationError` produce un **422 Unprocessable Entity** con el detalle del campo
  inválido.
- Un `TypeError` suelto habría provocado un **500 Internal Server Error** (como si el servidor se
  hubiera roto).

**Arreglo:** cambiamos `raise TypeError(...)` por `raise ValueError(...)` en ambos validadores, y
actualizamos `test_validation.py` y `test_money_and_months.py` para esperar `ValidationError` (a
través de Pydantic) y `ValueError` (al llamar a `reject_float` directo).

---

## 3. Reorganización de tests del motor de cuotas

El archivo monolítico `tests/domain/test_installments.py` (507 líneas) se reemplazó por una carpeta
temática:

```
tests/domain/installments/
├── __init__.py
├── helpers.py            ← make_plan(), amounts(), months()
├── test_validation.py    ← validaciones de entrada
├── test_calculations.py  ← sin interés, recargo, monto real, redondeo y split_amount
└── test_schedule.py      ← meses, cambio de año, cuota del mes y progreso
```

Ajustes clave que hicimos para dejar la suite limpia:
- **Se borró el duplicado** `tests/domain/test_installments.py` (antes corría todo dos veces).
- **Se borró `configtest.py`** (estaba vacío y además pytest solo reconoce el nombre `conftest.py`).
- **Combinaciones válidas en `test_calculations.py`:** en vez de probar `$1,00` en `120` cuotas y
  omitir 20 casos con `pytest.skip`, ahora `FEASIBLE` genera solo combinaciones con al menos 1
  centavo por cuota. Los casos imposibles ya están probados en `test_validation.py`.
- **`pyproject.toml`:** se agregó `"tests"` a `known-first-party` de Ruff para que ordene los
  imports de `tests.domain.installments.helpers` como propios.

---

## 4. Limpieza de `mypy`, `ruff` y git

- **`src/core/config.py`:** se quitó `# type: ignore[call-arg]`, porque el plugin `pydantic.mypy`
  ya entiende que `BaseSettings()` carga sus valores desde el entorno y marcaba ese comentario como
  sobrante.
- **`uv run ruff format .`:** formateó todo el código para que `ruff format --check .` pase limpio.
- **`LICENSE`:** se creó la licencia MIT a nombre de Joaquín Miguel (2026).
- **Docs privados fuera de git:** agregar una ruta a `.gitignore` **no** deja de seguir archivos
  que ya estaban en un commit anterior. Para sacarlos del índice de git **sin borrarlos de tu
  compu** se usa:

```bash
git rm --cached docs/uso_prompt.md
```

`docs/estructura/` sí queda versionado para conservar todas las guías del proyecto.

---

## 5. Verificación completa en verde

```bash
uv run ruff check .                 # All checks passed!
uv run ruff format --check .        # 35 files already formatted
uv run mypy src tests scripts       # Success: no issues found in 28 source files
uv run pytest                       # 451 passed (0 failed, 0 skipped)
uv run alembic check                # No new upgrade operations detected.
uv run python scripts/check_db.py   # Resultado: OK
```
