# Arquitectura y Documentación Técnica — el-chanchito

Este documento detalla el diseño de software, la estructura modular, el modelo de datos en PostgreSQL, las reglas de negocio críticas, el modelo de seguridad y la estrategia de calidad e Integración Continua de **el-chanchito**.

> Si buscás cómo clonar, desplegar o usar la aplicación, consultá [docs/implementacion-y-uso.md](implementacion-y-uso.md).

---

## 1. Principios de diseño

1. **Un solo dueño por instancia (Single-Owner):** cada despliegue pertenece a una única cuenta (`CHECK (id_owner_account = 1)` en PostgreSQL), sin registro público ni datos multi-tenant compartidos.
2. **Monolito Modular (*Vertical Slices*):** el código se organiza por módulos de negocio autocontenidos —tanto en backend como en espejo en frontend— en lugar de capas técnicas gigantes acopladas entre sí.
3. **API-first y desacoplamiento estricto:** ningún cliente (web, PWA, bot de Telegram ni una eventual app móvil nativa) consulta PostgreSQL directamente. Toda validación, lectura y escritura atraviesa la capa de servicios detrás de `/api/v1`.
4. **Contrato tipado único (OpenAPI → TypeScript):** los schemas Pydantic de FastAPI son la única fuente de verdad; el cliente HTTP y los tipos del frontend se generan desde OpenAPI y CI verifica que nunca queden desfasados.
5. **Precisión financiera y determinismo temporal:** todos los importes se manipulan en `Decimal` (Python), `NUMERIC(14, 2)` (PostgreSQL) y enteros en centavos (`bigint`) cuando hace falta comparar en frontend —cero aritmética en `float`—. Todas las fechas operan bajo la zona horaria única `America/Argentina/Buenos_Aires`.
6. **Analítica en tiempo real en PostgreSQL:** sin procesos batch ni herramientas externas como `dbt`; vistas SQL nativas y consultas parametrizadas reflejan cada carga al instante.

---

## 2. Arquitectura general

```mermaid
flowchart LR
    Browser["Web / PWA (React 19 + TS)"] -->|"HTTPS · mismo origen + Cookie HttpOnly / Bearer JWT"| Nginx["Nginx (unprivileged)<br/>Estáticos SPA/PWA + Reverse Proxy"]
    Mobile["App móvil futura (Expo)"] -.->|"HTTPS + Bearer JWT"| Nginx
    TG["Telegram Bot API<br/>(Webhook / Polling)"] -->|"X-Telegram-Bot-Api-Secret-Token + chat_id"| Nginx
    Nginx -->|"/api/* · /health · /live"| API["API FastAPI<br/>(Monolito Modular · 1 worker)"]
    API -->|"DML mínimo privilegio (chanchito_app)"| PG[("PostgreSQL 18.7<br/>esquema negocio")]
    API -->|"Singleflight + TTL Cache + fallback DB"| DolarAPI["DolarAPI"]
```

### Aislamiento de red y despliegue

- **Nginx como punto de entrada único:** sirve el bundle estático de Vite/PWA y actúa como *reverse proxy* para `/api/`, `/health` y `/live`. Al concentrar frontend y API bajo un mismo origen, la cookie `HttpOnly; SameSite=Lax` funciona en navegadores modernos y PWA móvil sin configuraciones *cross-site*.
- **Redes aisladas en Docker Compose (`docker-compose.yml`):**
  - `backend_net` (`internal: true`): conecta exclusivamente `db ↔ api`, sin acceso a internet ni puertos publicados al host.
  - `edge_net`: conecta `web ↔ api` y habilita tráfico saliente HTTPS hacia Neon, DolarAPI y Telegram.
  - Único puerto expuesto en local: `127.0.0.1:${WEB_PORT:-8080}:8080` en `web`. (`docker-compose.dev.yml` es un override opt-in para exponer Postgres solo en `127.0.0.1:5432` durante desarrollo.)
- **Por qué la API corre con 1 solo worker (`--workers 1`):** en una instancia personal self-hosted, un único proceso de Uvicorn permite mantener estado liviano en memoria sin sumar Redis (caché TTL + *singleflight* de DolarAPI, rate limiter de login, borradores temporales/deduplicación del bot de Telegram y cooldown de alertas).

---

## 3. Stack tecnológico

| Capa | Tecnología | Justificación técnica |
| --- | --- | --- |
| **Base de datos** | **PostgreSQL 18.7** (`psycopg` 3, extensión `btree_gist`) | Precisión `NUMERIC(14, 2)`, restricciones de exclusión temporal (`EXCLUDE USING gist`) para gastos fijos SCD2, índices únicos parciales, vistas SQL con `security_invoker` y roles de mínimo privilegio. |
| **Backend / API** | **Python 3.15+ (`uv`) · FastAPI · Pydantic v2 · SQLAlchemy 2.0 (síncrono) · Alembic** | Tipo `Decimal` nativo, validación estricta en borde HTTP, ORM tipado compatible con `mypy --strict`, migraciones versionadas y generación automática de OpenAPI. |
| **Seguridad auth** | **`argon2-cffi` (Argon2id) · `PyJWT` (`HS256`)** | Hashing de contraseña resistente a GPU/ASIC, Access JWT de vida corta y Refresh Token opaco CSPRNG con rotación y detección de reuso. |
| **Frontend (Web + PWA)** | **React 19 · TypeScript · Vite 8 (Rolldown) · `vite-plugin-pwa` · Tailwind CSS v4 · shadcn/ui (Radix) · TanStack Query v5 · React Router v7 · Recharts v3 · Sonner** | SPA rápida e instalable como PWA, invalidación declarativa de caché por dominio, code-splitting por ruta y vendor chunks estables. |
| **Tipografía** | **`@fontsource-variable/plus-jakarta-sans` + `@fontsource-variable/dm-sans`** | Fuentes variables *self-hosted* (cero dependencia de Google Fonts en runtime), con `tabular-nums` en montos y precacheadas por el Service Worker. |
| **Contrato API ↔ UI** | **`openapi-typescript` + `openapi-fetch`** | Genera `frontend/src/shared/api/schema.d.ts` directamente desde FastAPI; evita desincronizaciones silenciosas entre backend y frontend. |
| **Proxy y contenedores** | **Docker multi-stage · `nginx-unprivileged:1.30-alpine`** | Imágenes livianas corriendo como usuarios no-root (`uid 10001` en API, `uid 101` en Nginx), cabeceras de seguridad y políticas de caché diferenciadas para SPA/PWA y API. |
| **Calidad y CI** | **Backend:** `ruff`, `mypy --strict`, `pytest`, `alembic check` · **Frontend:** `tsc -b --noEmit`, `eslint`, `vite build` · **CI:** GitHub Actions | Verificación paralela en cada PR, incluyendo chequeo automático de drift OpenAPI ↔ TypeScript. |

---

## 4. Estructura del repositorio y Monolito Modular

El backend y el frontend se reflejan en espejo por dominio de negocio:

```text
el-chanchito/
├── .github/workflows/
│   ├── ci.yml                       # Pipeline CI: Backend, Frontend y OpenAPI ↔ TS Drift
│   └── demo-refresh.yml             # Cron quincenal opcional para refrescar base Demo
├── backend/
│   ├── Dockerfile                   # Multi-stage con uv 0.13.7 + runtime no-root (uid 10001)
│   ├── pyproject.toml               # Dependencias, ruff, mypy --strict y pytest
│   ├── uv.lock
│   ├── alembic.ini
│   ├── migrations/                  # Migraciones versionadas de Alembic (esquema `negocio`)
│   ├── scripts/                     # bootstrap_pg.sql, check_db.py, create_owner.py, backup_db.py,
│   │                                # seed_demo.py, export_openapi.py, run_telegram_polling.py, ci_db.py
│   ├── src/
│   │   ├── main.py                  # Bootstrap FastAPI (CORS, error handlers, /health, /live, /api/v1)
│   │   ├── api/
│   │   │   └── v1.py                # Registra routers públicos y aplica guard Bearer único a protegidos
│   │   ├── core/                    # Infraestructura compartida (sin lógica de negocio)
│   │   │   ├── config.py            # Settings tipados desde .env + validaciones de hardening en prod
│   │   │   ├── db.py                # Engine SQLAlchemy 2.0, SessionLocal, Base ORM
│   │   │   ├── clock.py             # Reloj y zona horaria única (America/Argentina/Buenos_Aires)
│   │   │   ├── money.py             # Aritmética exacta con Decimal y ROUND_HALF_UP
│   │   │   ├── months.py            # Aritmética de meses calendario (día 1, offsets, rangos)
│   │   │   ├── errors.py            # Excepciones de dominio y mapeo HTTP centralizado
│   │   │   ├── security.py          # Argon2id, JWT, tokens CSPRNG y SlidingWindowRateLimiter
│   │   │   └── alerts.py            # Alertas 5xx / backup por Telegram con cooldown acotado
│   │   └── modules/                 # 12 módulos de negocio autocontenidos
│   │       ├── auth/                # Dueño único, login, refresh rotation, logout, /me, demo-hint
│   │       ├── categories/          # Categorías con baja lógica (`activa`) y seed inicial de 10
│   │       ├── payment_methods/     # Tarjetas y medios de pago + resúmenes y proyecciones
│   │       ├── movements/           # Ingresos (ARS/USD) y gastos variables (ARS)
│   │       ├── fixed_expenses/      # Gastos fijos con vigencias históricas (SCD2)
│   │       ├── installments/        # Compras en cuotas + motor puro `domain.py`
│   │       ├── budgets/             # Tope mensual global y por categoría + proyección `domain.py`
│   │       ├── rates/               # Cotizaciones USD + cliente DolarAPI + caché singleflight + fallback
│   │       ├── settings/            # Preferencias persistidas (dólar referencia y regla 40/40/20)
│   │       ├── analytics/           # Resumen mensual en vivo, evolución y desglose SQL sin dbt
│   │       ├── trips/               # Planificador de viajes multimoneda aislado + `domain.py`
│   │       └── telegram/            # Parser puro + webhook/polling (consume servicios internos)
│   └── tests/                       # Suite quirúrgica con estructura AAA
├── frontend/
│   ├── Dockerfile                   # Multi-stage Node 22 + Nginx unprivileged 1.30 (uid 101)
│   ├── nginx.conf                   # Reverse proxy /api, /health, /live + caché diferenciada PWA/assets
│   ├── nginx-security-headers.conf  # Cabeceras HTTP de seguridad
│   ├── vite.config.ts               # Proxy dev, PWA Workbox y vendor code-splitting (Rolldown)
│   └── src/
│       ├── app/                     # Router lazy, AppLayout, ErrorBoundary, providers, CardsAndFixedPage
│       ├── shared/                  # schema.d.ts (OpenAPI), cliente fetch, UI shadcn, hooks, money/dates
│       └── features/                # Espejo modular (12 features)
│           ├── auth/
│           ├── dashboard/           # Inicio en vivo, modo privacidad, barras ingresos vs egresos
│           ├── movements/           # Listado mensual + QuickMovementDialog global (Gasto/Cuotas/Ingreso)
│           ├── payment-methods/     # Panel embebido en /cards (foco crédito, resúmenes, proyección)
│           ├── fixed-expenses/      # Panel embebido en /cards (vigencias SCD2)
│           ├── installments/        # Panel embebido en /cards (cuotas activas y cronograma)
│           ├── budgets/             # Tarjetas de progreso, proyección y gestión de topes
│           ├── categories/          # Gestión ABM de categorías en /settings
│           ├── rates/               # Visualización y refresco de cotizaciones
│           ├── analytics/           # Tablero interactivo con filtro cruzado BI (lazy Recharts)
│           ├── trips/               # Planificador de viajes multimoneda
│           └── settings/            # Configuración en pestañas (`General`, `Presupuestos`, `Categorías`)
├── docker-compose.yml               # Stack completo (`db`, `api`, `web` + runner efímero `migrate`)
├── docker-compose.dev.yml           # Override dev: expone Postgres solo en 127.0.0.1:5432
├── .env.example                     # Plantilla completa de variables de entorno
└── docs/
    ├── implementacion-y-uso.md      # Guía de despliegue, uso diario, Telegram y backups
    └── arquitectura.md              # Este documento
```

### Anatomía de cada módulo en `backend/src/modules/<modulo>/`

Cada módulo incluye únicamente los archivos que necesita:
- `models.py`: tablas SQLAlchemy ORM propias del módulo.
- `schemas.py`: contratos Pydantic v2 de entrada/salida.
- `domain.py` *(opcional)*: reglas puras sin DB ni HTTP (ej. `installments`, `budgets`, `trips`; `parser.py` en `telegram`).
- `repository.py`: consultas SQLAlchemy/SQL propias del módulo.
- `service.py`: casos de uso, transacciones y reglas de negocio (**única puerta de entrada al módulo**).
- `router.py`: adaptador HTTP FastAPI delgado que valida, delega al `service` y retorna el `schema`.

> **Regla de oro de modularidad:** ningún módulo importa el `repository.py` ni muta directamente los `models.py` de otro módulo. Toda colaboración entre módulos pasa estrictamente por funciones/DTOs públicos de su `service.py`.

---

## 5. Modelo de datos (`negocio` en PostgreSQL 18.7)

Todas las tablas y vistas viven en el esquema `negocio` (incluyendo `alembic_version`). Convenciones globales:
- Claves primarias: `id_<entidad>` en singular (`id_categoria`, `id_gasto_variable`, etc.).
- Claves foráneas: `<entidad>_id` (`categoria_id`, `medio_pago_id`, etc.).
- Precisión numérica: montos en `NUMERIC(14, 2)`, cotizaciones en `NUMERIC(12, 4)`, porcentajes/tasas en `NUMERIC(7, 4)`.
- Restricciones en DB: `CHECK` para montos positivos, textos no vacíos (`btrim(...) <> ''`) y validez de rangos/enumerados.

### Tablas y vistas actuales (13 tablas + 1 vista)

| Objeto en `negocio` | Módulo | Diseño y restricciones clave |
| --- | --- | --- |
| `owner_account` | `auth` | `id_owner_account SMALLINT PK DEFAULT 1` con `CHECK (id_owner_account = 1)` para garantizar dueño único a nivel motor; `username` único en minúsculas (3–64), `password_hash` Argon2id, `created_at`/`updated_at`. |
| `refresh_sessions` | `auth` | `id_refresh_session UUID PK`, `owner_account_id` FK, `token_hash` único (SHA-256 hex de 64 chars; nunca en claro), `expires_at`, `revoked_at`, `replaced_by_session_id` (cadena de rotación para detección de reuso), `user_agent`, `ip_address`, índice parcial sobre sesiones activas. |
| `categorias` | `categories` | `id_categoria` PK, `nombre VARCHAR(60)` con índice único case-insensitive `uq_categorias_nombre_lower` (`lower(nombre)`), `activa BOOLEAN DEFAULT TRUE` (baja lógica sin romper `FK RESTRICT` históricos; se impide desactivar la última categoría activa). Seed de 10 categorías en migración. |
| `medios_pago` | `payment_methods` | `id_medio_pago` PK, `nombre VARCHAR(60)` único case-insensitive, `tipo` (`'credito'` / `'debito'` / `'efectivo'`), `ultimos_digitos VARCHAR(4)` (exactamente 4 dígitos, solo en `credito`/`debito`), `dia_cierre` y `dia_vencimiento` (`SMALLINT 1–31`, informativos solo en `credito`), `activo BOOLEAN DEFAULT TRUE`. Sin seed en migración para mantener DB limpia. |
| `ingresos` | `movements` | `id_ingreso` PK, `fecha DATE` (indexada, default hoy ART), `concepto VARCHAR(120)`, `tipo` (`sueldo` / `bono` / `otro`), `monto NUMERIC(14,2) > 0`, `moneda` (`ARS` / `USD`). |
| `gastos_variables` | `movements` | `id_gasto_variable` PK, `fecha DATE` (indexada), `concepto VARCHAR(120)` nullable, `categoria_id` (`FK RESTRICT`), `medio_pago_id` nullable (`FK RESTRICT`), `monto NUMERIC(14,2) > 0` (siempre `ARS`). |
| `gastos_fijos` | `fixed_expenses` | `id_gasto_fijo` PK, `concepto VARCHAR(120)`, `categoria_id` (`FK RESTRICT`), `medio_pago_id` nullable (`FK RESTRICT`), `monto > 0`, `moneda` (`ARS` / `USD`), `vigente_desde DATE`, `vigente_hasta DATE` nullable (`NULL` = vigente, `>= vigente_desde`). Restricción `EXCLUDE USING gist (lower(concepto) WITH =, daterange(vigente_desde, vigente_hasta, '[]') WITH &&)` impide solapamientos en PostgreSQL. |
| `compras_cuotas` | `installments` | `id_cuota` PK, `concepto`, `categoria_id` (`FK RESTRICT`), `medio_pago_id` nullable (`FK RESTRICT`), `monto_total > 0`, `moneda` (`ARS` / `USD`), `cant_cuotas` (`1–120`), `mes_primera_cuota DATE` (`CHECK EXTRACT(DAY ...) = 1`), `tasa_interes_pct NUMERIC(7,4) >= 0`, `monto_cuota_real NUMERIC(14,2)` nullable `> 0`, `fecha_compra` nullable. Las cuotas individuales no se materializan: se calculan al vuelo. |
| `presupuestos` | `budgets` | `id_presupuesto` PK, `alcance` (`'global'` / `'categoria'`), `categoria_id` nullable (`FK RESTRICT`, emparejado por `CHECK` con `alcance`), `monto > 0`, `moneda` (`ARS` / `USD`), `updated_at`. Dos índices únicos parciales (`categoria_id IS NULL` y `categoria_id IS NOT NULL`) garantizan un único tope global y a lo sumo uno por categoría, habilitando upserts atómicos (`ON CONFLICT`). |
| `configuracion` | `settings` | `id_configuracion` PK, `clave VARCHAR(60) UNIQUE`, `valor VARCHAR(120)`, `updated_at`. Claves soportadas: `dolar_referencia` (`mep` / `oficial`) y `regla_fijos_pct` / `regla_variables_pct` / `regla_ahorro_pct` (enteros `0–100` que deben sumar exactamente `100`). Nunca almacena secretos. |
| `cotizaciones` | `rates` | `id_cotizacion` PK, `fecha DATE`, `moneda` (`USD`), `tipo` (`mep` / `oficial`), `compra NUMERIC(12,4)` nullable `> 0`, `venta NUMERIC(12,4) > 0`, `fuente` (`dolarapi`), `actualizado_en TIMESTAMPTZ`. Snapshot diario único por `(fecha, moneda, tipo)`. |
| `viajes` | `trips` | `id_viaje` PK, `nombre`, `destino`, `fecha_inicio DATE` (indexada), `fecha_fin DATE` nullable (`>= fecha_inicio`), `notas` nullable. Planificación desacoplada del gasto mensual. |
| `viaje_items` | `trips` | `id_viaje_item` PK, `viaje_id` (`FK CASCADE`), `categoria` (propia de viaje), `concepto`, `monto > 0`, `moneda` (`ARS/USD/EUR/BRL/CLP/UYU`), `estado` (`estimado` / `reservado` / `pagado`), `tipo_cambio_manual NUMERIC(12,4)` nullable (prohibido en `ARS`, opcional en `USD`, obligatorio en el resto). |
| `v_cuotas_mensuales` *(vista)* | `analytics` | Vista SQL versionada en Alembic creada `WITH (security_invoker = true)` (ejecuta con permisos del rol llamante `chanchito_app`). Expande cada fila de `compras_cuotas` en sus cuotas mensuales incluyendo `medio_pago_id`, replicando al centavo la aritmética de `installments/domain.py`. |

---

## 6. Reglas de dominio y motor analítico

### Motor de cuotas (`installments/domain.py` ↔ `v_cuotas_mensuales`)
- **Precedencia del cálculo financiero:**
  1. Si se informa `monto_cuota_real`, gana sobre la tasa: `total_financiado = monto_cuota_real * cant_cuotas`.
  2. Si `tasa_interes_pct > 0`, actúa como recargo total sobre `monto_total`: `total_financiado = round_half_up(monto_total * (1 + tasa / 100))`.
  3. En caso contrario, es sin interés: `total_financiado = monto_total`.
- **Reparto exacto al centavo (`divmod`):** se divide el total expresado en centavos enteros por `cant_cuotas` y el resto de centavos se reparte uno a uno en las primeras cuotas. La suma de todas las cuotas siempre iguala al centavo exacto el total financiado.

### Gastos fijos con historial de vigencias (`fixed_expenses` · SCD2)
- Actualizar el valor de un gasto vigente (`POST /api/v1/fixed-expenses/{id}/versions`) bloquea la fila activa con `SELECT ... FOR UPDATE`, la cierra en `vigente_desde - 1 día` e inserta la nueva versión de forma atómica (heredando `medio_pago_id` salvo override explícito).
- Renombrar el `concepto` vía `PATCH` propaga el cambio a toda la serie de esa entidad para mantener continuidad histórica.
- La restricción `EXCLUDE USING gist` en PostgreSQL garantiza imposibilidad de solapamientos incluso ante concurrencia.
- Las consultas mensuales aplican `DISTINCT ON (lower(concepto))` ordenado por vigencia para evitar doble conteo cuando un gasto fijo cambia de valor a mitad de mes.

### Cotizaciones USD, *singleflight* y valuación histórica (`rates` + `analytics`)
- `rates/service.py` consulta DolarAPI (mapeando `mep → bolsa`), persiste un snapshot diario único en `negocio.cotizaciones` y cachea en memoria con TTL configurable (`RATES_CACHE_TTL_SECONDS=300`).
- **Coordinación *singleflight*:** cuando el dashboard dispara varios endpoints en paralelo con la caché fría, un coordinador por clave evita múltiples requests simultáneos a DolarAPI y colisiones de `UPSERT`, cerrando además la transacción de lectura previa antes de realizar I/O HTTP externo.
- **Fallback resiliente:** si DolarAPI falla o supera el timeout, el servicio responde con el último snapshot guardado (`source: "db_fallback"`, `is_fallback: true`) y solo devuelve `503` si jamás hubo ningún snapshot en DB.
- **Valuación histórica honesta:** para el mes actual o proyecciones futuras se usa la cotización vigente/caché; para meses pasados se usa **exclusivamente el último snapshot guardado dentro de ese mismo mes calendario** (`null` si no existió ninguno, sin distorsionar el pasado con el dólar de hoy).

### Presupuestos y proyección de cierre (`budgets/domain.py`)
- Evalúa el tope global y los topes por categoría (`ARS` o `USD`) contra el gasto real obtenido desde `analytics.service`, usando multiplicación cruzada exacta en `Decimal` para clasificar el estado (`ok < 80%`, `warning 80–100%`, `exceeded > 100%`, `unavailable` si falta cotización USD necesaria).
- En el mes actual ART proyecta el cierre sin extrapolar compromisos fijos:
  `proyeccion = comprometido (fijos + cuotas) + round_half_up(variables * dias_mes / dias_transcurridos)`
  y calcula el margen diario disponible sobre los días restantes inclusivos (`dias_mes - dias_transcurridos + 1`).

### Analítica en vivo y medios de pago (`analytics` + `payment_methods`)
- `/api/v1/analytics/summary`, `/evolution` (`1–60` meses, ventana UI `6m / 12m`) y `/categories` (mes puntual o acumulado anual YTD) operan con CTEs SQL (`generate_series` + `DISTINCT ON` + `v_cuotas_mensuales`).
- **Filtro cruzado BI:** `/summary` y `/evolution` aceptan `categoria_id` opcional (validando existencia vía `categories.service`, filtrando gastos fijos *después* de la deduplicación SCD2 y devolviendo ingresos en `0.00`).
- **Medios de pago:** `GET /api/v1/payment-methods/summary` y `/projection` (`1–24` meses) hidratan metadatos del catálogo sobre agregados puros de `analytics.service`, reconciliando montos nativos `ARS`/`USD` al centavo contra `/analytics/summary` e incluyendo un bucket `sin_asignar`.

### Viajes multimoneda (`trips/domain.py`)
- Convierte cada ítem a ARS priorizando `tipo_cambio_manual` sobre la cotización de mercado, separa `pagado` / `reservado` / `estimado` y calcula el ahorro mensual requerido según los meses restantes hasta `fecha_inicio`, cruzándolo con la capacidad de ahorro mensual actual consultada vía `analytics.service`.

---

## 7. Frontend, contrato OpenAPI y rendimiento PWA

### Flujo OpenAPI → TypeScript
1. FastAPI expone el contrato en `/openapi.json` (solo fuera de producción) y `backend/scripts/export_openapi.py` permite exportarlo en memoria sin levantar Uvicorn ni PostgreSQL.
2. `openapi-typescript` genera `frontend/src/shared/api/schema.d.ts`, consumido por `openapi-fetch` con `credentials: "include"` y refresco transparente ante `401`.
3. En cada Pull Request, el job `OpenAPI ↔ TypeScript Drift` regenera el esquema y falla el pipeline si existe cualquier diferencia con el archivo commiteado.

### Rendimiento y estrategia de carga
- **Entrada liviana:** `LoginPage` y `DashboardPage` se empaquetan de forma *eager* para acelerar el arranque de la PWA; las demás rutas (`AnalyticsPage`, `MovementsPage`, `CardsAndFixedPage`, `TripsPage`, `SettingsPage`) y los modales pesados se cargan bajo demanda con `React.lazy()` + `ErrorBoundary` por ruta.
- **Vendor code-splitting (Vite 8 / Rolldown):** separa chunks estables e inmutables (`vendor-react`, `vendor-query`, `vendor-ui` y `vendor-charts` exclusivo para Recharts/D3, que nunca se descarga hasta entrar a `/analytics`).
- **Compresión y caché HTTP (`frontend/nginx.conf` + Workbox):**
  - `/assets/*`: `Cache-Control: public, max-age=31536000, immutable` + `gzip_comp_level 5`.
  - `/index.html`, `/sw.js`, `/registerSW.js`, `/manifest.webmanifest`: `Cache-Control: no-cache` para que los celulares reciban actualizaciones del Service Worker sin quedar atascados.
  - `/api/*`, `/health`, `/live`: `Cache-Control: no-store` en Nginx y estrategia `NetworkOnly` + `navigateFallbackDenylist` en Workbox (nunca se persisten datos financieros ni sesiones en Cache Storage).

---

## 8. Seguridad y hardening

1. **Autenticación real (sin tokens estáticos en el navegador):**
   - Cuenta única gestionada exclusivamente por CLI (`scripts/create_owner.py` con `getpass`, contraseña mín. 8 caracteres hasheada con **Argon2id**). Al rotar contraseña se revocan atómicamente todas las sesiones activas.
   - `POST /api/v1/auth/login` emite un **Access JWT (`HS256`, 15 min)** para `Authorization: Bearer` y un **Refresh Token opaco CSPRNG (48 bytes, 30 días)** guardado solo como hash SHA-256 en `refresh_sessions` y entregado en cookie `HttpOnly` (`chanchito_refresh_token`, `Path=/api/v1/auth`, `SameSite=Lax`, `Secure` obligatorio en producción).
   - **Rotación y detección de reuso:** cada `POST /api/v1/auth/refresh` invalida el token previo y emite uno nuevo; si se presenta un token ya rotado/revocado, se revocan todas las sesiones activas del dueño.
2. **Guard centralizado y superficie mínima:**
   - Una única dependencia FastAPI (`require_authenticated_owner`) protege todo el router privado en `backend/src/api/v1.py`. Solo quedan fuera `/health`, `/live`, `/api/v1/auth/{login,refresh,logout,demo-hint}` y `/api/v1/telegram/webhook`.
   - En `APP_ENV=production`, `core/config.py` bloquea el arranque si `COOKIE_SECURE=false`, si `JWT_SECRET_KEY` o `TELEGRAM_WEBHOOK_SECRET` empiezan con `change_me` o si las URLs externas no usan `https://`. Además, FastAPI deshabilita `/docs`, `/redoc` y `/openapi.json` (`404`).
3. **Protección contra fuerza bruta y proxy headers:**
   - `SlidingWindowRateLimiter` en memoria con limpieza periódica y tamaño acotado: 5 intentos fallidos / 60 s por IP en `/api/v1/auth/login` → `429` con `Retry-After`.
   - `uvicorn` corre con `--proxy-headers` y `--forwarded-allow-ips` acotado a proxies confiables.
   - Nginx agrega `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin` y `Permissions-Policy`.
4. **Mínimo privilegio en PostgreSQL y contenedores:**
   - Dos roles estrictamente separados: `owner` (`MIGRATIONS_DATABASE_URL`, solo para `bootstrap_pg.sql`, Alembic y backups) y `chanchito_app` (`DATABASE_URL`, solo `SELECT/INSERT/UPDATE/DELETE` + secuencias sobre `negocio`, **cero DDL**; `ALTER DEFAULT PRIVILEGES` hereda estos permisos a futuras tablas).
   - El contenedor `api` recibe una allowlist explícita de variables en `docker-compose.yml` (nunca `MIGRATIONS_DATABASE_URL` ni `POSTGRES_PASSWORD`) y corre como usuario no-root (`uid 10001`, archivos del código solo lectura); Nginx corre como `uid 101`.
5. **Webhook de Telegram y privacidad en alertas:**
   - `POST /api/v1/telegram/webhook` valida `X-Telegram-Bot-Api-Secret-Token` en tiempo constante y restringe el acceso a `TELEGRAM_ALLOWED_CHAT_ID`. Para chats no autorizados responde `200` sin tocar la DB ni contestar (evita que Telegram reintente durante 24 h).
   - Las alertas `5xx` (`core/alerts.py`) se envían en segundo plano con cooldown anti-spam y nunca exponen tokens, cookies, DSNs ni *query strings*.

---

## 9. Calidad, testing e Integración Continua (CI)

### Estrategia de testing (quirúrgica, patrón AAA)
La suite (`backend/tests/`) prioriza lógica donde un error rompe **plata, fechas o seguridad**:
- Motores puros de dominio (`installments/domain.py`, `budgets/domain.py`, `trips/domain.py`, `telegram/parser.py`).
- Invariantes de negocio y DB (SCD2 sin solapamientos en `fixed_expenses`, analítica, medios de pago, fallback y *singleflight* de DolarAPI).
- Seguridad y hardening (auth JWT/refresh/reuso, rate limiting, configuración de producción, alertas y backups).

Todos los tests siguen la estructura **AAA (Arrange / Act / Assert)** y el nombrado `test_<unidad>_<escenario>_<resultado_esperado>`.

### Pipeline de GitHub Actions ([`.github/workflows/ci.yml`](../.github/workflows/ci.yml))
Se ejecuta en cada Pull Request y push a `main` con `permissions: contents: read`, en 3 jobs paralelos:

1. **`Backend (PostgreSQL 18.7)`:** levanta `postgres:18.7-alpine`, corre `ruff check`, `ruff format --check`, `mypy src tests scripts` (`--strict`), inicializa mínimo privilegio con `ci_db.py bootstrap`, verifica `check_db.py`, aplica `alembic upgrade head` + `alembic check` (acotando `MIGRATIONS_DATABASE_URL` solo a estos 4 pasos), ejecuta `ci_db.py smoke-check` como `chanchito_app` y corre `pytest -v`.
2. **`Frontend (Node 22)`:** ejecuta `npm ci`, `npm run typecheck`, `npm run lint` y `npm run build`.
3. **`OpenAPI ↔ TypeScript Drift`:** exporta el esquema de FastAPI con `scripts/export_openapi.py`, regenera `frontend/src/shared/api/schema.d.ts` con `openapi-typescript` y falla si detecta diferencias.

### Convenciones del código
- **Idioma:** código, identificadores, docstrings y commits en **inglés**; interfaz de usuario, documentación y nombres de tablas/columnas en **español**.
- **Git:** ramas chicas por cambio (`feat/...`, `fix/...`, `refactor/...`, `docs/...`, `chore/...`) y **Conventional Commits**.
