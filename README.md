<p align="center">
  <img src="frontend/public/logo-chanchito.png" alt="Logo de el-chanchito" width="110" />
</p>

<h1 align="center">el-chanchito</h1>

<p align="center">
  <strong>Gestor de finanzas personales open-source, self-hosted y de un solo dueño por instancia.</strong><br />
  Pensado para reemplazar la planilla de Excel y llevar el control real de tus gastos, cuotas, tarjetas y viajes desde cualquier lugar del mundo.
</p>

<p align="center">
  <a href="https://el-chanchito-demo-web.onrender.com"><strong>Probar Demo en vivo</strong></a> ·
  <a href="docs/implementacion-y-uso.md"><strong>Cómo implementarlo y usarlo</strong></a> ·
  <a href="docs/arquitectura.md"><strong>Documentación técnica</strong></a>
</p>

---

## Probá la Demo en vivo

Podés recorrer la aplicación completa sin instalar nada en:

👉 **[https://el-chanchito-demo-web.onrender.com](https://el-chanchito-demo-web.onrender.com)**

- Las credenciales de acceso aparecen directamente en la pantalla de inicio de sesión.
- Corre con **8 meses de datos sintéticos** que se reinician automáticamente los días **1 y 15 de cada mes**, así que podés cargar, editar y probar todo libremente.
- Como la demo está alojada en un plan gratuito, si estuvo inactiva puede demorar **entre 30 y 60 segundos** en despertar la primera vez.

---

## ¿Por qué existe el-chanchito?

Este es un proyecto personal nacido de una necesidad concreta: **dejar atrás la planilla de Excel** donde anotaba mis finanzas y tener una herramienta propia para cargar y seguir mis gastos reales desde cualquier parte del mundo —en la compu, en el celular o desde Telegram— sin depender de apps cerradas, suscripciones ni regalar mis datos financieros a terceros.

Con el tiempo terminó tomando forma de aplicación completa pensada específicamente para cómo se manejan las finanzas personales en el día a día (sobre todo en un contexto bimonetario y con compras en cuotas): rápida para anotar un café en 5 segundos, pero lo suficientemente prolija como para proyectar resúmenes de tarjeta, cuidar un presupuesto mensual y ver con claridad cuánto ahorrás de verdad cada mes.

---

## Capturas de la aplicación

> **Próximamente:** esta sección está lista para sumar capturas reales de la app. Para agregarlas, guardá las imágenes en `docs/screenshots/` y descomentá el bloque de abajo.

<!--
| Inicio (resumen mensual y modo privacidad) | Tarjetas, fijos y cuotas |
| --- | --- |
| ![Inicio](docs/screenshots/inicio.png) | ![Tarjetas y fijos](docs/screenshots/tarjetas-y-fijos.png) |

| Análisis interactivo con filtro cruzado | Experiencia móvil (PWA) |
| --- | --- |
| ![Análisis](docs/screenshots/analisis.png) | ![Vista móvil](docs/screenshots/movil-pwa.png) |
-->

---

## ¿Qué podés hacer con la app?

- **Panel de Inicio en vivo:** resumí tu mes de un vistazo con KPIs de ingresos, gastos fijos y cuotas, gastos variables y sobrante; incluye barra de distribución según tus reglas (por defecto `40% / 40% / 20%`), gráfico compacto de ingresos vs. egresos, progreso de tu tope mensual, listas interactivas de gastos recientes y cuotas activas, y un **modo privacidad ("ojito")** para ocultar los montos si abrís la app en público.
- **Carga rápida desde cualquier pantalla:** desde el botón `+` central en el celular (o el botón en la barra lateral en escritorio) podés registrar un **gasto variable**, una **compra en cuotas** o un **ingreso** en segundos, sin navegar por menús.
- **Movimientos del mes:** listado completo de ingresos (`ARS` / `USD`) y gastos variables con búsqueda, filtros por categoría o medio de pago, edición y borrado.
- **Tarjetas, gastos fijos y cuotas unificados:**
  - **Medios de pago y tarjetas:** resumen mensual por tarjeta (combinando fijos, cuotas y consumos en 1 pago) y **proyección de resúmenes futuros** hasta 24 meses.
  - **Gastos fijos con historial de vigencias:** cuando cambia el valor de un alquiler, prepaga o servicio, registrás la nueva vigencia y **los meses anteriores conservan exactamente lo que pagaste en su momento**.
  - **Compras en cuotas:** soporta compras sin interés, con recargo porcentual o con valor de cuota real; calcula el cronograma al centavo y muestra el avance mes a mes.
- **Análisis interactivo:** evolución mensual (`6m` / `12m`), desglose de gastos por categoría y **filtro cruzado dinámico** —hacés clic en una categoría o en un mes del gráfico y todo el tablero se actualiza al instante.
- **Presupuestos y topes de gasto:** definí un tope global mensual (para obligarte a ahorrar) y topes por categoría en `ARS` o `USD`, con alertas por umbral, margen diario disponible y una **proyección de cierre de mes** que extrapola tus variables sin inflar los fijos ni cuotas ya comprometidos.
- **Viajes multimoneda:** planificador separado de tus gastos diarios para presupuestar viajes en `ARS`, `USD`, `EUR`, `BRL`, `CLP` o `UYU` (separando *estimado*, *reservado* y *pagado*) y saber cuánto deberías ahorrar por mes según tu capacidad de ahorro real.
- **Cotizaciones USD automáticas:** toma el dólar **MEP** u **Oficial** desde DolarAPI, guarda un snapshot diario y valúa cada mes pasado con la cotización de cierre de *ese* mes (no con el dólar de hoy). Si la API externa falla, sigue funcionando usando el último valor guardado.
- **PWA instalable + Bot de Telegram opcional:** podés instalarla en la pantalla de inicio del celular como una app más y, si querés, conectar tu propio bot de Telegram para anotar gastos escribiendo algo tan simple como `2500 comida café` o consultar `/saldo`.

---

## El por qué de las decisiones

| Decisión | Por qué está hecho así |
| --- | --- |
| **Un solo dueño por instancia (sin multiusuario)** | No hay registro público ni base de datos compartida. Cada persona despliega su propia instancia y mantiene el **100% de control y privacidad** sobre sus datos financieros. |
| **100% self-hosted y portátil** | Levanta en tu computadora con un comando de Docker o en la nube gratis (Render + Neon) cambiando únicamente las variables de `.env`. |
| **Realidad bimonetaria (`ARS` + `USD`) y cuotas exactas** | Pensado para convivir con gastos/ingresos en pesos y dólares, cuotas con o sin interés y precios de abonos que cambian durante el año sin romper el histórico. |
| **Precisión monetaria estricta** | Toda la aritmética de plata trabaja con `Decimal` y `NUMERIC(14, 2)` en PostgreSQL (nunca `float`) y con zona horaria única `America/Argentina/Buenos_Aires`. |
| **Sin scraping bancario ni servicios pagos obligatorios** | En vez de depender de integraciones bancarias frágiles que se rompen cada semana, prioriza una carga manual ultra rápida (PWA + Telegram) y datos 100% tuyos. |

---

## Stack en resumen

- **Frontend:** React 19, TypeScript, Vite (PWA instalable), Tailwind CSS, shadcn/ui, TanStack Query, Recharts y cliente tipado generado automáticamente desde OpenAPI.
- **Backend:** Python 3.15 (`uv`), FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic y autenticación segura con Argon2id + JWT/Refresh rotativo en cookie `HttpOnly`.
- **Base de datos:** PostgreSQL 18.7 (esquema `negocio`, roles de mínimo privilegio y vistas SQL nativas para analítica en tiempo real).
- **Infraestructura y calidad:** Docker Compose + Nginx (reverse proxy *same-origin*), GitHub Actions (`ruff`, `mypy --strict`, `pytest`, `alembic check`, `tsc`, `eslint` y chequeo de drift OpenAPI ↔ TypeScript).

---

## Documentación del proyecto

- **[Guía de implementación y uso (`docs/implementacion-y-uso.md`)](docs/implementacion-y-uso.md):** paso a paso para clonar el repositorio, levantar tu propia instancia (en local con Docker o en la nube gratis con Render + Neon), usar la app en el día a día, configurar el bot de Telegram y gestionar backups.
- **[Arquitectura y documentación técnica (`docs/arquitectura.md`)](docs/arquitectura.md):** diseño del monolito modular, diagrama de componentes, modelo de datos en PostgreSQL, reglas de negocio, medidas de seguridad, contrato OpenAPI ↔ TypeScript e Integración Continua.

---

## Licencia

Distribuido bajo licencia **MIT**. Consultá [LICENSE](LICENSE) para más detalles.
