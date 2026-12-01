# Operación, backups y despliegue

Guía concisa para operar **el-chanchito** en modo demo (portfolio) o en una instancia personal
privada.

---

## 1. Perfiles de Docker Compose

```bash
# Uso diario (Postgres 18.7 + migraciones + API + Streamlit + backups diarios)
docker compose up --build -d

# Demo de portfolio sobre base vacía (carga 6 meses sintéticos + dbt build)
docker compose --profile demo up --build -d

# Perfiles opcionales
docker compose --profile bot up -d     # Bot de Telegram (requiere TELEGRAM_* en .env)
docker compose --profile tools up -d   # Adminer en http://127.0.0.1:8040
```

---

## 2. Backups automáticos y prueba de restauración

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

## 3. Activar el Bot de Telegram y alertas

1. Creá tu bot con **`@BotFather`** (`/newbot`) para obtener `TELEGRAM_BOT_TOKEN`.
2. Mandale `/start` a tu bot y consultá tu `chat_id` numérico en
   `https://api.telegram.org/bot<TOKEN>/getUpdates`.
3. Cargá `TELEGRAM_BOT_TOKEN` y `TELEGRAM_ALLOWED_CHAT_ID` en `.env` (nunca en git) y levantá el
   perfil `--profile bot` (o `uv run python -m bot.main`).

El bot solo acepta tu `chat_id`, habla exclusivamente con FastAPI y únicamente permite cargar
movimientos y consultar `/saldo` (edición y borrado son exclusivos de la web).

---

## 4. Seguridad para instancia personal vs. demo pública

- **Demo pública (portfolio):** se despliega con datos sintéticos (`scripts/seed_demo.py`) y un
  `.env` independiente.
- **Instancia personal:** todos los puertos de `docker-compose.yml` escuchan únicamente en
  `127.0.0.1`. Para acceder desde el celular fuera de casa, colocar delante una capa de acceso
  privado con **HTTPS obligatorio** (por ejemplo, **Tailscale** o **Cloudflare Tunnel + Cloudflare
  Access**).
