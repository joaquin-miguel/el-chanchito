# Brief de Arquitectura: el-chanchito (v2)

> Documento base para el nuevo repositorio `el-chanchito`.

## 1. Objetivo y visión del producto

**el-chanchito** es un gestor de finanzas personales open-source, self-hosted y de **uso individual por instancia** (sin base de datos compartida ni multiusuario). Reemplaza la planilla de Excel por una aplicación web moderna (instalable como PWA en celular y escritorio), una API desacoplada y un bot de Telegram para carga diaria al vuelo.

### Principios rectores de esta nueva versión
1. **Un solo dueño por instancia:** cada usuario despliega su propia instancia (en su PC con Docker o en la nube con su `.env`) y mantiene el 100% del control sobre sus datos financieros.
2. **Modularidad real (Monolito Modular):** organizado por módulos de negocio autocontenidos (no por capas técnicas dispersas), para poder sumar funcionalidades futuras (viajes, presupuestos, metas, inflación) sin acoplar ni ensuciar el resto del sistema.
3. **Aprendizaje y criterio técnico:** el código se construye en tickets chicos y verticales (*Vertical Slices*), entendiendo qué hace cada línea, siguiendo prácticas reales de equipos de ingeniería.
4. **Preparado para crecer hacia móvil nativo:** la API REST versionada (`/api/v1`) y su esquema de autenticación permiten conectar en el futuro una app móvil nativa (ej. React Native / Expo) sin reescribir el backend.

---

## 2. Arquitectura general

```mermaid
flowchart LR
    Web["Web / PWA (React + TS)"] -->|"HTTPS + Cookie HttpOnly / JWT"| API["API FastAPI (Monolito Modular)"]
    Mobile["App Móvil futura (Expo)"] -.->|"HTTPS + Bearer JWT"| API
    TG["Bot de Telegram (Webhook / Polling)"] -->|"Secret Header + chat_id"| API
    API -->|"DML mínimo privilegio"| PG[("PostgreSQL 18.7 (Docker local o Nube)")]
    API -->|"Caché TTL + fallback DB"| DolarAPI["DolarAPI"]
```

### Regla fundamental de desacoplamiento
- **Ningún cliente habla directo con PostgreSQL.** Toda escritura, validación y cálculo pasa por la capa de servicios de los módulos detrás de FastAPI.
- **Un único motor de base de datos (PostgreSQL):** funciona idéntico en local (Docker Compose) o en la nube (Neon, Supabase, RDS o VPS) cambiando únicamente las variables del `.env`.

---

## 3. Stack tecnológico

| Capa | Tecnología | Justificación |
| --- | --- | --- |
| **Base de datos** | **PostgreSQL 18 (18.7)** | Precisión exacta (`NUMERIC(14, 2)`), `EXCLUDE USING gist` para vigencias sin solapamiento, vistas SQL nativas y roles de mínimo privilegio. |
| **Backend / API** | **Python 3.15+ (`uv`) · FastAPI · Pydantic v2 · SQLAlchemy 2.0 (síncrono + `psycopg` 3) · Alembic** | Tipo `Decimal` nativo, contrato OpenAPI automático, migraciones versionadas y excelente rendimiento. |
| **Analítica** | **Vistas y consultas SQL en PostgreSQL** (dentro del módulo `analytics`, sin `dbt`) | Resultados en tiempo real tras cada carga, cero procesos batch externos y arquitectura más simple de operar. |
| **Frontend (Web + PWA)** | **React + TypeScript + Vite · Tailwind CSS · shadcn/ui · TanStack Query · Recharts/ECharts** | Interfaz moderna, rápida y responsive, instalable como PWA en celular y escritorio. |
| **Contrato API ↔ UI** | **OpenAPI → TypeScript (`openapi-typescript` / `orval`)** | Genera tipos y cliente HTTP automáticamente desde FastAPI; evita desincronizaciones silenciosas. |
| **Bot de Telegram** | **Módulo cliente interno** (webhook 24/7 en nube o long-polling en local) | Carga rápida de gastos desde el celular y consulta de `/saldo`, restringido a un único `chat_id`. |
| **Infraestructura** | **Docker + Docker Compose + Nginx** | Levanta `db`, `api` y `web` con un solo comando en local, o se despliega por piezas en la nube. |
| **Calidad** | **Backend:** `ruff`, `mypy --strict`, `pytest` · **Frontend:** `tsc --noEmit`, `eslint` · **CI:** GitHub Actions | Red de seguridad automática en cada Pull Request. |

---

## 4. Estructura del repositorio (Monolito Modular)

Tanto el backend como el frontend se estructuran **por módulo de negocio** (en espejo), evitando archivos monolíticos globales:

```text
el-chanchito/
├── backend/
│   ├── pyproject.toml
│   ├── uv.lock
│   ├── alembic.ini
│   ├── migrations/                  # Migraciones versionadas de Alembic
│   ├── scripts/                     # bootstrap_pg.sql, check_db.py, create_owner.py, init_local_db.sh
│   ├── src/
│   │   ├── main.py                  # Bootstrap FastAPI (CORS, error handlers, /health, monta api/v1)
│   │   ├── api/                     # Ensambladores de rutas versionadas (sin lógica de negocio)
│   │   │   └── v1.py                # Registra routers públicos y protegidos bajo /api/v1
│   │   ├── core/                    # Infraestructura compartida (sin lógica de negocio)
│   │   │   ├── config.py            # Settings desde .env (pydantic-settings)
│   │   │   ├── db.py                # Engine, SessionLocal, Base ORM
│   │   │   ├── clock.py             # Zona horaria única (America/Argentina/Buenos_Aires)
│   │   │   ├── money.py             # Helpers exactos con Decimal (cero float)
│   │   │   ├── months.py            # Aritmética de meses (primer día de mes, offsets)
│   │   │   ├── errors.py            # Excepciones base de dominio y handlers HTTP
│   │   │   └── security.py          # Argon2id, JWT access/refresh, rate limit
│   │   └── modules/                 # Módulos de negocio autocontenidos
│   │       ├── auth/                # Login dueño único, refresh rotation, logout, /me
│   │       ├── budgets/             # Tope global mensual, presupuestos por categoría y proyección
│   │       ├── categories/          # Categorías base (máx. 10 iniciales)
│   │       ├── payment_methods/     # Tarjetas y medios de pago + resúmenes y proyecciones
│   │       ├── movements/           # Ingresos y gastos variables
│   │       ├── fixed_expenses/      # Gastos fijos con vigencias (SCD2)
│   │       ├── installments/        # Compras en cuotas + motor puro de cronograma
│   │       ├── rates/               # Cotizaciones + cliente DolarAPI + caché + fallback
│   │       ├── settings/            # Preferencias del usuario en DB (ej. dólar de referencia)
│   │       ├── analytics/           # Resumen mensual en vivo + consultas/vistas SQL
│   │       ├── history/             # Histórico de totales mensuales importados de Excel
│   │       ├── trips/               # Planificador de viajes multimoneda (aislado)
│   │       └── telegram/            # Parser puro + webhook/polling (consume servicios internos)
│   └── tests/                       # Suite mínima quirúrgica (espejo de módulos críticos)
├── frontend/
│   ├── package.json
│   └── src/
│       ├── app/                     # Router, providers (TanStack Query, Auth), layout y páginas compositoras (CardsAndFixedPage)
│       ├── shared/                  # Cliente API generado de OpenAPI, componentes UI, formateo ARS/USD
│       └── features/                # Espejo modular del backend
│           ├── auth/
│           ├── dashboard/           # Resumen en vivo del mes + carga rápida
│           ├── movements/
│           ├── fixed-expenses/      # Panel embebible de gastos fijos con historial SCD2 (compuesto en /cards)
│           ├── installments/        # Panel embebible de cuotas (compuesto en /cards)
│           ├── payment-methods/     # Panel embebible de tarjetas/medios de pago (resúmenes, proyección y selectores)
│           ├── rates/
│           ├── analytics/
│           ├── trips/
│           └── settings/
├── docker-compose.yml
├── .env.example
└── docs/
    ├── architecture.md              # Este documento
    ├── prompt-guide.md              # Guía de trabajo y prompts por tickets
    └── operacion.md                 # Despliegue local/nube, mínimo privilegio y backups
```

### Anatomía estándar de cada módulo en `backend/src/modules/<nombre>/`
Cada módulo contiene únicamente los archivos que necesita (sin crear archivos vacíos por obligación):
- `models.py`: tablas SQLAlchemy propias del módulo.
- `schemas.py`: modelos Pydantic de entrada/salida (API contract).
- `domain.py`: *(opcional)* reglas puras sin DB ni HTTP (ej. cálculo de cuotas en `installments/`, plan de ahorro en `trips/`).
- `repository.py`: consultas SQLAlchemy del módulo.
- `service.py`: casos de uso y reglas de negocio (única puerta de entrada al módulo).
- `router.py`: adaptador HTTP FastAPI delgado (solo valida, delega al `service` y devuelve `schema`).

> [!IMPORTANT]
> **Regla de oro de modularidad:** un módulo **nunca** importa el `repository.py` ni modifica directamente los `models.py` de otro módulo. Si necesita datos o acciones de otro módulo, llama únicamente a su `service.py` (o a funciones de lectura públicas bien definidas).

---

## 5. Modelo de datos y reglas de negocio

Todas las tablas viven en el esquema `negocio` de PostgreSQL. Toda clave primaria lleva referencia explícita a su entidad en singular (`id_<entidad>`, p. ej. `id_owner_account`, `id_refresh_session`, `id_categoria`) y las claves foráneas usan `<entidad>_id`. Montos en `NUMERIC(14, 2)` (nunca `FLOAT`), tasas/cotizaciones en `NUMERIC(12, 4)` y porcentajes en `NUMERIC(7, 4)`. Zona horaria única: `America/Argentina/Buenos_Aires`.

| Tabla | Módulo | Columnas clave y reglas de negocio |
| --- | --- | --- |
| `owner_account` / `refresh_sessions` | `auth` | `owner_account`: `id_owner_account` (`SMALLINT PK DEFAULT 1`, `CHECK (id_owner_account = 1)` para garantizar dueño único en DB), `username` único (3–64), `password_hash` Argon2id (`argon2-cffi`, contraseña mín. 8 caracteres), `created_at`/`updated_at`. `refresh_sessions`: `id_refresh_session` (`UUID PK`), `owner_account_id` FK, `token_hash` único (SHA-256 de 64 caracteres; nunca en claro), `expires_at`, `revoked_at`, `replaced_by_session_id` (cadena de rotación), `user_agent`, `ip_address`, `created_at` e índice parcial sobre sesiones activas. |
| `categorias` | `categories` | `id_categoria` (`INTEGER PK` autoincremental), `nombre` (`VARCHAR(60) NOT NULL`, `CHECK (btrim(nombre) <> '')`, índice único `uq_categorias_nombre_lower` sobre `lower(nombre)` para unicidad case-insensitive preservando mayúsculas en UI), `activa` (`BOOLEAN NOT NULL DEFAULT TRUE` para desactivación lógica sin borrado físico ni ruptura de `FK RESTRICT` históricos; se impide desactivar la última categoría activa). `PATCH /api/v1/categories/{id}` permite renombrar y activar/desactivar; altas nuevas y cambios de categoría validan `ensure_category_active()`, mientras históricos y `analytics` usan `ensure_category_exists()`. Seed inicial de 10 categorías en migración: Vivienda, Servicios, Comida, Transporte, Salud, Salidas y ocio, Suscripciones, Compras, Educación, Otros. |
| `medios_pago` | `payment_methods` | `id_medio_pago` (`INTEGER PK` autoincremental), `nombre` (`VARCHAR(60) NOT NULL`, `CHECK (btrim(nombre) <> '')`, índice único `uq_medios_pago_nombre_lower` sobre `lower(nombre)`), `tipo` (`'credito'` / `'debito'` / `'efectivo'` / `'transferencia'`), `ultimos_digitos` (`VARCHAR(4)` nullable, exactamente 4 dígitos numéricos permitido solo en `credito`/`debito`), `dia_cierre` y `dia_vencimiento` (`SMALLINT` nullables `1–31`, informativos permitidos solo en `credito`), `activo` (`BOOLEAN NOT NULL DEFAULT TRUE` para baja lógica sin romper `FK RESTRICT` históricos). Sin seed en migración (DB personal limpia; medios sintéticos solo en `seed_demo.py`). Expone ABM (`GET/POST/PATCH /api/v1/payment-methods`), `ensure_payment_method_active()` / `ensure_payment_method_exists()` para módulos de egresos, y `GET /summary` + `GET /projection` hidratando metadatos del catálogo sobre agregados puros de `analytics.service`. |
| `ingresos` | `movements` | `id_ingreso` (`INTEGER PK` autoincremental), `fecha` (`DATE`, índice `ix_ingresos_fecha`, por defecto hoy ART), `concepto` (`VARCHAR(120) NOT NULL`, `CHECK (btrim(concepto) <> '')`), `tipo` (`sueldo` / `bono` / `otro`), `monto` (`NUMERIC(14, 2)`, `CHECK (monto > 0)`), `moneda` (`ARS` / `USD`). |
| `gastos_variables` | `movements` | `id_gasto_variable` (`INTEGER PK` autoincremental), `fecha` (`DATE`, índice `ix_gastos_variables_fecha`, hoy ART por defecto), `concepto` (`VARCHAR(120)` nullable, `CHECK (concepto IS NULL OR btrim(concepto) <> '')`), `categoria_id` (`FK RESTRICT` a `categorias.id_categoria`, índice `ix_gastos_variables_categoria_id`), `medio_pago_id` (`INTEGER` nullable, `FK RESTRICT` a `medios_pago.id_medio_pago`, índice `ix_gastos_variables_medio_pago_id`), `monto` (`NUMERIC(14, 2)`, `CHECK (monto > 0)`). Carga mínima diaria: monto + categoría. |
| `gastos_fijos` | `fixed_expenses` | `id_gasto_fijo` (`INTEGER PK` autoincremental), `concepto` (`VARCHAR(120) NOT NULL`, `CHECK (btrim(concepto) <> '')`), `categoria_id` (`FK RESTRICT` a `categorias.id_categoria`, índice `ix_gastos_fijos_categoria_id`), `medio_pago_id` (`INTEGER` nullable, `FK RESTRICT` a `medios_pago.id_medio_pago`, índice `ix_gastos_fijos_medio_pago_id`), `monto` (`NUMERIC(14, 2)`, `CHECK (monto > 0)`), `moneda` (`ARS` / `USD`), `vigente_desde` (`DATE`), `vigente_hasta` (`DATE` nullable, `NULL` = vigente, `CHECK (vigente_hasta IS NULL OR vigente_hasta >= vigente_desde)`, índice `ix_gastos_fijos_vigencia`). **Patrón SCD2:** actualizar el monto (`POST /api/v1/fixed-expenses/{id}/versions`) bloquea la fila vigente (`FOR UPDATE`), la cierra en `vigente_desde - 1 día` y crea la nueva fila atómicamente (heredando `medio_pago_id` salvo override explícito); renombrar `concepto` vía `PATCH` propaga el cambio atómicamente a toda la serie; `EXCLUDE USING gist (lower(concepto) WITH =, daterange(vigente_desde, vigente_hasta, '[]') WITH &&)` (`ex_gastos_fijos_no_overlap`) garantiza cero solapamiento case-insensitive. La consulta mensual usa `DISTINCT ON (lower(concepto))` para evitar doble conteo ante cambios intra-mes. |
| `compras_cuotas` | `installments` | `id_cuota` (`INTEGER PK` autoincremental), `concepto` (`VARCHAR(120) NOT NULL`, `CHECK (btrim(concepto) <> '')`), `categoria_id` (`FK RESTRICT` a `categorias.id_categoria`, índice `ix_compras_cuotas_categoria_id`), `medio_pago_id` (`INTEGER` nullable, `FK RESTRICT` a `medios_pago.id_medio_pago`, índice `ix_compras_cuotas_medio_pago_id`), `monto_total` (`NUMERIC(14, 2)`, `CHECK (monto_total > 0)`), `moneda` (`ARS` / `USD`), `cant_cuotas` (`INTEGER`, `CHECK (cant_cuotas >= 1 AND cant_cuotas <= 120)`), `mes_primera_cuota` (`DATE`, `CHECK (EXTRACT(DAY FROM mes_primera_cuota) = 1)`, índice `ix_compras_cuotas_mes_primera_cuota`), `tasa_interes_pct` (`NUMERIC(7, 4)`, default `0.0000`, `CHECK (tasa_interes_pct >= 0)`), `monto_cuota_real` (`NUMERIC(14, 2)` nullable, `CHECK (monto_cuota_real IS NULL OR monto_cuota_real > 0)`), `fecha_compra` (`DATE` nullable). **El número de cuota, progreso inclusivo del mes consultado, cronograma y calendario futuro se calculan al vuelo en `domain.py`, nunca se persisten.** |
| `configuracion` | `settings` | `id_configuracion` (`INTEGER PK` autoincremental), `clave` (`VARCHAR(60) UNIQUE`, `CHECK (btrim(clave) <> '')`), `valor` (`VARCHAR(120)`, `CHECK (btrim(valor) <> '')`), `updated_at` (`TIMESTAMPTZ`). Claves soportadas: `dolar_referencia` (`mep` por defecto, valores `mep`/`oficial`) y reglas de alerta en Inicio (`regla_fijos_pct = 40`, `regla_variables_pct = 40`, `regla_ahorro_pct = 20`, enteros `0–100` con suma obligatoria exacta de `100%`). Los secretos **nunca** van acá, van en `.env`. |
| `presupuestos` | `budgets` | Tope de gasto mensual global y presupuestos por categoría vigentes (sin historial SCD2). `id_presupuesto` (`INTEGER PK` autoincremental), `alcance` (`'global'` / `'categoria'`), `categoria_id` (`INTEGER` nullable, `FK RESTRICT` a `categorias.id_categoria`, emparejado por `CHECK` con `alcance`), `monto` (`NUMERIC(14, 2)`, `CHECK (monto > 0)`), `moneda` (`ARS` / `USD`, default `ARS`), `updated_at` (`TIMESTAMPTZ`). Índices únicos parciales (`uq_presupuestos_global` sobre `categoria_id IS NULL` y `uq_presupuestos_categoria_id` sobre `categoria_id IS NOT NULL`) garantizan un único tope global y a lo sumo uno por categoría, habilitando upserts atómicos (`ON CONFLICT`). Consume estrictamente `analytics.service`, `categories.service` (`ensure_category_active` y `get_category_info_map` con DTOs desacoplados) y `settings.service` (fast-path sin presupuestos). |
| `cotizaciones` | `rates` | `id_cotizacion` (`INTEGER PK` autoincremental), `fecha` (`DATE`), `moneda` (`USD`), `tipo` (`mep` / `oficial`, mapeo DolarAPI `mep -> bolsa`), `compra` (`NUMERIC(12, 4)` nullable, `> 0`), `venta` (`NUMERIC(12, 4)`, `> 0`), `fuente` (`dolarapi`), `actualizado_en` (`TIMESTAMPTZ`). Snapshot diario único por `(fecha, moneda, tipo)` (`uq_cotizaciones_fecha_moneda_tipo`), caché en memoria TTL 5 min (por defecto `RATES_CACHE_TTL_SECONDS=300`) y fallback automático al último snapshot en DB si DolarAPI falla (devuelve `503` solo si tampoco existe ningún snapshot guardado). |
| `viajes` y `viaje_items` | `trips` | Planificación aislada del gasto personal (solo consume `analytics.service` para dólar de referencia y capacidad de ahorro actual). `viajes`: `id_viaje` (`INTEGER PK`), `nombre`, `destino`, `fecha_inicio` (`DATE`, índice `ix_viajes_fecha_inicio`), `fecha_fin` (`DATE` nullable, `>= fecha_inicio`), `notas` (nullable). `viaje_items`: `id_viaje_item` (`INTEGER PK`), `viaje_id` (`FK CASCADE`, índice `ix_viaje_items_viaje_id`), `categoria` (catálogo propio de viaje), `concepto`, `monto > 0`, `moneda` (`ARS/USD/EUR/BRL/CLP/UYU`), `estado` (`estimado/reservado/pagado`), `tipo_cambio_manual` (`NUMERIC(12, 4)` nullable: prohibido en `ARS`, opcional en `USD` con fallback a mercado, obligatorio en `EUR/BRL/CLP/UYU`). |
| `historico_gastos_mensuales` | `history` | `mes` (PK, día 1), `gasto_total > 0`, `fuente` (`excel`). Enriquece la tendencia histórica sin distorsionar el detalle por categoría ni el ahorro operativo. |

### Reglas matemáticas críticas (rescatadas de v1)
- **Precedencia de cuotas (`installments/domain.py`):**
  1. Si se informa `monto_cuota_real`, gana sobre la tasa; total financiado = `monto_cuota_real * cant_cuotas`.
  2. Si `tasa_interes_pct > 0`, es un **recargo total** sobre `monto_total`; total financiado = `round_half_up(monto_total * (1 + tasa / 100))`.
  3. Caso contrario, sin interés (`total financiado = monto_total`).
  - **Redondeo exacto a centavos:** se divide el total en centavos enteros (`divmod`) y el resto de centavos se reparte uno a uno en las primeras cuotas. La suma de todas las cuotas iguala exactamente el total financiado.
- **Plan de ahorro de viajes (`trips/domain.py`):** convierte cada ítem a ARS (priorizando `tipo_cambio_manual` sobre cotización de mercado), separa `pagado` / `reservado` / `estimado`, calcula cuánto falta y cuánto ahorrar por mes según los meses restantes hasta `fecha_inicio`, cruzándolo con la capacidad de ahorro mensual actual.
- **Evaluación y proyección de presupuestos (`budgets/domain.py`):** evalúa el tope global y los topes por categoría (`ARS` o `USD`) contra el gasto mensual real de `analytics.service`, usando multiplicación cruzada exacta en `Decimal` para clasificar el estado (`ok < 80%`, `warning 80–100%`, `exceeded > 100%`, `unavailable` si falta cotización USD necesaria). En el mes actual ART, proyecta el cierre como `comprometido (fijos + cuotas) + round_half_up(variables * dias_mes / dias_transcurridos)` sin extrapolar gastos ya comprometidos, y calcula el margen diario disponible sobre los días restantes inclusivos (`dias_mes - dias_transcurridos + 1`).
- **Analítica en tiempo real (`analytics`):** respaldada por la vista SQL `negocio.v_cuotas_mensuales` (`WITH (security_invoker = true)`, versionada en Alembic, que replica al centavo la precedencia y el reparto de `installments/domain.py`) y consultas SQL parametrizadas con CTEs (`generate_series` + `DISTINCT ON` para SCD2 de `gastos_fijos` sin tope de fecha). Las equivalencias consolidadas (`*_ars_eq`, `*_usd_eq`) usan el dólar de referencia (`settings.dolar_referencia`): cotización vigente/caché para el mes actual o futuros y **exclusivamente el último snapshot guardado dentro de ese mismo mes** en `cotizaciones` para meses pasados (`null` si no existía snapshot, sin arrastrar valores de otros meses ni el dólar de hoy):
  1. `GET /api/v1/analytics/summary`: resumen mensual en vivo (ingresos ARS/USD, fijos ARS/USD, variables, cuotas del mes ARS/USD, total egresos, sobrante nativo y consolidado). Acepta `categoria_id` opcional para filtro cruzado BI (valida existencia vía `categories.service`, filtra fijos después de la deduplicación SCD2 y deja ingresos en `0.00`).
  2. `GET /api/v1/analytics/evolution`: evolución mensual contigua (1–60 meses, default `6`, ventana UI `6m / 12m`) de ingresos, egresos y ahorro en ARS/USD; acepta `categoria_id` opcional con las mismas reglas que `/summary`.
  3. `GET /api/v1/analytics/categories`: gasto por categoría filtrable por mes o año (en el año en curso sin `month` aplica acumulado YTD enero → mes actual ART; en rangos multi-mes cada mes valúa sus egresos USD con su propia cotización de cierre y `cotizacion_usd` queda en `null`).
  4. Resúmenes y proyecciones por medio de pago (`GET /api/v1/payment-methods/summary` y `GET /api/v1/payment-methods/projection`, sobre agregados puros de `analytics.service` + `v_cuotas_mensuales` con `medio_pago_id`): resumen por **mes calendario** combinando fijos SCD2, variables y cuotas (incluyendo bucket `sin_asignar`, `porcentaje: null` si hay monedas mixtas sin cotización y reconciliando montos nativos `ARS`/`USD` al centavo con `/analytics/summary`), proyección futura (`1–24` meses, cuotas + fijos vigentes, filtrable por `medio_pago_id` o `sin_medio_pago=true`) y filtro `sin_medio_pago=true` en los listados de egresos.
  5. *(T4.2)* Serie histórica unificada (movimientos de la app + `historico_gastos_mensuales`) con promedio móvil.

---

## 6. Seguridad y operación

1. **Autenticación real (sin tokens estáticos en el navegador):**
   - Al ser una SPA en React, **jamás** se embebe un token fijo en el frontend.
   - Existe un único usuario dueño (sin endpoint de registro público ni reset público por email), inicializado o recuperado/rotado mediante el CLI `backend/scripts/create_owner.py` (pidiendo la contraseña con `getpass`, mínimo 8 caracteres; `--rotate-password` permite recuperar acceso desde el host sin pedir la contraseña anterior), con contraseña hasheada con **Argon2id** (`argon2-cffi`) y restricción `CHECK (id_owner_account = 1)` en PostgreSQL. Al rotar la contraseña se revocan automáticamente todas las sesiones activas en `refresh_sessions`.
   - `POST /api/v1/auth/login` emite:
     - **Access Token (JWT `HS256` vía `PyJWT`, ~15 min)** para autorizar llamadas vía `Authorization: Bearer`.
     - **Refresh Token opaco CSPRNG (48 bytes, ~30 días) con rotación** almacenado solo como hash SHA-256 en `refresh_sessions` y enviado en cookie `HttpOnly` (`chanchito_refresh_token`, `Path=/api/v1/auth`, `SameSite=Lax`, `Secure` configurable). Si se presenta un refresh token ya revocado/rotado, se activa **detección de reuso** y se revocan todas las sesiones activas del dueño.
   - Validación centralizada en una única dependencia FastAPI (`require_authenticated_owner`) aplicada al router `/api/v1` en `backend/src/api/v1.py` (quedan fuera del guard Bearer únicamente `/health`, `/live` — *liveness* liviano sin tocar PostgreSQL —, `/api/v1/auth/{login,refresh,logout,demo-hint}` y `/api/v1/telegram/webhook`, este último autenticado mediante `X-Telegram-Bot-Api-Secret-Token`).
   - **Rate limiting** en memoria por IP (ventana deslizante de 5 intentos fallidos / 60s → `429` con `Retry-After`) en `/api/v1/auth/login`, CORS cerrado a orígenes configurados con `allow_credentials=True`, `/docs` + `/redoc` + `/openapi.json` deshabilitados automáticamente cuando `APP_ENV=production` y cabeceras de seguridad en Nginx/API.
2. **Base de datos con mínimo privilegio (PostgreSQL):**
   - Rol administrador/owner (`MIGRATIONS_DATABASE_URL`): usado **únicamente** para correr `alembic upgrade head`.
   - Rol de aplicación (`DATABASE_URL`, ej. `chanchito_app`): `NOSUPERUSER NOCREATEDB NOCREATEROLE`, permisos solo de `SELECT, INSERT, UPDATE, DELETE` sobre `negocio` (cero DDL).
3. **Bot de Telegram:**
   - Autenticado por secreto de webhook (`X-Telegram-Bot-Api-Secret-Token`) y restringido estrictamente a `TELEGRAM_ALLOWED_CHAT_ID`.
   - Permite solo carga rápida y `/saldo` (edición y borrado quedan en la web).
4. **Secretos e higiene:** `.env` fuera de git, `.env.example` siempre actualizado, contenedores Docker corriendo como usuario **no-root**, dependencias bloqueadas en `uv.lock` y `package-lock.json`.

---

## 7. Metodología de trabajo y testing (estilo empresa, versión mínima)

### Flujo de trabajo
1. **Un ticket = una rama = un Pull Request chico:** rama descriptiva (`feat/installments-engine`, `fix/fixed-expense-overlap`), commits atómicos con **Conventional Commits** (`feat:`, `fix:`, `refactor:`, `test:`, `docs:`, `chore:`).
2. **Vertical Slices:** avanzar construyendo funcionalidad usable de punta a punta, no capas gigantes aisladas sin probar.
3. **Idioma:** código, identificadores, docstrings y commits en **inglés**; interfaz, documentación y nombres de tablas/columnas en **español** (consistente con el negocio).

### Metodología de testing (mínima y quirúrgica)
En lugar de generar cientos de tests automáticos que nadie entiende, aplicamos **testing de alto valor**:

- **Regla de oro:** solo se testea lo que, si se rompe, **rompe plata, fechas o seguridad**.
  - **SÍ testear:** reglas puras de dinero/cuotas (`installments/domain.py`), cálculo de viajes (`trips/domain.py`), parser de Telegram (`telegram/parser.py`), no-solapamiento de gastos fijos (SCD2), y seguridad/auth (`401` sin sesión, `200` con sesión válida, revocación en logout).
  - **NO testear (en esta etapa):** getters triviales, serialización básica de Pydantic ni tests llenos de mocks frágiles que replican el código línea por línea.
- **Estructura obligatoria AAA (Arrange / Act / Assert):**
  ```python
  def test_split_amount_assigns_remainder_cents_to_first_installments() -> None:
      # Arrange (Preparar): datos de entrada explícitos y claros
      total = Decimal("100.00")

      # Act (Ejecutar): una única llamada al comportamiento bajo prueba
      parts = split_amount(total, parts=3)

      # Assert (Verificar): resultado exacto esperado
      assert parts == (Decimal("33.34"), Decimal("33.33"), Decimal("33.33"))
      assert sum(parts) == total
  ```
- **Convención de nombres:** `test_<funcion_o_endpoint>_<escenario>_<resultado_esperado>`.
- **Dinámica de aprendizaje con la IA:** en cada módulo crítico, la IA escribe **solo 2 o 3 tests semilla bien comentados** (1 caso feliz, 1 caso borde, 1 caso de error) y propone una lista de casos borde adicionales para que el autor los escriba y amplíe según su propio criterio.

---

## 8. Hoja de ruta por fases

| Fase | Objetivo | Resultado tangible |
| --- | --- | --- |
| **Fase 0 · Fundación** | Repo limpio, estructura modular, Docker Compose (Postgres local o nube vía `.env`), FastAPI `/health`, Alembic, `ruff`/`mypy`. | Base y API levantan con 1 comando. |
| **Fase 1 · Seguridad** | Dueño único (Argon2id), login + JWT + Refresh cookie `HttpOnly`, rate limit y 2–3 tests semilla de auth. | API protegida con estándar real de producción. |
| **Fase 2 · Primer Vertical Slice** | Módulos `categories` + `movements` + Frontend React/TS/Vite con OpenAPI codegen, login y carga rápida. | App web real funcionando de punta a punta. |
| **Fase 3 · Core Financiero** | Módulos `fixed_expenses` (SCD2), `installments`, `rates` (DolarAPI), `settings` y `analytics` (gráficos SQL en tiempo real). | Reemplaza por completo al Excel y a Streamlit. |
| **Fase 4 · Satélites y Móvil** | Módulo `trips`, `history` (Excel histórico), **PWA instalable en celular** y módulo `telegram`. | Uso diario completo en PC y celular. |
| **Fase 5 · Producción** | Dockerfiles productivos (API + Nginx/React), CI en GitHub Actions, backups con retención y guía de despliegue en nube. | Instancia personal 24/7 y repo open-source listo para compartir. |

### Backlog futuro (fuera de alcance hasta usar v2 a diario)
1. App móvil nativa con **React Native (Expo)** consumiendo `/api/v1`.
2. Módulo `budgets` (presupuestos mensuales por categoría con alertas).
3. Módulo `goals` (generalizar `trips` a metas de ahorro).
4. Ajuste de ahorro real por inflación (IPC / INDEC).
5. Categorización asistida por IA a partir del concepto.
