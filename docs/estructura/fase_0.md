# Guía del Día 1: qué se hizo y por qué

La idea es que puedas abrir cada archivo y entender **qué hace**, **por qué existe** y **qué concepto hay detrás**. Está ordenado en el mismo orden en que se construyó.

---

## 0. Mapa general

```
el-chanchito/
├── .python-version          ← qué Python usar (3.12)
├── pyproject.toml           ← dependencias y configuración de herramientas
├── uv.lock                  ← versiones EXACTAS instaladas (lo genera uv)
├── .env.example             ← plantilla de variables/contraseñas (sí va a git)
├── .gitignore               ← qué NO va a git (.env, data/private, cachés)
├── docker-compose.yml       ← levanta PostgreSQL
├── docker/postgres/initdb/  ← script que corre la 1ª vez que arranca la base
├── alembic.ini + migrations/← historial versionado del esquema de la base
├── src/
│   ├── core/                ← infraestructura: config, conexión DB, errores
│   ├── domain/              ← reglas de negocio (cuotas, dinero, meses)
│   ├── repositories/        ← cómo se ven las tablas desde Python (ORM)
│   ├── services/ api/ app/  ← casos de uso, FastAPI, Streamlit
└── tests/                   ← pruebas automáticas
```

**Concepto clave: arquitectura en capas.** Cada carpeta tiene una sola responsabilidad y las dependencias van en una sola dirección:

```mermaid
flowchart LR
    app["app (Streamlit)"] --> api["api (FastAPI)"]
    api --> services
    services --> domain
    services --> repositories
    repositories --> core
    domain --> core
```

`domain` no sabe que existe una base de datos ni una pantalla. Por eso se puede testear sin levantar nada: le das números y te devuelve números.

---

## 1. Entorno de Python: `uv`, `.python-version`, `pyproject.toml`

- [.python-version](<ruta_proyecto>/el-chanchito/.python-version): una sola línea, `3.12`. uv lo lee y usa (o descarga) esa versión. Es el **único lugar** donde se define la versión de Python (así lo pide el brief).
- [pyproject.toml](<ruta_proyecto>/el-chanchito/pyproject.toml): el archivo estándar de un proyecto Python moderno. Tiene varias secciones:

| Sección | Qué hace |
| --- | --- |
| `[project] dependencies` | Librerías que la app necesita para funcionar: SQLAlchemy, psycopg, Alembic, Pydantic, FastAPI, Streamlit, `tzdata` (base de zonas horarias, para Windows y contenedores mínimos). |
| `[dependency-groups] dev` | Herramientas solo para desarrollar: `ruff` (estilo y errores comunes), `mypy` (revisa los tipos), `pytest` (tests). |
| `[build-system]` + `[tool.hatch...]` | Le dice a uv que los paquetes `core`, `domain`, etc. viven dentro de `src/`, y los instala para que `import domain` funcione desde cualquier lado. |
| `[tool.ruff]` | Reglas activadas. Dos interesantes: `DTZ` prohíbe fechas/horas **sin zona horaria** y `S` busca problemas de seguridad. |
| `[tool.mypy] strict = true` | Modo estricto: toda función debe tener tipos declarados. |
| `[tool.pytest...]` | `pythonpath = ["src"]` para encontrar el código; `filterwarnings = ["error"]` hace que una advertencia haga fallar el test (así no se ignoran). |

**`uv sync`** lee el `pyproject.toml`, resuelve versiones, las anota en `uv.lock` y crea la carpeta `.venv/`. Con el `uv.lock`, cualquiera que clone el repo instala **exactamente** las mismas versiones (eso es *reproducibilidad*).

---

## 2. Base de datos en Docker

### [docker-compose.yml](<ruta_proyecto>/el-chanchito/docker-compose.yml)

Define un único servicio, `db`:

- `image: postgres:${POSTGRES_IMAGE_TAG:-18.7-alpine}`: imagen oficial con versión fija. La versión se toma del `.env`. "alpine" es una variante liviana.
- `environment`: le pasa al contenedor usuarios y contraseñas. La sintaxis `${VAR:?mensaje}` significa: "si falta esta variable en el `.env`, frená y mostrá el mensaje". Así no arranca a medias.
- `TZ`, `PGTZ` y `command: -c timezone=...`: la zona horaria de Buenos Aires en tres niveles (sistema operativo del contenedor, cliente y servidor Postgres).
- `ports: "127.0.0.1:5432:5432"`: el `127.0.0.1` hace que la base **solo** sea accesible desde tu compu, no desde la red (pedido de seguridad del brief).
- `volumes`:
  - `pgdata:/var/lib/postgresql` es un **volumen con nombre**: los datos sobreviven aunque borres el contenedor.
  - `./docker/postgres/initdb:/docker-entrypoint-initdb.d` monta los scripts de inicialización. La imagen de Postgres ejecuta lo que haya en esa carpeta **solo la primera vez** (cuando el volumen está vacío).
- `healthcheck`: cada 5 s corre `pg_isready`. Sirve para que `docker compose up --wait` espere hasta que la base esté lista de verdad.

### Script de inicialización: roles de mínimo privilegio

Son dos archivos:
- [01-roles-and-schemas.sh](<ruta_proyecto>/el-chanchito/docker/postgres/initdb/01-roles-and-schemas.sh): toma las contraseñas del entorno y se las pasa a `psql` como variables.
- [01_roles_and_schemas.sql](<ruta_proyecto>/el-chanchito/docker/postgres/initdb/sql/01_roles_and_schemas.sql): el SQL de verdad.

**¿Por qué un `.sh` además del `.sql`?** Un `.sql` puro no puede leer variables de entorno, y las contraseñas no deben quedar escritas en el repo. El `.sh` las inyecta con `--set app_password=...` y en el SQL se usan como `:'app_password'`. psql se encarga de ponerles comillas bien (evita inyección SQL si una contraseña tiene caracteres raros).

**¿Qué crea?** 
- Dos **esquemas**:  negocio (app) y analytics (modelos dbt) 
- Tres **roles**:     

```
[chanchito_migrator]      -- "dueño: crea y modifica tablas"  --> negocio
[chanchito_app]           -- "solo leer y escribir filas"     --> negocio
[chanchito_dbt]           -- "solo lectura"                   --> negocio
[chanchito_dbt]           -- "dueño"                          --> analytics
[postgres (superusuario)] -- "solo mantenimiento"             --> db
```


- **Principio de mínimo privilegio:** si alguien encontrara un bug en la app, el rol `chanchito_app` no puede borrar tablas, solo modificar filas.
- `ALTER DEFAULT PRIVILEGES`: el migrator en el futuro puede darle permisos automáticamente a app y a dbt.
- `CREATE EXTENSION btree_gist`: una extensión que hace falta para la regla de "vigencias que no se superpongan" (ver sección 6).

---

## 3. Secretos: `.env.example`

- [.env.example](<ruta_proyecto>/el-chanchito/.env.example) es una **plantilla** con contraseñas de mentira, y se versiona. Vos la copiás a `.env` y ponés las reales.
- `DATABASE_URL` tiene el formato `postgresql+psycopg://usuario:clave@host:puerto/base`. El `+psycopg` le indica a SQLAlchemy que use el driver psycopg 3.
- Hay dos URLs: una para la app (rol con pocos permisos) y otra para Alembic (rol migrator).

---

## 4. `src/core/`: la infraestructura

### [clock.py](<ruta_proyecto>/el-chanchito/src/core/clock.py): el reloj único
Todo "ahora" o "hoy" del sistema tiene que salir de acá: `now()`, `today()`, `current_month()`.

**¿Por qué?** `datetime.now()` sin zona usa la hora de la máquina. En un contenedor suele ser UTC: a las 22:00 de Buenos Aires ya es el día siguiente en UTC, y un gasto del 31 caería en el mes siguiente. Hay un test que prueba justo esto (`00:30 UTC` del 12 = `21:30` del 11 en Buenos Aires).

### [config.py](<ruta_proyecto>/el-chanchito/src/core/config.py): configuración
Usa `pydantic-settings`: una clase `Settings` cuyos campos se llenan solos desde el `.env`.
- `SecretStr`: si alguien hace `print(settings)`, la contraseña aparece como `**********` y no se filtra en logs.
- Un validador exige que la URL empiece con `postgresql+psycopg://`.
- `@lru_cache` en `get_settings()`: el `.env` se lee una sola vez y después se reutiliza.

### [db.py](<ruta_proyecto>/el-chanchito/src/core/db.py): conexión a la base
- `Base`: la clase madre de todos los modelos ORM. Tiene dos detalles:
  - `schema="negocio"`: todas las tablas van al esquema `negocio`.
  - `NAMING_CONVENTION`: los nombres de las restricciones siguen un patrón (`ck_ingresos_monto_positivo`) en lugar de nombres al azar. Así las migraciones son predecibles.
  - `type_annotation_map = {Decimal: Numeric(14, 2)}`: si un campo es `Decimal`, en la base es `NUMERIC(14,2)` (hasta 12 dígitos enteros y 2 decimales).
- `create_db_engine`: el *engine* administra las conexiones. `pool_pre_ping` comprueba que la conexión siga viva antes de usarla, y `options=-c timezone=...` fuerza la zona horaria en cada sesión.
- `session_scope()`: un **context manager** (se usa con `with`). Si todo sale bien hace `commit` y si hay un error hace `rollback`, así nunca queda una transacción a medias.

### [exceptions.py](<ruta_proyecto>/el-chanchito/src/core/exceptions.py): errores propios
Es una jerarquía: `ElChanchitoError` → `DomainError` → `InvalidInstallmentPlanError`. Después la API puede decir: "si es un `DomainError`, respondé 400 con el mensaje; si es otra cosa, es un bug (500)".

---

## 5. `src/domain/`: las reglas puras

### [money.py](<ruta_proyecto>/el-chanchito/src/domain/money.py): dinero
**¿Por qué no `float`?** Lo que sucede en Python:
```python
>>> 0.1 + 0.2
0.30000000000000004
>>> from decimal import Decimal
>>> Decimal("0.1") + Decimal("0.2")
Decimal('0.3')
```
`float` guarda los números en binario y no puede representar exactamente 0,10. En dinero eso acumula errores de centavos.

- `Money`: un tipo "anotado". Es un `Decimal` con reglas extra: rechaza `float`, admite como máximo 2 decimales y 14 dígitos (igual que la columna de la base) y no acepta `NaN` ni infinito.
- `to_cents` / `from_cents`: pasan de `Decimal("12.34")` a `1234` (entero) y al revés. Los enteros nunca tienen errores de redondeo.
- `round_to_cents`: redondeo comercial (`ROUND_HALF_UP`, el 5 sube), explícito.

### [months.py](<ruta_proyecto>/el-chanchito/src/domain/months.py): aritmética de meses
Un "mes" se representa como el **día 1** de ese mes (`date(2026, 11, 1)`). El truco de `add_months` es convertir el mes en un número corrido:

```
noviembre 2026 → 2026*12 + 10 = 24322
+ 3 meses      → 24325
divmod(24325, 12) = (2027, 1) → enero es el índice 0+1 → febrero 2027
```
Con esto el cambio de año sale solo, sin `if mes == 12`.

### [enums.py](<ruta_proyecto>/el-chanchito/src/domain/enums.py): vocabularios cerrados
`IncomeType.SALARY = "sueldo"`: el nombre está en inglés (es código) y el valor en español (se guarda en la base y se muestra al usuario). También están las 10 categorías del brief.

### [installments.py](<ruta_proyecto>/el-chanchito/src/domain/installments.py): el motor de cuotas

**Entrada: `InstallmentPlan`** (modelo Pydantic). Valida todo al crearse:
- `total_amount > 0`, entre 1 y 120 cuotas (`strict=True`: no acepta `"3"` ni `3.0`, solo `3`).
- `first_installment_month`: si le pasás el 15/11 lo normaliza al 1/11.
- `frozen=True`: una vez creado no se puede modificar (inmutable, más seguro).

**Tres modos de precio** (en este orden de prioridad):

| Modo | Cuándo | Total financiado |
| --- | --- | --- |
| Monto real por cuota | Cargaste `actual_installment_amount` (lo que dice el resumen) | `monto_cuota × cantidad` |
| Recargo porcentual | `interest_rate_pct > 0` | `total × (1 + tasa/100)`, redondeado |
| Sin interés | Por defecto | `total` |

El recargo es **total**, no mensual, como dice el brief: 20 % sobre \$100.000 = \$120.000 en total.

**El algoritmo de redondeo** (`split_amount`), con \$100 en 3 cuotas:
```
1. Paso a centavos:            10000
2. divmod(10000, 3)          → base = 3333, resto = 1
3. Las primeras "resto" cuotas llevan +1 centavo:
   cuota 1: 3334 → $33,34
   cuota 2: 3333 → $33,33
   cuota 3: 3333 → $33,33
   suma = 10000 = $100,00 exacto ✔
```
Garantías: la suma da **exactamente** el total y las cuotas difieren como mucho en 1 centavo. Si en cambio redondeáramos cada cuota (33,33 × 3) perderíamos 1 centavo.

**Funciones de consulta:**
- `build_schedule(plan)`: la lista de cuotas con número, mes y monto.
- `installment_for_month(plan, mes)`: qué cuota cae en ese mes ("3/6") o `None` si todavía no empezó o ya terminó. Esto reemplaza la actualización manual del número de cuota en el Excel.
- `progress_at(plan, mes)`: cuántas cuotas se facturaron, cuántas faltan y cuánto dinero queda comprometido.

Todas son **funciones puras**: el mes se pasa como parámetro, no se lee el reloj adentro. Por eso los tests dan siempre el mismo resultado, se corran hoy o dentro de un año.

---

## 6. `src/repositories/models.py`: las tablas vistas desde Python

[models.py](<ruta_proyecto>/el-chanchito/src/repositories/models.py) usa el **ORM** de SQLAlchemy 2.0: cada clase es una tabla y cada atributo es una columna.

```python
amount: Mapped[Decimal] = mapped_column("monto")
#  ↑ nombre en Python (inglés)      ↑ nombre real en la base
```
`Mapped[Decimal]` le dice el tipo a mypy y, por el mapa de `Base`, la columna queda como `NUMERIC(14,2)`. `Mapped[date | None]` significa que la columna admite NULL.

**Restricciones (`CheckConstraint`)**: la base misma se niega a guardar datos inválidos, aunque alguien saltee Python. Por ejemplo `monto > 0` o `tipo IN ('sueldo','bono','otro')`.

**La regla de gastos fijos (`ExcludeConstraint`)**: "un mismo concepto no puede tener dos montos vigentes el mismo día".
```
Alquiler  $300.000  vigente 2026-01-01 → 2026-06-30
Alquiler  $350.000  vigente 2026-06-15 → NULL      se superponen del 15 al 30 de junio
```
`daterange(vigente_desde, vigente_hasta, '[]')` arma un rango de fechas (`NULL` = sin fin) y `&&` significa "se superpone". Para combinarlo con la igualdad de texto hace falta `btree_gist`.

---

## 7. Alembic: el historial de la base

**Concepto:** una migración es como un commit de git, pero para la estructura de la base. Cada archivo tiene `upgrade()` (aplicar) y `downgrade()` (deshacer), y Alembic anota en la tabla `negocio.alembic_version` cuál fue la última que aplicó.

- [alembic.ini](<ruta_proyecto>/el-chanchito/alembic.ini): dónde están las migraciones y el formato de los nombres de archivo. **No** tiene la contraseña.
- [env.py](<ruta_proyecto>/el-chanchito/migrations/env.py): lee la URL del migrator desde `Settings`, importa los modelos (para poder comparar el código con la base) y solo administra el esquema `negocio` (`analytics` es de dbt). Tiene dos modos:
  - *online*: se conecta y aplica.
  - *offline* (`--sql`): imprime el SQL sin conectarse, útil para revisarlo.
- [20261112_0001_initial_schema.py](<ruta_proyecto>/el-chanchito/migrations/versions/20261112_0001_initial_schema.py): crea las 7 tablas, sus índices y restricciones, y carga los datos iniciales con `op.bulk_insert` (las 10 categorías, más `cotizacion_referencia = mep` y `moneda_base = ARS` en `configuracion`).

**¿Por qué la migración repite valores en vez de importarlos del código?** Porque una migración es una **foto congelada**. Si mañana cambiás el enum en Python, la migración 0001 tiene que seguir creando exactamente lo mismo que creó hoy.

---

## 8. Tests

| Archivo | Qué prueba |
| --- | --- |
| `tests/domain/installments/test_validation.py` | Reglas de entrada de `InstallmentPlan` (rechazo de `float`, `datetime`, montos negativos, rangos). |
| `tests/domain/installments/test_calculations.py` | Los 3 modos de precio (sin interés, recargo, monto real), invariante de redondeo y `split_amount`. |
| `tests/domain/installments/test_schedule.py` | Numeración, cambio de año, cuota facturada en un mes y snapshot de progreso. |
| `tests/domain/installments/helpers.py` | Helpers compartidos (`make_plan`, `amounts`, `months`). |
| `tests/domain/test_money_and_months.py` | Centavos, redondeo y suma/resta de meses. |
| `tests/core/test_clock.py` | Zona horaria y el caso de las 00:30 UTC. |
| `tests/repositories/test_models_metadata.py` | Que no exista ninguna columna `float` y que todos los montos sean `NUMERIC(14,2)`. |

Conceptos que vas a ver:
- **Preparar / ejecutar / verificar**: cada test arma datos, llama a la función y comprueba el resultado.
- `@pytest.mark.parametrize`: corre el mismo test con muchos valores. En `TestRoundingInvariant` se generan solo combinaciones factibles (`FEASIBLE`) cruzadas con 5 tasas para verificar que la suma da exacto.
- `pytest.raises(ValidationError, match=...)`: verifica que algo **falle** y con qué mensaje.
- `make_plan(**overrides)`: un helper que arma un plan por defecto y te deja cambiar solo lo que importa en cada test.

Ver todos los comandos útiles en [`pytest_comandos.md`](pytest_comandos.md).

---

## 9. Estado actualizado (cierre Día 1)

> [!TIP]
> **Todo en verde.** Ver el detalle completo de los ajustes en [`fase_1_esquema_y_tests.md`](fase_1_esquema_y_tests.md):
> - **PostgreSQL 18.7** corriendo en Docker con esquema `negocio`, migración `0001` aplicada y `alembic check` sin diferencias.
> - **`scripts/check_db.py`**: conexión verificada como `chanchito_app` (sin superusuario ni DDL).
> - **Calidad**: `ruff check`, `ruff format --check`, `mypy` y `pytest` (451 tests) pasando en verde.

---

## 10. Decisiones que tomé por mi cuenta (validalas)

| Decisión | Alternativa |
| --- | --- |
| Tabla `categorias` con clave foránea | Texto libre validado solo por dbt |
| Rol extra `chanchito_migrator` | Correr migraciones con el superusuario |
| Si cargás el monto real por cuota, gana sobre la tasa | Exigir que coincidan |
| El centavo sobrante va a las **primeras** cuotas | A la última, o todo a la primera |
| Máximo de 120 cuotas | Otro límite |
| Tipos de inversión: `compra_usd`, `venta_usd`, `otro` | La lista que vos definas |
| Atributo Python `occurred_on` para la columna `fecha` | `date` choca con el tipo `date` de Python |
