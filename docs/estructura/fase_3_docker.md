# Fase 3 · Dockerfiles multi-etapa, Docker Compose completo y datos demo

Guía de lo implementado en el **Paso 15** (`feat/docker-compose-full`): empaquetado completo con
Docker multi-etapa usando `uv`, usuario sin privilegios, perfiles opcionales en
`docker-compose.yml` y script de datos sintéticos para demos y portfolio.

---

## 1. Qué archivos se agregaron o actualizaron

| Archivo | Qué hace |
| --- | --- |
| `src/services/demo_seed.py` + `scripts/seed_demo.py` | Genera 6 meses de datos sintéticos realistas relativos al mes actual (sueldos + bono + USD, gastos fijos SCD2, variables en 10 categorías, 3 compras en cuotas, cotizaciones y 1 viaje multimoneda). Se detiene sin tocar nada si la BD ya tiene datos |
| `.dockerignore` | Impide que `.env`, `.venv`, `data/private/`, `.git/`, `tests/` o documentación privada entren a las imágenes |
| `Dockerfile` | Build multi-etapa con `uv` (`builder` → `runtime-base` con `appuser` sin privilegios → targets `api`, `app`, `bot`) |
| `docker-compose.yml` | Orquesta `db`, `migrate`, `api`, `app` por defecto + perfiles opcionales `bot`, `demo` y `tools` (`adminer`) |
| `tests/services/test_demo_seed.py` | Verifica contra Postgres (con rollback) que el seed genera métricas coherentes y se niega a correr sobre una base no vacía |
| `README.md` | Agrega arranque completo en 3 comandos con Docker Compose y modo `--profile demo` |

---

## 2. Decisiones de seguridad y arquitectura en Docker

1. **Usuario sin privilegios (`appuser`, UID `10001`):** ninguno de los contenedores Python corre
   como `root`.
2. **Mínimo privilegio en variables de entorno:** los contenedores `app` (Streamlit) y `bot`
   (Telegram) **no reciben contraseñas de PostgreSQL** — solo hablan con `http://api:8000` usando
   `API_TOKEN`.
3. **Puertos cerrados a `127.0.0.1`:** `db` (`5432`), `api` (`8000`), `app` (`8501`) y `adminer`
   (`8040`) solo escuchan en `localhost`. Para exponer en un servidor futuro, se coloca un reverse
   proxy HTTPS (Caddy/Nginx) o Tailscale por delante.
4. **Mismo `.env` para host y Docker:** `docker-compose.yml` sobreescribe el host de Postgres a
   `db:5432` dentro de la red interna de Docker, así que no necesitás tocar `POSTGRES_HOST=localhost`
   en tu `.env` cuando alternás entre `uv run` local y Docker Compose.
5. **Arranque automático (`restart: unless-stopped`):** cuando levantás `docker compose up -d`,
   los servicios vuelven a encenderse solos cada vez que prendés tu PC (sin abrir terminales).

---

## 3. Comandos principales

### Uso diario (levanta Postgres + migraciones + API + Streamlit)

```bash
docker compose up --build -d
```

- Web Streamlit: `http://localhost:8501`
- Swagger API: `http://127.0.0.1:8000/docs`

### Perfiles opcionales

```bash
# Levantar también Adminer (http://127.0.0.1:8040)
docker compose --profile tools up -d

# Levantar también el Bot de Telegram (cuando tengas TELEGRAM_* en .env)
docker compose --profile bot up -d

# Cargar 6 meses de datos de ejemplo + correr dbt build (en una base vacía)
docker compose --profile demo up --build -d
```

### Operaciones habituales

```bash
# Ver estado y healthchecks de todos los contenedores
docker compose ps

# Ver logs en vivo de la API o de Streamlit
docker compose logs -f api app

# Apagar contenedores sin borrar los datos de PostgreSQL
docker compose down

# Refrescar los marts de dbt manualmente (desde tu host o corriendo el contenedor demo sin tocar datos)
uv run --env-file .env dbt build --project-dir dbt --profiles-dir dbt
```

### Probar el modo demo desde cero SIN tocar tu base personal real

Si querés ver los tableros con los 6 meses de datos sintéticos sin mezclar nada con tu volumen real
`chanchito-pgdata`, podés clonar el repo en una carpeta temporal (`/tmp/chanchito-demo`), cambiar el
`name:` o pasar un nombre de proyecto aislado (`-p chanchito-demo`) y puertos distintos en `.env`
(`POSTGRES_PORT=5433`, `API_PORT=8001`, `APP_PORT=8502`):

```bash
# Ejemplo sobre un clon limpio en otra carpeta:
cp .env.example .env   # editar contraseñas y API_TOKEN
docker compose --profile demo up --build -d
```

> **Nota sobre tus datos personales:** si ya tenés movimientos cargados en tu base principal,
> `scripts/seed_demo.py` detecta que la base no está vacía y **no inserta ni borra nada**.
