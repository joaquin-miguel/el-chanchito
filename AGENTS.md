# AGENTS.md — el-chanchito (v2)

Contexto y reglas obligatorias para trabajar en este repositorio.
Especificación completa: `docs/architecture_v2.md`. Hoja de ruta de tickets: `docs/prompt_guide_v2.md`.

---

## 1. Proyecto y arquitectura

**el-chanchito** es un gestor de finanzas personales open-source, self-hosted y de **un solo dueño por instancia** (sin multiusuario ni base de datos compartida).

- **Arquitectura:** Monolito Modular (*Vertical Slices*).
  - Backend: `backend/src/core/` (infraestructura compartida) y `backend/src/modules/<modulo>/` (`models.py`, `schemas.py`, `domain.py` opcional, `repository.py`, `service.py`, `router.py`).
  - Frontend: `frontend/src/shared/` y `frontend/src/features/<feature>/` en espejo con el backend.
- **Regla estricta de modularidad:** un módulo **nunca** importa el `repository.py` ni modifica directamente los `models.py` de otro módulo. Toda interacción entre módulos pasa por su `service.py`.
- **Desacoplamiento:** ningún cliente (web, Telegram o app móvil futura) accede directo a PostgreSQL; todo pasa por la API y la capa de servicios.

## 2. Stack fijo

- **Base de datos:** PostgreSQL 18 (18.7, Docker local o nube vía `.env`), esquema `negocio`, roles de mínimo privilegio (`owner` solo para migraciones Alembic; `app_user` sin DDL para la API). **Sin `dbt`:** la analítica se resuelve en tiempo real con vistas y consultas SQL en `modules/analytics/`.
- **Backend:** Python 3.15+ (`uv`), FastAPI, Pydantic v2, SQLAlchemy 2.0 (síncrono + `psycopg` 3), Alembic, `ruff`, `mypy --strict`, `pytest`.
- **Frontend:** React + TypeScript + Vite, Tailwind CSS, shadcn/ui, TanStack Query, Recharts/ECharts (PWA), con tipos y cliente generados desde OpenAPI de FastAPI.
- **Seguridad:** usuario dueño único (Argon2id, sin registro público), JWT Access corto + Refresh Token con rotación en cookie `HttpOnly` (preparado también para app móvil futura). **Nunca** tokens estáticos en el frontend ni secretos en el repositorio.

## 3. Reglas de dominio y código

- **Dinero:** siempre `Decimal` en Python y `NUMERIC(14, 2)` en PostgreSQL. **`float` está prohibido.**
- **Fechas y hora:** zona horaria explícita `America/Argentina/Buenos_Aires` en todo el sistema; prohibidos los `datetime` naive.
- **Idioma:** código, identificadores, docstrings y commits (Conventional Commits) en **inglés**; interfaz, documentación y nombres de tablas/columnas en **español**.
- **Claves primarias y foráneas:** toda clave primaria incluye el nombre de su entidad en singular (`id_<entidad>`, p. ej. `id_owner_account`, `id_refresh_session`, `id_categoria`, `id_gasto_variable`) y las claves foráneas usan `<entidad>_id` (`owner_account_id`, `categoria_id`).
- **Calidad:** funciones chicas con responsabilidad única, tipado estático estricto, excepciones de dominio explícitas (nunca silenciar errores) y cero números mágicos. Codigo limpio con buenas practicas y comentarios claros.

## 4. Modo de trabajo obligatorio (aprendizaje + criterio de empresa)

1. **Alcance estricto del ticket:** trabajá únicamente en el ticket pedido; no adelantes módulos futuros ni agregues abstracciones no solicitadas.
2. **Plan antes de escribir código:** antes de crear o editar archivos, explicá en máximo 10 líneas el enfoque, los archivos que vas a tocar y el *porqué* de cada decisión clave. Esperá confirmación si el cambio es estructural o tiene alternativas relevantes.
3. **Claridad sobre cada línea:** escribí código simple y legible; comentá solo el *porqué* de decisiones no obvias. Al terminar, resumí qué hace cada pieza nueva y cómo verificarlo con comandos y prueba manual.
4. **Testing mínimo y quirúrgico (solo backend):** solo se testea lógica crítica del backend (dinero, cuotas, vigencias SCD2, parser, auth). Escribí **únicamente 2 o 3 tests semilla** con estructura AAA (*Arrange / Act / Assert*) comentada y listá los casos borde restantes para que el usuario los escriba con su propio criterio. **El frontend no lleva tests automáticos** (se valida con `typecheck`, `lint`, `build` y prueba manual).
5. **Modo tutor cuando se solicite:** si el usuario pide implementar una regla de negocio a mano, no escribas la solución completa; guialo con diseño, casos borde y revisión de su implementación.
6. **Seguridad de datos:** nunca pedir ni pegar secretos reales (`.env`, claves, tokens) ni datos financieros reales; usar siempre datos sintéticos.
7. **Documentación viva por ticket:** al cerrar cada ticket, actualizar la documentación afectada como parte del mismo PR:
   - `docs/operacion.md` cuando se agreguen comandos operativos, scripts CLI, pasos de migración o variables nuevas en `.env.example`.
   - `docs/architecture_v2.md` solo cuando una decisión técnica concrete o ajuste el diseño/esquema de datos.
   - `README.md` cuando cambie el flujo de arranque rápido o de verificación diaria.
