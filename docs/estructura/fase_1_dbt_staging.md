# Fase 1 · Paso 7: Introducción a dbt, seeds y capa `staging`

Guía práctica de lo construido en la rama `feat/dbt-staging`: configuración reproducible de
**dbt-postgres** usando el rol de mínimo privilegio `chanchito_dbt`, carga de **seeds** con tipos
exactos (`NUMERIC(14,2)`), declaración de **sources** y los **6 modelos `staging`** con sus
67 tests automáticos.

---

## 1. Qué es dbt y cómo encaja en `el-chanchito`

- Tu aplicación FastAPI escribe en el esquema operativo **`negocio`**.
- **dbt** se conecta con el rol **`chanchito_dbt`** (que tiene **solo lectura** en `negocio` y es
  **dueño** de `analytics`) y ejecuta consultas `SELECT` versionadas en git para crear vistas y
  tablas limpias en **`analytics`**.
- Nunca escribís `CREATE TABLE` ni `DROP VIEW`: dbt se encarga de materializar cada archivo `.sql`
  y de respetar automáticamente el orden de dependencias (**DAG**) que construye a partir de
  `{{ source(...) }}` y `{{ ref(...) }}`.

---

## 2. Anatomía de la carpeta `dbt/`

```
dbt/
├── dbt_project.yml                      ← nombre del proyecto, materializaciones y tipos de seeds
├── profiles.yml                         ← conexión a Postgres leyendo TODO del .env (cero secretos)
├── seeds/
│   ├── categorias_esperadas.csv         ← las 10 categorías oficiales del brief
│   ├── historico_mensual_ejemplo.csv    ← 6 meses de totales sintéticos (NUMERIC(14,2))
│   └── _seeds.yml                       ← descripción y tests de los seeds
└── models/
    └── staging/
        ├── _sources.yml                 ← declara las 6 tablas de negocio.* (origen)
        ├── _stg_models.yml              ← documentación y tests (not_null, unique, accepted_values, relationships)
        ├── stg_categorias.sql           ← vista 1:1 de negocio.categorias
        ├── stg_ingresos.sql             ← agrega `mes` y limpia espacios de CHAR(3) en `moneda`
        ├── stg_gastos_fijos.sql         ← agrega bandera `sin_fecha_fin`
        ├── stg_gastos_variables.sql     ← agrega `mes` y convierte concepto vacío en NULL
        ├── stg_compras_cuotas.sql       ← tipado explícito listo para Paso 8
        └── stg_inversiones.sql          ← agrega `mes` y tipado explícito
```

> Las carpetas generadas automáticamente (`dbt/target/`, `dbt/logs/`, `dbt/dbt_packages/`) ya
> están ignoradas en `.gitignore`: nunca se versionan.

---

## 3. Reglas y buenas prácticas que aplicamos acá

1. **Cero contraseñas en `dbt/profiles.yml`:**
   - Usa `{{ env_var('DBT_DB_USER') }}` y `{{ env_var('DBT_DB_PASSWORD') }}`.
   - Así el archivo **sí se versiona** y cualquiera que clone el repo corre dbt sin configurar
     archivos sueltos fuera del proyecto.
2. **Tipos explícitos en seeds (`+column_types`):**
   - Por defecto, dbt inferiría `gasto_total` como `double precision` (`float`). Al fijar
     `gasto_total: numeric(14,2)` en `dbt_project.yml`, mantenemos nuestra regla de **cero float**
     también en la capa analítica.
3. **Qué hace (y qué NO hace) `staging`:**
   - **Sí hace:** renombrar claves primarias (`id` → `ingreso_id`), tipar explícitamente
     (`::numeric(14,2)`, `::date`), recortar espacios (`trim(moneda)` quita el relleno de
     `CHAR(3)`), derivar columnas simples como `mes = date_trunc('month', fecha)::date`.
   - **No hace:** joins pesados ni agregaciones. Eso vive en `intermediate` (Paso 8) y `marts`
     (Paso 9).
4. **Tests automáticos de calidad (`data_tests`):**
   - `not_null` y `unique` en todas las claves primarias.
   - `accepted_values` en `tipo` (`sueldo`/`bono`/`otro`) y `moneda` (`ARS`/`USD`).
   - `relationships` en `categoria_id` → `stg_categorias.categoria_id` y en
     `categorias_esperadas.nombre` → `stg_categorias.categoria_nombre` (asegura que tu base tenga
     las 10 categorías oficiales).

---

## 4. Comandos esenciales de dbt

Como dbt lee variables del entorno del shell (y no del `.env` solo), usamos **`uv run --env-file .env`**:

```bash
# 1. Verificar conexión con Postgres como chanchito_dbt y validar configuración
uv run --env-file .env dbt debug --project-dir dbt --profiles-dir dbt

# 2. Comando principal: carga seeds, construye vistas/tablas y corre TODOS los tests en orden
uv run --env-file .env dbt build --project-dir dbt --profiles-dir dbt

# 3. Correr solo un modelo puntual (ej. stg_ingresos) y sus tests
uv run --env-file .env dbt build --select stg_ingresos --project-dir dbt --profiles-dir dbt

# 4. Listar todos los nodos (sources, seeds, modelos y tests) que reconoce dbt
uv run --env-file .env dbt ls --project-dir dbt --profiles-dir dbt
```

> En Adminer (`http://localhost:8040`) podés entrar con el usuario **`chanchito_dbt`** (esquema
> **`analytics`**) y explorar las 6 vistas `stg_*` y los 2 seeds que acaba de crear dbt.

---

## 5. Extra incluido en esta rama

- En [src/app/views/inicio.py](../../src/app/views/inicio.py): el cuadro **Cuotas facturadas este
  mes** ahora arranca **desplegado por defecto** (`expanded=True`).
