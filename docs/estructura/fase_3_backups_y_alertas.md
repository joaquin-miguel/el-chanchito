# Fase 3 · Backups automáticos, prueba de restauración y alertas

Guía paso a paso de lo implementado en el **Paso 16** (`feat/backups-and-alerts`): respaldos
diarios verificados de PostgreSQL con retención de 7 copias, restauración de prueba sin tocar tu
base real y alertas operativas por Telegram.

---

## 1. Qué archivos se agregaron o actualizaron

| Archivo | Qué hace |
| --- | --- |
| `docker/backup/Dockerfile` | Imagen liviana basada en `postgres:18.7-alpine` (misma versión exacta de `pg_dump`/`pg_restore` que el servidor) + `curl`, `tzdata` y `su-exec` |
| `docker/backup/entrypoint.sh` | Baja privilegios al UID/GID dueño de `/backups` (sin correr el loop como `root`) y ejecuta el backup cada `BACKUP_INTERVAL_HOURS` (default `24` h) |
| `docker/backup/backup.sh` | Ejecuta `pg_dump` comprimido del esquema `negocio` como `chanchito_migrator` (sin superusuario), verifica integridad con `pg_restore --list`, aplica retención de 7 copias y envía alerta por Telegram si falla |
| `docker/backup/restore.sh` | Permite verificar una restauración en base temporal (`--verify`, 100 % seguro) o restaurar sobre `chanchito` con confirmación explícita (`--restore <archivo> --yes`) |
| `docker-compose.yml` + `.env.example` | Suma el servicio `backup` (`restart: unless-stopped`) montando `./data/private/backups:/backups` |
| `src/core/alerts.py` + `scripts/send_alert.py` | Helper reutilizable de alertas operativas por Telegram HTTPS + CLI con modo `--dry-run` |
| `tests/core/test_alerts.py` | 4 tests unitarios sobre envío simulado, omisión limpia sin token, manejo de fallas sin filtrar secretos y formato |

---

## 2. Qué protege cada medida de seguridad

| Medida | Qué riesgo mitiga |
| --- | --- |
| **Rol `chanchito_migrator` en `backup` (nunca `postgres`)** | El contenedor de backups corre 24/7 sin tener permisos de superusuario (`NOSUPERUSER NOCREATEDB NOCREATEROLE`) |
| **Escritura atómica (`.tmp` → `.dump`) + `pg_restore --list`** | Si el proceso se corta a mitad del volcado o se llena el disco, nunca queda un `.dump` corrupto haciéndose pasar por válido |
| **Retención ejecutada *después* de verificar** | Si un backup falla hoy, los 7 respaldos buenos anteriores **nunca se borran** |
| **`umask 077` + `chmod 600`** | Cada archivo `.dump` queda legible únicamente por su dueño |
| **Carpeta `data/private/backups/` (ya en `.gitignore`)** | Impide commitear por accidente tus finanzas reales a GitHub |
| **Sin puertos expuestos en `backup`** | El contenedor solo existe en la red interna de Docker |
| **Token nunca en logs ni errores** | Ni `backup.sh` ni `alerts.py` imprimen `TELEGRAM_BOT_TOKEN` ante errores de red |

---

## 3. Paso a paso para verificarlo en tu máquina

### Paso 1 · Levantar el servicio y comprobar el primer backup automático

```bash
# Construir e iniciar (crea el primer respaldo al arrancar)
docker compose up --build -d

# Revisar el log del servicio de backups
docker compose logs backup

# Verificar que el archivo .dump apareció en tu compu (ignorado por git)
ls -lh data/private/backups/
```

### Paso 2 · Disparar un backup manual en cualquier momento

```bash
docker compose exec backup /scripts/backup.sh
```

### Paso 3 · Probar una restauración real SIN tocar tu base productiva (`--verify`)

Este comando levanta una base temporal (`chanchito_restore_test`), restaura allí tu último `.dump`,
muestra cuántas filas se recuperaron de cada tabla y borra la base temporal al terminar. Como el
contenedor `backup` no guarda la clave de superusuario, se la pasamos únicamente para esta prueba:

```bash
bash -c 'set -a && source .env && set +a && \
  docker compose run --rm \
    -e POSTGRES_USER="$POSTGRES_USER" \
    -e POSTGRES_PASSWORD="$POSTGRES_PASSWORD" \
    backup /scripts/restore.sh --verify'
```

### Paso 4 · Simular una falla (comprobar detección de error y alerta)

1. **Simular fallo de credenciales en `backup.sh`** (no toca tus respaldos existentes):
   ```bash
   docker compose run --rm -e BACKUP_DB_PASSWORD=clave_incorrecta backup /scripts/backup.sh
   ```
   Vas a ver el error de `pg_dump`, la limpieza automática del archivo `.tmp` y el disparo de la
   alerta por Telegram (o el aviso *"Telegram no configurado; alerta omitida"* si aún no activaste
   el bot).

2. **Probar el formato de alertas Python desde tu host (sin necesitar token):**
   ```bash
   uv run python scripts/send_alert.py \
     --level error \
     --title "Backup fallido" \
     --detail "Prueba simulada de alerta" \
     --dry-run
   ```

### Paso 5 · Restauración real (solo ante un desastre)

```bash
# Reemplazá el nombre por el archivo exacto de data/private/backups/
bash -c 'set -a && source .env && set +a && \
  docker compose run --rm \
    -e POSTGRES_USER="$POSTGRES_USER" \
    -e POSTGRES_PASSWORD="$POSTGRES_PASSWORD" \
    -e MIGRATOR_DB_USER="$MIGRATOR_DB_USER" \
    -e APP_DB_USER="$APP_DB_USER" \
    -e DBT_DB_USER="$DBT_DB_USER" \
    backup /scripts/restore.sh --restore /backups/chanchito_YYYYMMDD_HHMMSS.dump --yes'

# Después de restaurar `negocio`, regenerar el esquema `analytics` con dbt:
uv run --env-file .env dbt build --project-dir dbt --profiles-dir dbt
```
