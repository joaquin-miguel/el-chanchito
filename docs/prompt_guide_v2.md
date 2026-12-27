# Guía de Trabajo y Prompts por Tickets: el-chanchito (v2)

> Copiar en `docs/prompt-guide.md` del repositorio nuevo. Diseñada para trabajar como en un equipo de ingeniería real, entendiendo cada línea que entra al repositorio.

---

## 1. Reglas de oro para aprender y no perder criterio

1. **Un ticket = un prompt = un PR chico.** Si un pedido necesita tocar tres módulos a la vez, partilo en tickets más chicos.
2. **Nunca aceptes código que no puedas explicar en voz alta.** Si una línea usa sintaxis o una abstracción que no entendés, frená y pedí explicación antes de seguir.
3. **Primero el diseño, después el código.** Exigí siempre que la IA explique el enfoque y qué archivos va a tocar *antes* de escribir nada.
4. **Tests mínimos, pero tuyos.** En los tickets críticos la IA escribe solo 2–3 tests semilla (estructura AAA) para mostrarte la metodología; vos decidís qué casos borde agregar.
5. **Verificación real en cada ticket.** Ningún ticket se cierra sin correr los comandos de verificación (lint, tipos, tests y prueba manual en Swagger o el navegador).
6. **Cero secretos en prompts.** Nunca pegues tu `.env`, contraseñas, tokens reales ni datos financieros personales.

---

## 2. Bloque de Contexto Base (pegar al abrir cada sesión nueva)

Copiá y pegá este bloque al inicio de cada chat de trabajo junto con el ticket que vas a resolver:

```text
Estoy desarrollando "el-chanchito" (v2), una app personal de finanzas open-source, self-hosted y de un solo dueño por instancia (sin multiusuario ni base compartida).

Arquitectura y stack (decisiones fijas):
- Arquitectura: Monolito Modular (Vertical Slices). Backend en `backend/src/modules/<modulo>/` (models, schemas, domain opcional, repository, service, router) y core compartido en `backend/src/core/`. Frontend espejo en `frontend/src/features/<feature>/` y `frontend/src/shared/`.
- Regla de modularidad: un módulo nunca importa el `repository` ni modifica directo los `models` de otro módulo; solo consume su `service`.
- Backend: Python 3.15+ con `uv`, FastAPI, Pydantic v2, SQLAlchemy 2.0 (síncrono + psycopg 3), Alembic, ruff, mypy (strict) y pytest.
- Base de datos: PostgreSQL 18 (18.7, local con Docker o nube tipo Neon/Supabase vía `.env`), esquema `negocio`, roles de mínimo privilegio (`owner` para migraciones, `app_user` sin DDL para la API). Sin dbt: la analítica se resuelve con consultas/vistas SQL en PostgreSQL.
- Frontend: React + TypeScript + Vite + Tailwind + shadcn/ui + TanStack Query + Recharts/ECharts (PWA instalable), con tipos/cliente generados desde OpenAPI de FastAPI.
- Seguridad: usuario dueño único con hash Argon2id (sin registro público), JWT Access corto + Refresh Token con rotación en cookie HttpOnly (listo también para app móvil futura). Nunca hay tokens estáticos en el frontend.
- Reglas de dominio: dinero siempre en `Decimal` y `NUMERIC(14, 2)` (nunca `float`), zona horaria única `America/Argentina/Buenos_Aires`, identificadores/docstrings/commits en inglés, interfaz/documentación/tablas en español.

Modo de trabajo obligatorio (aprendizaje + estándar de empresa):
1. Trabajamos SOLO el ticket indicado; no adelantes código de otros módulos ni agregues abstracciones innecesarias.
2. Antes de escribir código, explicame en máximo 6 líneas el enfoque, los archivos que vas a crear o modificar y el porqué de cada decisión clave.
3. Escribí código limpio, pequeño y legible; comentá únicamente el *porqué* de decisiones no obvias.
4. Cuando el ticket incluya tests, escribí SOLO 2 o 3 tests semilla usando el patrón AAA (Arrange / Act / Assert) bien explicado, y al final listame qué otros casos borde debería pensar y agregar yo con mi criterio.
5. Después del código, resumime brevemente qué hace cada pieza nueva y dame los pasos exactos para verificar que el ticket quedó bien.
```

---

## 3. Plantilla de ticket propio (estilo Jira / Linear)

Cuando quieras pedir una tarea nueva que no esté en la lista de abajo:

```text
**Contexto:** [pegar Bloque Base + sección relevante de docs/architecture.md]
**Ticket:** [ID y título corto, ej. T3.1 · Módulo de gastos fijos con vigencias]
**Objetivo:** [una sola cosa concreta que debe quedar funcionando]
**Fuera de alcance:** [qué NO tocar en este ticket para mantener el PR chico]
**Criterio de aceptación:** [cómo voy a verificar que funciona]
```

---

## 4. Hoja de ruta de tickets por fase

### Fase 0 · Fundación del repositorio

- **T0.1 · Esqueleto del monorepo y herramientas de calidad**
  > **Objetivo:** crear la estructura inicial `backend/`, `frontend/`, `docs/`, `.gitignore`, `.env.example` y `backend/pyproject.toml` con `uv` (Python 3.15+), FastAPI, SQLAlchemy 2.0, `psycopg[binary]`, Alembic, `pydantic-settings`, `ruff`, `mypy` (strict) y `pytest`.
  > **Criterio de aceptación:** `uv sync`, `uv run ruff check .` y `uv run mypy src` corren sin errores.

- **T0.2 · PostgreSQL local/nube y mínimo privilegio**
  > **Objetivo:** armar `docker-compose.yml` con PostgreSQL (versión fija, volumen persistente, healthcheck y timezone `America/Argentina/Buenos_Aires`), más un script SQL idempotente (`backend/scripts/bootstrap_pg.sql`) que habilite `btree_gist`, cree el esquema `negocio` y configure el rol de aplicación `chanchito_app` sin privilegios DDL. Documentar cómo alternar entre Postgres local y Neon/Supabase cambiando solo `.env`.
  > **Criterio de aceptación:** `docker compose up -d db` levanta sano y un script `check_db.py` confirma que `chanchito_app` puede hacer `SELECT/INSERT` pero falla si intenta `CREATE TABLE`.

- **T0.3 · Núcleo `core/`, Alembic inicial y `/health`**
  > **Objetivo:** implementar `backend/src/core/` (`config.py`, `db.py`, `clock.py`, `money.py`, `months.py`, `errors.py`), configurar Alembic leyendo `MIGRATIONS_DATABASE_URL` y crear `backend/src/main.py` con `GET /health` que verifique conexión a Postgres.
  > **Criterio de aceptación:** `uv run uvicorn main:app --reload` responde `200 {"status": "ok", "database": "ok"}` en `/health` y `uv run alembic current` funciona limpio.

---

### Fase 1 · Autenticación y seguridad (Single-Owner)

- **T1.1 · Cuenta única del dueño y sesiones con Refresh Token**
  > **Objetivo:** crear el módulo `backend/src/modules/auth/` con las tablas `owner_account` y `refresh_sessions` (primera migración de Alembic), helpers de hash con **Argon2id** y un comando CLI `scripts/create_owner.py` para inicializar o rotar la contraseña del dueño sin abrir registro público.
  > **Criterio de aceptación:** la migración sube y baja sin errores, `create_owner.py` crea un único usuario y rechaza crear un segundo.

- **T1.2 · Flujo de Login, Refresh con rotación y protección de `/api/v1`**
  > **Objetivo:** implementar `POST /api/v1/auth/login`, `POST /api/v1/auth/refresh`, `POST /api/v1/auth/logout` y `GET /api/v1/auth/me` con Access JWT corto (15 min) + Refresh Token rotativo en cookie `HttpOnly` (`SameSite=Lax`, `Secure` configurable), rate limiting básico en login y una única dependencia FastAPI aplicada al router `/api/v1`. Incluir **3 tests semilla AAA** (`login exitoso`, `ruta protegida sin token -> 401`, `refresh revocado tras logout -> 401`) y listar casos borde para que yo agregue.
  > **Criterio de aceptación:** los 3 tests pasan con `uv run pytest`, puedo probar login/me/logout desde Swagger y el token no queda expuesto en variables públicas.

---

### Fase 2 · Primer Vertical Slice punta a punta (Backend + Frontend)

- **T2.1 · Módulo `categories` (seed inicial + API)**
  > **Objetivo:** crear `backend/src/modules/categories/` con la tabla `categorias`, migración que carga las 10 categorías iniciales y endpoints `GET /api/v1/categories` y `POST /api/v1/categories`.
  > **Criterio de aceptación:** `alembic upgrade head` carga las 10 categorías y Swagger devuelve la lista autenticada.

- **T2.2 · Módulo `movements` (`ingresos` y `gastos_variables`)**
  > **Objetivo:** crear `backend/src/modules/movements/` con las tablas `ingresos` (ARS/USD, `sueldo/bono/otro`) y `gastos_variables` (fecha por defecto hoy, concepto opcional, categoría y monto positivo), migración de Alembic, `repository`, `service` y `router` (crear, listar por mes, editar y borrar). Incluir **2 tests semilla AAA** sobre validaciones de negocio (monto `<= 0` rechazado y fecha por defecto con timezone ART).
  > **Criterio de aceptación:** CRUD completo verificado en Swagger, `mypy` en verde y tests semilla pasando.

- **T2.3 · Fundación de Frontend (React + TS + Vite + contrato OpenAPI + Login)**
  > **Objetivo:** inicializar `frontend/` con Vite (React + TypeScript), Tailwind CSS, shadcn/ui, TanStack Query y un script `npm run api:gen` que genere tipos y cliente HTTP desde `http://127.0.0.1:8000/openapi.json`. Crear `features/auth/` (pantalla de Login, manejo de sesión y refresh automático ante `401`) y el layout base responsive (sidebar en desktop, navegación inferior en celular).
  > **Criterio de aceptación:** `npm run api:gen` genera tipos sin errores, puedo iniciar y cerrar sesión contra FastAPI local y recargar la página mantiene la sesión vía refresh cookie.

- **T2.4 · Primer flujo completo en UI (Carga rápida + Movimientos del mes)**
  > **Objetivo:** crear `features/dashboard/` (formulario de carga mínima de gasto variable: monto + categoría, fecha hoy editable, concepto opcional, con aviso suave no bloqueante si la fecha elegida es mayor a 1 año atrás o adelante) y `features/movements/` (listado del mes con filtro, edición y borrado). Al guardar un movimiento, TanStack Query invalida y actualiza las vistas al instante sin recargar la página.
  > **Criterio de aceptación:** cargar un gasto en el navegador persiste en PostgreSQL, actualiza la lista al instante y funciona cómodo en vista móvil de DevTools.

---

### Fase 3 · Core financiero completo (módulo por módulo)

- **T3.1 · Módulo `fixed_expenses` (SCD2 sin solapamientos) + UI**
  > **Objetivo:** crear `backend/src/modules/fixed_expenses/` con `gastos_fijos` (ARS/USD, `vigente_desde`, `vigente_hasta`, `EXCLUDE USING gist`), servicio que al actualizar el monto de un gasto vigente cierra la fila anterior y abre la nueva atómicamente, router y pantalla `features/fixed-expenses/`. Incluir **2 tests semilla AAA** (cambio de monto sin solapamiento + intento de solapamiento rechazado con error de dominio claro).
  > **Criterio de aceptación:** cambiar un monto conserva el histórico del mes anterior y refleja el nuevo valor desde la fecha de vigencia.

- **T3.2 · Módulo `installments` (motor puro de cuotas · modo tutor) + UI**
  > **Objetivo:** crear `backend/src/modules/installments/` con `domain.py` puro (precedencia `monto_cuota_real > tasa_interes_pct > sin interés`, reparto exacto de centavos con `divmod`, cálculo de cuota activa en un mes y progreso). Antes de escribir la implementación final, repasemos juntos las reglas y escribamos **3 tests semilla AAA** (sin interés con resto de centavos, con recargo porcentual, fuera de rango/finalizada) + lista de casos borde para que yo agregue. Luego completar tabla `compras_cuotas`, servicio, router y `features/installments/`.
  > **Criterio de aceptación:** la suma de cuotas siempre iguala el total financiado al centavo y la UI muestra cuotas activas y calendario futuro.

- **T3.3 · Módulos `settings` y `rates` (DolarAPI) + UI**
  > **Objetivo:** implementar preferencias (`configuracion`, con `dolar_referencia = mep` por defecto) y cotizaciones (`cotizaciones` con cliente DolarAPI, caché TTL de 5 min, snapshot diario único y fallback a la última cotización guardada si la API falla). Sumar su pantalla en `frontend/src/features/`. *(El módulo `investments` creado originalmente en T3.3 fue eliminado luego por decisión de producto junto con su tabla `negocio.inversiones`.)*
  > **Criterio de aceptación:** si desconecto o simulo error en DolarAPI, el sistema responde con el último snapshot sin romperse.

- **T3.4 · Módulo `analytics` (resumen en vivo + gráficos SQL sin dbt) + Dashboard/Análisis**
  > **Objetivo:** crear `backend/src/modules/analytics/` con consultas/vistas SQL en PostgreSQL (versionadas en Alembic cuando sean vistas) que devuelvan en tiempo real: (1) resumen mensual en vivo (ingresos ARS/USD, fijos, variables, cuotas del mes, total egresos y sobrante), (2) evolución mensual de ahorro ARS/USD, (3) gastos por categoría por mes/año y (4) cuotas comprometidas a futuro. Conectar los KPIs al `dashboard` y construir `features/analytics/` con gráficos claros.
  > **Criterio de aceptación:** registrar un gasto actualiza tanto el saldo del mes como los gráficos al instante, y los totales coinciden con un cálculo manual de verificación.

---

### Fase 4 · Módulos satélite, PWA y Bot de Telegram

- **T4.1 · Módulo `trips` (viajes multimoneda) + UI**
  > **Objetivo:** crear el módulo completamente aislado `backend/src/modules/trips/` (`viajes`, `viaje_items`, `domain.py` con conversión multimoneda y cálculo de ahorro mensual necesario cruzado con la capacidad de ahorro actual) y su espejo `frontend/src/features/trips/`. Incluir **2 tests semilla AAA** sobre `domain.py`.
  > **Criterio de aceptación:** el módulo se suma sin tocar código interno de `movements` ni `installments`, validando que la arquitectura modular escala limpio.


- **T4.2 · Experiencia móvil con PWA instalable**
  > **Objetivo:** configurar `vite-plugin-pwa` (manifest, íconos, nombre, tema, comportamiento standalone) y pulir la vista móvil (botones grandes, teclado numérico en monto, carga de un gasto en menos de 5 segundos).
  > **Criterio de aceptación:** puedo instalar la app en la pantalla de inicio del celular y cargar un gasto real en segundos.

- **T4.3 · Módulo `telegram` (carga rápida y `/saldo`)**
  > **Objetivo:** crear `backend/src/modules/telegram/` con `parser.py` puro (`2500 comida café`, `+500000 sueldo`, `85000 compras 6c zapatillas`, `/saldo`), botones cuando falta categoría, soporte de webhook (nube 24/7 con `X-Telegram-Bot-Api-Secret-Token`) y long-polling (local), restringido a `TELEGRAM_ALLOWED_CHAT_ID`, llamando directamente a los `service` internos. Incluir **3 tests semilla AAA** sobre el parser puro.
  > **Criterio de aceptación:** un mensaje desde mi Telegram guarda el gasto en Postgres, responde con el saldo restante y rechaza cualquier otro `chat_id`.

- **T4.4 · Migración de datos personales `v1 → v2` (pendiente antes de pasar a producción)**
  > **Objetivo:** a partir del esquema vacío de v1 (`pg_dump --schema-only`, sin compartir datos reales), construir un script local de migración que importe los registros históricos de la base personal de Neon al nuevo esquema `negocio` de v2.
  > **Criterio de aceptación:** probado primero con backup local + una rama (*branch*) de Neon, verificando que todos los totales y saldos coinciden al centavo antes de tocar la base personal principal.

---

### Fase 5 · Producción, CI y operación

- **T5.1 · Dockerfiles productivos y `docker-compose.yml` completo**
  > **Objetivo:** escribir `backend/Dockerfile` (multi-stage con `uv`, usuario no-root) y `frontend/Dockerfile` (build Vite + Nginx sirviendo estáticos y haciendo reverse proxy `/api` → `api:8000`), más `docker-compose.yml` unificado (`db`, `api`, `web`).
  > **Criterio de aceptación:** en una carpeta limpia con `.env` completo, `docker compose up --build` levanta toda la aplicación accesible en un solo puerto local.

- **T5.2 · Integración Continua en GitHub Actions**
  > **Objetivo:** crear `.github/workflows/ci.yml` que corra en cada PR: `ruff check`, `ruff format --check`, `mypy`, `alembic check`, `pytest` (contra un Postgres de servicio), y `npm run typecheck` + `npm run build` en frontend.
  > **Criterio de aceptación:** un PR de prueba falla automáticamente si hay un error de tipo o test roto, y pasa en verde cuando está limpio.

- **T5.3 · Operación en nube, backups y alertas**
  > **Objetivo:** documentar en `docs/operacion.md` el despliegue personal en la nube (Neon/Supabase + API + Frontend estático o VPS), script de backups automáticos con retención de los últimos 7 respaldos y prueba de restauración, más alertas mínimas por Telegram ante fallas 5xx o backup fallido.
  > **Criterio de aceptación:** tengo una guía reproducible paso a paso y probé restaurar un backup en una base vacía.

### Pendientes técnicos y hardening detectados en code reviews

- [x] **(T2.4 · UI movimientos)** Agregar aviso suave (no bloqueante) al cargar o editar un movimiento con fecha de más de 1 año atrás o adelante, manteniendo la API abierta al histórico completo (`1900–2100`).
- [x] **(T3.1 / T3.2 · `frontend/src/shared/components/`)** Promover `ConfirmDeleteDialog` desde `features/movements/` a `shared/components/` cuando un segundo módulo (`fixed-expenses` o `installments`) necesite confirmación de borrado.
- [x] **(T3.2 / T3.4 · `frontend/src/shared/components/`)** Promover el selector de mes (`MonthSelector`) a `shared/components/` cuando un tercer módulo (`installments` o `analytics`) necesite navegación mensual.
- [x] **(T3.4 · `frontend/src/app/`)** Sumar un `ErrorBoundary` liviano en la raíz de la aplicación al integrar gráficos externos (Recharts/ECharts) para mostrar un fallback amable ante errores inesperados en runtime.
- [x] **(T3.4b · `modules/rates/service.py`)** Agregar coordinación *singleflight* en `RateTtlCache` (evitando múltiples llamadas simultáneas a DolarAPI y `UPSERT` concurrentes cuando el dashboard dispare en paralelo los 4 endpoints de `/api/v1/analytics/*` con caché fría) y cerrar la transacción de lectura previa antes del I/O HTTP externo.
- [x] **(T5.1 / T5.3 · `core/config.py`)** Exigir `COOKIE_SECURE=true` cuando `APP_ENV=production` para impedir emitir cookies de refresh sin HTTPS.
- [x] **(T5.1 / T5.3 · `core/security.py`)** Acotar el tamaño máximo en memoria o hacer limpieza periódica de claves viejas en `SlidingWindowRateLimiter` antes de exponer la instancia a internet.
- [x] **(T5.1 · `modules/auth/router.py` + Nginx)** Configurar `uvicorn` con `--proxy-headers` y `--forwarded-allow-ips` acotado a la red del proxy Nginx para que `request.client.host` conserve la IP real del cliente en rate limiting y auditoría.
- [x] **(T5.1 · Nginx + PWA)** Servir `sw.js`, `registerSW.js`, `manifest.webmanifest` e `index.html` con `Cache-Control: no-cache` (y caché larga `immutable` solo en `/assets/*`) para que los dispositivos reciban actualizaciones del Service Worker sin quedar atascados en versiones viejas.
- [x] **(T5.2 / T5.3 · UI Login Demo)** Mostrar en la pantalla de Login un recuadro con usuario y contraseña públicos de la **Demo** activado **exclusivamente** por variable de entorno de demo (nunca visible en la instancia Personal ni hardcodeado en producción).
- [x] **(T5.2 / T5.3 · Demo auto-refresh)** Programar un workflow cron en **GitHub Actions** (`schedule`, gratis) que ejecute el reset/re-seed periódico de la base Neon **Demo** (días 1 y 15 de cada mes) leyendo `DEMO_DATABASE_URL` desde GitHub Secrets, sin tocar el `.env` local ni depender de Render Cron Jobs pagos.

### Pendientes y mejoras post-`v1.0.0` *(backlog priorizado, paso a paso)*

#### Infraestructura y Demo
- [x] **(Demo keep-alive · horario laboral)** Agregar endpoint liviano `/live` (sin consultar PostgreSQL para no gastar CU-hours de Neon) proxeado por Nginx y configurar un cron externo gratis (ej. `cron-job.org`) cada 12 min **solo lun–vie 09:00–19:00 ART** (~448 h/mes entre `demo-web` y `demo-api`, dejando ~302 h/mes para la instancia Personal dentro de las 750 h/mes de Render Free) para evitar cold-starts largos a recruiters.

#### Identidad visual, UX/UI y rendimiento frontend
- [x] **(Paleta "rosa chanchito" + PWA)** Reemplazar el verde actual por una paleta **rosa cálido pastel (`#ffe0eb` + tinta `#72113f`) combinada con carbón editorial (`#1f1a1c`)** en botones y barras de categorías, semántica separada (`--income` / `--expense` / `--warning`, WCAG AA/AAA) y actualización de `theme_color` + íconos PWA (`favicon.svg`, `192`, `512`, `maskable`, `apple-touch-icon`).
- [x] **(Tipografía con personalidad)** Reemplazar `system-ui` genérica por una dupla editorial para producto de datos (*Plus Jakarta Sans* variable en títulos + *DM Sans* variable con `tabular-nums` en cuerpo y montos, self-hosted vía `@fontsource-variable` y precacheadas por PWA) para despegarse del look genérico.
- [x] **(Footer en Demo)** Mostrar en la instancia Demo un footer discreto `© 2026 Joaquin Miguel · Privacidad · Uso libre sin fines comerciales` (activado vía `GET /api/v1/auth/demo-hint`, con modal informativo de Privacidad y sin renderizarse en la instancia Personal).
- [x] **(Configuración · interfaz con pestañas)** Organizar `Configuración` en 4 pestañas sincronizadas con `?tab=` (`General`, `Presupuestos`, `Categorías` y `Medios de pago`) con montaje condicional, navegación por teclado y deep-links desde `Inicio`/`Análisis`/`Tarjetas`.
- [x] **(Rendimiento frontend)** Aplicar `lazy()` al resto de las rutas que hoy se empaquetan de forma eager (`FixedExpensesPage`, `MovementsPage`, `TripsPage`, `SettingsPage`; `AnalyticsPage` ya es lazy), separar *vendor chunks* estables con Rolldown (`vendor-react`, `vendor-query`, `vendor-ui` y `vendor-charts` lazy para Recharts, bajando `index.js` de ~561 kB a ~90 kB y `AnalyticsPage` de ~471 kB a ~24 kB), sumar `ErrorBoundary` por ruta ante fallos de chunks y subir `gzip_comp_level` a `5` en `frontend/nginx.conf`.
- [x] **(UX/UI · unificar "Tarjetas y fijos" + tabs compartidas + nav limpia)** Unificar `Tarjetas`, `Gastos fijos` y `Cuotas` en `/cards` (`Tarjetas y fijos`; `Tarjetas` en móvil) con `PageTabs` underline, `SegmentedToggle` y `useUrlTab` compartidos, `MonthSelector` fijo en el header, retiro del calendario duplicado de cuotas (`FutureCalendarCard`), gestión completa de medios de pago (crear, editar, desactivar y reactivar) centralizada en `Tarjetas` (quitando la pestaña redundante de `Configuración`), redirects desde `/fixed-expenses`, `/payment-methods` y `/settings?tab=payment-methods`, sidebar de 6 ítems y barra inferior móvil sin `Viajes` ni ícono huérfano en el header.
- [x] **(UX/UI · armonía visual y KPIs móvil)** Migrar tabs de `Movimientos` a `PageTabs` underline, unificar CTAs primarios en carbón (terracota solo para alertas/excesos), reducir card-itis en `Viajes` y barras de filtros, y calibrar `KpiCard` 2×2 en móvil ARS (manteniendo `Análisis` compacto en una sola pantalla desktop).
- [x] **(UX/UI · carga rápida global, `+` central móvil, mes compartido y scroll-to-top)** Promover carga rápida a modal global `Gasto | Ingreso` accesible desde la sidebar y botón central `+` en barra inferior móvil (`Inicio · Movs. · [ + ] · Tarjetas · Análisis`), persistir el mes seleccionado en sesión entre vistas de consulta y resetear scroll al cambiar de ruta.
- [x] **(UX/UI · toasts de confirmación e `Inicio` interactivo)** Incorporar toasts livianos (`sonner`) al crear/editar/borrar/guardar preferencias y hacer clicables las listas de `Inicio` (editar/eliminar gastos recientes y abrir cronograma de cuotas activas).
- [x] **(Modo privacidad · "ojito")** *(Último escalón)* Agregar toggle en Inicio para ocultar los montos de los 4 KPIs principales (persistido en `localStorage`) al abrir la app en público.
- [ ] **(Auditoría de copy · títulos y subtítulos)** Revisar los textos, subtítulos y descripciones de toda la aplicación para distinguir cuáles realmente aportan contexto útil y cuáles son relleno visual que conviene simplificar o eliminar.

#### Bot de Telegram
- [ ] **(Mensajes de Telegram)** Revisar y mejorar la redacción, tono y formato de las respuestas del bot.
- [ ] **(Comando `/deshacer`)** Permitir revertir el último movimiento cargado por error desde el celular mediante botón inline de confirmación.

#### Funcionalidades de producto *(foco principal: análisis de datos)*
- [x] **(Análisis · bug evolución mensual + filtro cruzado BI)** *(Prioridad alta)* (1) Dejar la ventana de evolución mensual en `6m / 12m` (`6m` por defecto) anclada para que hacer click en un mes resalte ese mes y actualice KPIs/categorías **sin recortar** los meses posteriores; (2) al hacer click en una categoría del gráfico de gastos, resaltarla en rosa atenuando el resto y aplicar filtro cruzado dinámico (`categoria_id` opcional en `/summary` y `/evolution`) sobre todo el tablero de Análisis.
- [x] **(Módulo de tarjetas / medios de pago con resúmenes visuales)** Reordenar o sumar un módulo dedicado para tarjetas y medios de pago (Visa, Mastercard, Mercado Pago, Efectivo) con resumen mensual por tarjeta (fijos + variables + cuotas) y proyección de resúmenes futuros.
- [x] **(Tope de gasto mensual y presupuestos por categoría)** Definir tope de gasto global mensual (para obligarse a ahorrar) y topes por categoría en `ARS`/`USD` (`negocio.presupuestos`, módulo `budgets`), con línea de referencia en gráficos de `Análisis`, proyección de cierre de mes (sin extrapolar fijos/cuotas), margen diario, barra de progreso en `Inicio` / `Análisis` y gestión en `Configuración`.
- [x] **(ABM completo de categorías)** Permitir crear, editar/renombrar y desactivar/reactivar categorías sin romper el histórico de movimientos (`activa` en `negocio.categorias`, `PATCH /api/v1/categories/{id}`, guard de última activa y gestión en `Configuración`).

#### Operación y técnica
- [x] **(Drift OpenAPI ↔ TypeScript en CI)** Agregar un check en `.github/workflows/ci.yml` que falle si cambian los schemas de FastAPI sin regenerar `frontend/src/shared/api/schema.d.ts` (job paralelo `openapi-drift` + `backend/scripts/export_openapi.py` sin levantar Uvicorn ni PostgreSQL).
- [ ] **(Backup automático cifrado en la nube · Google Drive / R2)** Complementar `backup_db.py` subiendo el `.dump` cifrado (ej. GPG) a Google Drive o Cloudflare R2 mediante `rclone` en el cron (sin meter OAuth de Google dentro de FastAPI).

#### Ideas para discutir / backlog largo
- [x] **(Tarjetas · foco crédito, rubros adaptativos y catálogo limpio)** Quitar `transferencia` (unificado bajo `debito` vía migración), enfocar `/cards` en tarjetas de crédito (KPIs `Total en tarjetas`, `Cuotas en tarjetas`, `Fijos en tarjetas`, desglose `Fijos | Cuotas` sumando `1 pago` solo cuando hay variables en crédito, aviso para cuotas sin tarjeta asignada), mover débito/efectivo/sin asignar a sección colapsable secundaria, sumar toggle `Solo tarjetas | Todos` en proyección y agrupar `<optgroup>` en selectores según formulario.
- [x] **(Carga rápida global · sumar compra en cuotas)** Incorporar la opción de compra en cuotas dentro del modal global de carga rápida (`Gasto | Cuotas | Ingreso`, con financiación colapsada por defecto y reutilizando `InstallmentFormFields`), para resolver toda la carga diaria desde cualquier vista y dejar los gastos fijos y la administración de cuotas en `/cards`.
- [ ] **(Acceso rápido biométrico · huella digital / Passkeys)** Evaluar autenticación rápida con biometría del celular (WebAuthn / Passkeys) para ingresar o desbloquear la PWA sin tipear contraseña.
- [ ] **(Viajes · seguimiento de ahorro real)** Evolucionar `Viajes` para trackear mes a mes el ahorro real acumulado contra la meta del viaje e integrarlo al sobrante del ecosistema.
- [ ] **(Análisis · pestañas con gráficos adicionales)** Sumar pestañas en `Análisis` para incorporar nuevos gráficos manteniendo el tablero principal en una sola pantalla desktop sin scroll.
- [ ] **(Gráfico chanchito)** Mejorar el diseño y la visualización del gráfico del chanchito.
- [x] **(Inicio · barras ingresos vs egresos)** Sumar en `Inicio` un gráfico visual compacto de barras (`Ingresos`, `Fijos y cuotas` y `Gasto variable`) respetando el modo privacidad.
- [ ] **(Carga asistida / importación de resúmenes)** A futuro, evaluar importación de resúmenes CSV/PDF de tarjeta o Mercado Pago (descartando scraping bancario frágil por ausencia de Open Banking personal en Argentina).
- *(Descartado por foco: sección de promociones bancarias estilo `cuidaelmango.com`, para no dispersar el foco en análisis de datos personales.)*

---

## 5. Prompts transversales (para usar en cualquier momento)

### Entender cada línea antes de aceptar un cambio
> *"Explicame archivo por archivo qué hace este cambio como si fuéramos compañeros en un code review. Marcame las 3 decisiones de diseño más importantes y qué pasaría si lo hubiéramos escrito distinto."*

### Code Review estilo Senior (antes de hacer merge de un PR)
> *"Revisá este diff contra `docs/architecture.md`. Marcá: (1) violaciones de modularidad, (2) problemas de seguridad o precisión con `Decimal`/fechas, (3) bugs o casos borde sin cubrir y (4) código innecesariamente complejo. Priorizá los 5 hallazgos más importantes sin reescribir todo."*

### Practicar mi criterio de testing
> *"Escribí estos tests para `<módulo>`. Revisalos con criterio de empresa: ¿están probando comportamiento real o detalles de implementación? ¿Qué caso borde peligroso me faltó pensar? No escribas los tests nuevos todavía, solo decime qué escenarios pensarías."*

### Depurar entendiendo la causa raíz
> *"Tengo este error: [pegar traza]. Estaba haciendo [acción]. No me des todavía el parche: primero explicame las 2 causas más probables y qué comando o print puedo usar para confirmar cuál es."*

### Crear un módulo nuevo a futuro (ej. Presupuestos o Metas)
> *"Quiero agregar un módulo nuevo `<nombre>` siguiendo la arquitectura modular de `docs/architecture.md`. Primero diseñemos el modelo de datos, qué servicios existentes necesitaría consumir (sin acoplar repositorios) y partámoslo en 2 o 3 tickets chicos."*
