# Brief del proyecto: el-chanchito

Joaquín Miguel · Octubre 2026 · Estado: diseño (previo a codificar)

## 1. Objetivo

Reemplazar la carga manual del Excel de finanzas personales por una app de uso diario (formulario web y bot de Telegram) y un pipeline de datos reproducible. La salida es capacidad de ahorro mensual, cuotas comprometidas a futuro y evolución de inversiones (compra de dólares).

El proyecto tiene doble propósito: herramienta de uso real y pieza de portafolio que muestre ingesta, modelado, transformación con dbt, pruebas, seguridad y operación con Docker.

## 2. Problema actual

- La carga de datos es manual y poco amigable.
- El número de cuota de las compras con tarjeta se actualiza a mano cada mes.
- Al cerrar el mes se conserva solo el total y se borra el detalle, por lo que no hay forma de analizar en qué cambió el gasto.
- No hay proyección visual ni vista de cuotas futuras.

## 3. Alcance del MVP

- Alcance de usuarios: una sola persona por instancia, sin cuentas ni login. Cualquiera puede clonar el repo, completar un `.env` y correr `docker compose up`; los datos de cada usuario quedan en su propia máquina. No hay .exe por ahora.
- Interfaz: una app Streamlit con dos páginas. "Hoy" tiene el formulario de carga e indicadores simples en vivo (cuánto sobra); "Análisis" tiene los gráficos más elaborados. La app usa una API FastAPI, y el bot de Telegram se suma en la Fase 2.
- Carga mínima de un gasto variable: monto y categoría. La fecha lleva el día de hoy por defecto y el concepto es opcional.
- Sin histórico de detalle: se arranca de cero. Los totales mensuales anteriores entran una sola vez como seed de dbt.
- Datos de ejemplo: un seed sintético que se carga en el primer arranque, para probar la app sin datos reales.
- Salidas: capacidad de ahorro (ingresos menos egresos) por mes, calendario de cuotas futuras, evolución en USD y saldo del mes visible al instante después de cada carga.
- Fuera de alcance por ahora: importar PDFs de tarjeta, categorización con IA, multiusuario y hosting propio para terceros.

## 4. Modelo de datos y carga

Cinco tablas en PostgreSQL (Docker local) reemplazan las hojas del Excel. La base genera los ids, así que ya no hace falta una fórmula en la planilla.

| Tabla | Columnas clave | Frecuencia de carga |
| --- | --- | --- |
| ingresos | id, fecha, concepto, tipo (sueldo / bono / otro), monto, moneda | Mensual |
| gastos\_fijos | id, concepto, categoría, monto, vigente\_desde, vigente\_hasta | Rara: una fila nueva por cada cambio de monto |
| gastos\_variables | id, fecha, concepto, categoría, monto | Diaria |
| compras\_cuotas | id, concepto, categoría, monto\_total, cant\_cuotas, mes\_primera\_cuota, tasa\_interes\_pct, monto\_cuota\_real (opcional), fecha\_compra (opcional) | Por compra |
| inversiones | id, fecha, tipo, monto\_ars, monto\_usd, cotización | Ocasional |

Categorías (seed de dbt, 10 como máximo): Vivienda, Servicios, Comida, Transporte, Salud, Salidas y ocio, Suscripciones, Compras, Educación y Otros. Las inversiones van en su propia tabla.

## 5. Flujo de uso

1. Cada gasto se carga desde la página Hoy de Streamlit (hoy desde la compu; con Telegram, también desde el celular).
2. La capa de servicio valida con Pydantic y escribe en PostgreSQL. Después de cada carga se muestra el saldo del mes con una consulta SQL liviana, sin correr dbt.
3. Fijos y cuotas se definen una sola vez; el código genera los movimientos de cada mes.
4. Para el análisis profundo, `dbt build` corre modelos y tests sobre la base. Si un test falla, se detiene y avisa.
5. Un servicio de backups genera copias periódicas de la base y conserva las últimas 7.
6. El dashboard lee los marts.
7. Ya no se borra el detalle al cerrar el mes: queda en la base.

## 6. Decisiones tomadas

| Tema | Decisión |
| --- | --- |
| Arquitectura | API FastAPI (backend, capa de servicio) con dos clientes: interfaz Streamlit y bot de Telegram; la interfaz queda desacoplada y se puede reemplazar sin tocar la lógica |
| Interfaz | Streamlit multipágina: "Hoy" (formulario de carga e indicadores en vivo) y "Análisis" (gráficos sobre los marts) |
| Uso | Hoy se carga desde la compu; con Telegram, mitad celular y mitad compu |
| Distribución | Self-hosted con Docker Compose (servicios db, api, app y bot, configuración por `.env`); sin .exe por ahora. Ritmo: Postgres en Docker desde el día 1, código local con uv, Dockerfiles de api y app durante la Fase 1 y compose completo probado desde cero antes de cerrar la fase |
| Usuarios | Una sola persona por instancia, sin login ni multiusuario. La API se protege con un token (API key enviada como Bearer, definida en el .env), aislado en un único punto del código para poder evolucionar a otro esquema más adelante |
| Entorno de Python | uv con Python 3.12 fijado: entorno y dependencias en `pyproject.toml`, con versiones exactas en `uv.lock` |
| Histórico | Arrancar de cero + seed con totales mensuales |
| Cuotas | Se guardan monto total, cantidad de cuotas, mes de impacto de la primera cuota (el mes en que aparece en el resumen de la tarjeta) y tasa de interés como recargo total sobre el monto (0 = sin interés), con la opción de informar el monto real de cada cuota; el número de cuota se calcula |
| Gastos fijos | Tabla de vigencias: cada cambio de monto es una fila nueva con vigente\_desde |
| Medio de pago | No se registra: efectivo y tarjeta se tratan igual |
| Identificación de filas | Id generado por la base |
| Configuración | Secretos en `.env`; preferencias del usuario (por ejemplo, la cotización de referencia, MEP por defecto) en la tabla `configuracion` |
| Base operativa | PostgreSQL estándar, elegida con la variable DATABASE\_URL del .env: Postgres local en Docker por defecto (desarrollo, tests y quienes clonen el repo) y cualquier Postgres compatible (por ejemplo, Neon o Supabase) como alternativa; separada de la capa analítica (DuckDB admite un solo escritor a la vez); el esquema evoluciona con migraciones versionadas de Alembic; la aplicación accede a la base con SQLAlchemy 2.0, detrás de una capa de repositorios, en modo síncrono con psycopg 3 |
| Transformación | dbt sobre PostgreSQL (dbt-postgres) en la Fase 1; staging, intermediate y marts |
| Categorías | 10 como máximo, en un seed de dbt (Vivienda, Servicios, Comida, Transporte, Salud, Salidas y ocio, Suscripciones, Compras, Otros)|
| Calidad | Pydantic, tests de dbt, pytest, ruff, mypy |

## 7. Arquitectura

Streamlit (páginas Hoy y Análisis) y bot de Telegram > API FastAPI (capa de servicio con Pydantic) > PostgreSQL > dbt > marts > página Análisis

- API y capa de servicio: FastAPI expone los endpoints (registrar gasto, resumen del mes) y una función única (`registrar_gasto`) que usan todas las puertas de entrada, con validaciones en un solo lugar.
- staging: limpieza y tipado de cada tabla.
- intermediate: cronograma de cuotas y expansión de gastos fijos por mes.
- marts: movimientos mensuales unificados, capacidad de ahorro y cuotas comprometidas.
- Tests de dbt: not\_null, unique, accepted\_values y un test propio (la suma de las cuotas de una compra iguala su monto total).

## 8. Hoja de ruta

**Fase 1, MVP local.** Primer entregable: `docker-compose.yml` con PostgreSQL. Después, esquema de las cinco tablas, API FastAPI con capa de servicio y Pydantic, página Hoy de Streamlit (formulario y saldo del mes en vivo), datos de ejemplo y modelos dbt (cuotas, fijos, capacidad de ahorro).

**Fase 2, estándar profesional.** Página Análisis de Streamlit con gráficos sobre los marts, bot de Telegram, integración de cotizaciones por API, módulo de viajes, tests, CI en GitHub Actions y datos sintéticos para el repo público.

**Fase 3, operación y robustez.** Dockerfiles de la API y la app, compose completo probado desde cero, servicio de backups con retención de 7 respaldos, alertas por Telegram, roles de mínimo privilegio en la base y revisión de seguridad. El hosting continuo es opcional y queda como posibilidad a futuro.

**Hosting continuo (opcional, a futuro).** Mientras la app corre en la compu, el bot funciona solo con la compu encendida: Telegram guarda los mensajes pendientes hasta 24 horas, y la fecha de cada gasto se toma del mensaje y no del momento en que se procesa. Si más adelante se quiere tener todo siempre disponible, las opciones son un VPS económico corriendo el mismo docker compose o un equipo propio siempre encendido; se evaluará en su momento. Convertirlo en un servicio para terceros (multiusuario, cuentas, privacidad de datos financieros) queda fuera del alcance. El terreno queda preparado con una API desacoplada, autenticación por token en un solo punto, configuración por variables de entorno, Docker y base de datos configurable.

## 9. Cómo se presenta en portafolio

- El repo público usa solo datos sintéticos; los datos reales quedan en una carpeta ignorada por git.
- README con el problema en dos líneas, captura del dashboard, diagrama de arquitectura, sección de decisiones técnicas y arranque con `docker compose up` y datos de ejemplo.
- Puntos a destacar en entrevista: modelado de cuotas con tests, ingesta idempotente, capas de dbt con documentación y linaje, empaquetado reproducible con Docker Compose, datos que no salen de la máquina del usuario y backups automáticos con alertas por Telegram.

## 10. Pendientes

- Ninguno por ahora. Las decisiones nuevas se registran en la tabla de decisiones.

## 11. Módulos propuestos (en definición)

**Cotizaciones por API.** Integración con DolarAPI (dólar oficial, blue, MEP, CCL y tarjeta; euro, real y otras monedas) para ver las cotizaciones en tiempo real. La app guarda una foto diaria por tipo de cotización en una tabla `cotizaciones` para construir un histórico, usa un caché de pocos minutos para no llamar a la API en cada pantalla y, si la API falla, muestra la última cotización guardada. Guardar solo una foto diaria cuida el límite de almacenamiento gratuito de la base. Sirve para valuar el ahorro en dólares con una cotización de referencia configurable (MEP por defecto) y para convertir los gastos de viajes.

**Viajes.** Módulo aparte del gasto personal, para planificar un viaje con presupuesto por categoría: pasaje, hospedaje, comida, transporte, actividades y otros. Cada viaje tiene destino, fechas, moneda y presupuesto; cada ítem tiene estado (estimado, reservado o pagado). El valor central es cruzarlo con la capacidad de ahorro: cuánto hay que ahorrar por mes para llegar al costo estimado. Se ubica en la Fase 2 y se mantiene separado en el modelo para no afectar el MVP.

**Bot de Telegram (diseño acordado, Fase 2).** Los mensajes siguen una sintaxis mínima: monto y categoría son lo obligatorio. Ejemplos: `2500 comida` (gasto simple), `2500 comida café con Pablo` (con concepto), `+500000 sueldo` (el `+` marca un ingreso), `85000 compras 6c zapatillas` (6 cuotas; con interés, `6c 20%`) y `/saldo` (cuánto sobra en el mes). Los atajos de categoría (por ejemplo, `super` o `cena` para Comida) viven en una tabla ampliable. Si falta la categoría o es ambigua, el bot responde con botones tocables en lugar de rechazar el mensaje, y confirma cada carga con una línea que incluye lo que queda del mes. Los comandos se pueden modificar o ampliar con el tiempo.

**Estado:** ambos módulos están propuestos; faltan decisiones de diseño (cómo se modelan los ítems de un viaje y si un viaje puede vincularse con compras en cuotas).

## 12. Plan de arranque (Día 1)

1. Crear el repositorio `el-chanchito` en GitHub, con un README inicial, `.gitignore` (que incluya `.env` y la carpeta de datos reales) y licencia.
2. Inicializar el proyecto con uv (`pyproject.toml`) y crear la estructura de carpetas base: `src/`, `tests/`, `dbt/` y `docs/`. Guardar este brief en `docs/`.
3. Crear el `docker-compose.yml` con PostgreSQL, un volumen persistente y un script de inicialización que crea el usuario de la aplicación, más un `.env.example`. Verificar que la base levanta y que se puede conectar.
4. Configurar Alembic y escribir el esquema como primera migración: las cinco tablas del modelo de datos más `configuracion`, y cargar las 10 categorías como seed.
5. Escribir a mano la función de cálculo de cuotas, con tests en pytest para estos casos: sin interés, con interés, cambio de año, cuota finalizada y redondeo a centavos (la suma de las cuotas da exactamente el total).

**Criterio de cierre del Día 1:** Postgres levanta con un solo comando, las tablas existen y los tests de cuotas pasan.

## 13. Seguridad, backups y alertas

**Base de datos.** En su primer arranque, el contenedor de Postgres ejecuta un script de inicialización que crea roles de mínimo privilegio: uno para la aplicación (lectura y escritura solo sobre el esquema operativo, sin permisos de superusuario), otro para dbt (lectura del esquema operativo y control del esquema analítico) y el usuario administrador reservado para mantenimiento. La aplicación nunca usa el usuario postgres. El puerto de la base no se publica fuera de la máquina (solo la red interna de Docker o localhost), las contraseñas salen del .env, la imagen tiene versión fija y todas las consultas son parametrizadas.

**API y secretos.** Token de acceso validado en un único punto; .env fuera de git, con detección de secretos antes de cada commit; CORS cerrado; validación de entradas con Pydantic; bot de Telegram restringido a un único chat ID; contenedores sin privilegios de root; dependencias fijadas en uv.lock y auditadas periódicamente.

**Backups.** Un servicio del compose genera copias periódicas de la base y conserva los últimos 7 respaldos. Se retienen por cantidad y no por fecha, para que una racha con la compu apagada no borre todas las copias. Se guardan en una carpeta de la máquina fuera del volumen de la base, y se prueba restaurar al menos una vez para confirmar que sirven.

**Alertas.** Las fallas relevantes (backup fallido, errores 5xx de la API, tests de dbt que fallan, base inaccesible, API de cotizaciones caída varias veces seguidas) envían un mensaje por Telegram al chat del dueño, sin datos sensibles y con límite de frecuencia para evitar spam. Funciona mientras el sistema esté corriendo, haya o no hosting.

**Observabilidad básica.** Logs estructurados y un endpoint de salud (health) que el compose usa para saber si cada servicio está sano.

## 14. Buenas prácticas de GitHub y de código

**Control de versiones.**

- Commits pequeños y atómicos, con Conventional Commits (`feat:`, `fix:`, `docs:`, `test:`, `chore:`).
- La rama `main` siempre estable y protegida; una rama corta por tarea (por ejemplo, `feat/cuotas`) y Pull Request aunque se trabaje solo, con descripción y lista de verificación.
- Integración continua en GitHub Actions: ruff, mypy, pytest y dbt build en cada Pull Request; `main` solo recibe cambios con la integración en verde.
- Versiones con etiquetas semánticas (por ejemplo, `v0.1.0`) al cerrar cada fase.
- Nunca se versionan secretos ni datos reales; si ocurre un error, se rota el secreto de inmediato.

**Archivos del repositorio.** README, LICENSE (MIT), `.gitignore`, `.env.example`, plantilla de Pull Request, notas cortas de decisiones en `docs/`, Dependabot y detección de secretos activados, y pre-commit con las verificaciones locales. Los issues de GitHub sirven como backlog.

**Código limpio.**

- Nombres que expresan intención; funciones pequeñas con una sola responsabilidad; sin números mágicos (constantes o configuración).
- Lógica de negocio separada de la entrada y salida: la API, Streamlit y el bot no contienen reglas, solo llaman a la capa de servicio. Los cálculos (como las cuotas) son funciones puras, fáciles de testear.
- Los montos se manejan con Decimal en Python y NUMERIC en Postgres, nunca con float.
- Las fechas usan una zona horaria explícita (America/Argentina/Buenos\_Aires) en todo el sistema.
- Errores explícitos con excepciones propias del dominio; no se silencian excepciones.
- Tipado estático y modelos Pydantic en los bordes del sistema.
- Los comentarios explican el porqué, no el qué; docstrings en las funciones públicas.
- Tests con estructura preparar-ejecutar-verificar, centrados en comportamiento; DRY con criterio y sin construir lo que todavía no se necesita.
- Logging con niveles y sin datos sensibles.

**Idioma.** Los identificadores, los commits y los docstrings van en inglés; la interfaz, el bot y la documentación van en español. Un glosario en `docs/` fija la traducción de los términos del dominio (por ejemplo, cuota → installment, gasto fijo → fixed expense).

**Actualización de versiones.** La versión de Python vive en un único lugar (`.python-version`), de donde la leen el Dockerfile y la integración continua; Dependabot propone las actualizaciones de dependencias como Pull Requests y los tests son la red de seguridad. La versión de PostgreSQL se fija en una sola variable del `.env`. Una actualización menor se resuelve cambiando la etiqueta de la imagen y reiniciando. Una actualización mayor sigue un procedimiento documentado en `docs/`: backup lógico, prueba de restauración, base nueva con la versión nueva, restauración, verificación con `dbt build` y los tests, y el volumen anterior se conserva hasta confirmar que todo funciona. El esquema se puede reconstruir desde cero con las migraciones versionadas de Alembic, para que ninguna actualización dependa de datos que no se puedan recrear.

## 15. Backlog (fuera del alcance actual)

Ideas anotadas para después del MVP, ordenadas por prioridad. No entran al alcance hasta que la app se use a diario.

1. Presupuesto por categoría con alertas por Telegram (por ejemplo, al llegar al 80% del tope).
2. Metas de ahorro: generalizar el módulo de viajes a cualquier meta (viaje, compu, fondo de emergencia), con el cálculo de cuánto ahorrar por mes.
3. Proyección de ahorro a 6 o 12 meses, descontando las cuotas comprometidas.
4. Ahorro real ajustado por inflación (serie del INDEC).
5. Resumen mensual automático por Telegram (con una tarea programada).
6. Categorización con IA (Gemini) a partir del concepto del gasto.
7. Detección de suscripciones olvidadas a partir de gastos recurrentes.
8. Interfaz móvil: primero una web adaptable (PWA) y, si hay entusiasmo, una app con Flet o Flutter, como cliente de la misma API.
