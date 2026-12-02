# Operación, backups y despliegue

Guía concisa para operar **el-chanchito** en uso local personal, con imágenes precompiladas en
GHCR o en una demo pública gratuita de portfolio.

---

## 1. Docker Compose e imágenes precompiladas (GHCR)

Cada `push` a `main` y cada tag `v*.*.*` publica automáticamente en **GitHub Container Registry**
las imágenes `api`, `app` y `bot` (`ghcr.io/joaquin-miguel/el-chanchito-*`).

```bash
# Bajar imágenes precompiladas sin compilar localmente (cualquier máquina)
docker compose pull && docker compose up -d

# Compilar localmente al desarrollar cambios
docker compose up --build -d

# Demo de portfolio local sobre base vacía (6 meses sintéticos + dbt build)
docker compose --profile demo up --build -d

# Perfiles opcionales
docker compose --profile bot up -d     # Bot de Telegram (requiere TELEGRAM_* en .env)
docker compose --profile tools up -d   # Adminer en http://127.0.0.1:8040
```

> Si la primera publicación en GHCR queda privada por defecto, pasá la visibilidad de los 3
> paquetes a **Public** en GitHub → *Packages* para permitir `docker compose pull` sin login.

---

## 2. Demo pública gratuita (Neon + Render + Streamlit Cloud)

Arquitectura aislada de tu base personal, con actualización automática en cada merge a `main` y
reinicio semanal de los datos sintéticos (lunes 03:00 ART):

1. **Base de datos en Neon (PostgreSQL gratis):**
   - Creá un proyecto en [Neon](https://neon.tech) y copiá la **connection string directa**
     *(sin `-pooler` en el host, para que admita `timezone=America/Argentina/Buenos_Aires` y
     Alembic)*.
2. **Sincronización automática de esquemas, seed y dbt (GitHub Actions):**
   - En GitHub → *Settings → Secrets and variables → Actions*, agregá el secreto
     `DEMO_DATABASE_URL` con la URL directa de Neon.
   - Ejecutá manualmente el workflow **Sync Cloud Demo (Neon + dbt)** una primera vez: crea
     `btree_gist`, los esquemas `negocio` y `analytics`, corre Alembic, carga 6 meses sintéticos
     (ARS + USD + viaje) y ejecuta `dbt build`.
3. **API FastAPI en Render (plan gratis):**
   - En [Render](https://render.com) → *New → Blueprint*, conectá el repo (`render.yaml`).
   - Cargá los 3 secretos solicitados:
     - `DATABASE_URL`: la URL directa de Neon cambiando el prefijo `postgresql://` por
       `postgresql+psycopg://`.
     - `MIGRATIONS_DATABASE_URL`: mismo valor que `DATABASE_URL`.
     - `API_TOKEN`: un token largo exclusivo para la demo (distinto al local).
   - Al arrancar, el contenedor ejecuta `alembic upgrade head` automáticamente antes de `uvicorn`.
4. **Frontend en Streamlit Community Cloud (plan gratis):**
   - En [share.streamlit.io](https://share.streamlit.io) → *New app*, apuntá a rama `main` y
     archivo principal `src/app/main.py` (Python **3.12**; instala dependencias desde `uv.lock`).
   - En *Advanced settings → Secrets*, pegá solo estas 4 líneas (sin credenciales de PostgreSQL):
     ```toml
     API_BASE_URL = "https://<tu-servicio>.onrender.com"
     API_TOKEN = "<el-mismo-token-de-render>"
     API_TIMEOUT_SECONDS = 60
     DEMO_MODE = true
     ```

---

## 3. Backups automáticos y prueba de restauración (instancia personal)

El contenedor `backup` respalda automáticamente el esquema `negocio` cada 24 h (con el rol
no-superusuario `chanchito_migrator`), verifica cada archivo con `pg_restore --list` y conserva
los últimos **7 respaldos** en `data/private/backups/` (ignorado por git, permisos `600`).

```bash
# Disparar un respaldo manual ahora
docker compose exec backup /scripts/backup.sh

# Probar restauración real en base temporal (NO toca la base productiva)
bash -c 'set -a && source .env && set +a && \
  docker compose run --rm \
    -e POSTGRES_USER="$POSTGRES_USER" \
    -e POSTGRES_PASSWORD="$POSTGRES_PASSWORD" \
    backup /scripts/restore.sh --verify'

# Restaurar sobre la base principal (requiere confirmación explícita --yes)
bash -c 'set -a && source .env && set +a && \
  docker compose run --rm \
    -e POSTGRES_USER="$POSTGRES_USER" \
    -e POSTGRES_PASSWORD="$POSTGRES_PASSWORD" \
    -e MIGRATOR_DB_USER="$MIGRATOR_DB_USER" \
    -e APP_DB_USER="$APP_DB_USER" \
    -e DBT_DB_USER="$DBT_DB_USER" \
    backup /scripts/restore.sh --restore /backups/chanchito_YYYYMMDD_HHMMSS.dump --yes'
```

---

## 4. Activar el Bot de Telegram y alertas

1. Creá tu bot con **`@BotFather`** (`/newbot`) para obtener `TELEGRAM_BOT_TOKEN`.
2. Mandale `/start` a tu bot y consultá tu `chat_id` numérico en
   `https://api.telegram.org/bot<TOKEN>/getUpdates`.
3. Cargá `TELEGRAM_BOT_TOKEN` y `TELEGRAM_ALLOWED_CHAT_ID` en `.env` (nunca en git) y levantá el
   perfil `--profile bot` (o `uv run python -m bot.main`).

El bot solo acepta tu `chat_id`, habla exclusivamente con FastAPI y únicamente permite cargar
movimientos y consultar `/saldo` (edición y borrado son exclusivos de la web).

---

## 5. Seguridad para instancia personal vs. demo pública

- **Demo pública (portfolio):** usa base Neon dedicada con datos sintéticos (`scripts/seed_demo.py`)
  y `DEMO_MODE=true`. El reinicio (`scripts/reset_demo.py`) exige doble candado
  (`ALLOW_DEMO_RESET=true` + `--confirm-reset-demo`).
- **Instancia personal:** todos los puertos de `docker-compose.yml` escuchan únicamente en
  `127.0.0.1`. Para acceder desde el celular fuera de casa, colocar delante una capa de acceso
  privado con **HTTPS obligatorio** (por ejemplo, **Tailscale** o **Cloudflare Tunnel + Cloudflare
  Access**).
