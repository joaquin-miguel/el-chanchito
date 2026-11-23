# Fase 1 · Paso 1: PostgreSQL en Docker

## Objetivo

Levantar PostgreSQL con un solo comando, con datos persistentes, sin exponer el puerto fuera de la
máquina y con roles de mínimo privilegio. La aplicación nunca usa el superusuario.

**Criterio de aceptación**

1. Levanta con un solo comando.
2. Los datos sobreviven a un reinicio.
3. Python (con uv) se conecta con el rol de la aplicación, que no es superusuario.

## Enfoque

- `docker-compose.yml` define el servicio `db`: imagen oficial con versión fija, volumen con nombre
  y healthcheck.
- Un script de inicialización corre **solo la primera vez** (con el volumen vacío) y crea los roles
  y los esquemas con las contraseñas del `.env`.
- `scripts/check_db.py` se conecta usando el mismo código que la app (`core/db.py`) y verifica los
  permisos.

## Archivos

| Archivo | Para qué sirve |
| --- | --- |
| `docker-compose.yml` | Servicios `db` (PostgreSQL) y `adminer` (visor web de datos, solo para desarrollo) |
| `.env.example` | Plantilla sin secretos. Se copia a `.env`, que **no** se versiona |
| `docker/postgres/initdb/01-roles-and-schemas.sh` | Lee las contraseñas del entorno y se las pasa a `psql` como variables |
| `docker/postgres/initdb/sql/01_roles_and_schemas.sql` | Crea los roles, los esquemas y los permisos |
| `scripts/check_db.py` | Verificación del criterio 3 |

## Roles y esquemas

| Rol | Puede | No puede |
| --- | --- | --- |
| `postgres` (superusuario) | Todo. Solo para mantenimiento | La app nunca lo usa |
| `chanchito_migrator` | Es el dueño del esquema `negocio`: crea y modifica tablas (corre Alembic) | Crear bases ni roles |
| `chanchito_app` | Leer y escribir filas en `negocio` | Crear o borrar tablas, crear bases o roles |
| `chanchito_dbt` | Leer `negocio`. Es el dueño del esquema `analytics` | Escribir en `negocio` |

`ALTER DEFAULT PRIVILEGES` hace que cada tabla nueva que cree el migrator ya tenga los permisos
correctos para `app` y `dbt`, sin pasos manuales.

## Decisiones

- **PostgreSQL 18.7-alpine.** La versión vive en `POSTGRES_IMAGE_TAG` del `.env`. Desde la 18, la
  imagen oficial guarda los datos en `/var/lib/postgresql/18/docker`, por eso **el volumen se monta
  en `/var/lib/postgresql`** (y no en `.../data`, como en la 16 o la 17). Así, una futura
  actualización mayor puede convivir en el mismo volumen.
- **Puerto `127.0.0.1:5432`.** Solo es accesible desde esta máquina, no desde la red.
- **Zona horaria `America/Argentina/Buenos_Aires`** en el contenedor, el servidor y cada sesión.

## El `.env` y las variables compuestas

`DATABASE_URL` se arma a partir de otras variables:

```dotenv
DATABASE_URL=postgresql+psycopg://${APP_DB_USER}:${APP_DB_PASSWORD}@${POSTGRES_HOST}:${POSTGRES_PORT}/${POSTGRES_DB}
```

Funciona porque **Docker Compose** y **pydantic-settings** (que usa `python-dotenv` por debajo)
expanden `${VAR}`. Hay tres reglas:

1. Usar siempre llaves: `${VAR}` se expande, `$VAR` **no**.
2. La variable tiene que estar definida **más arriba** en el archivo.
3. Las contraseñas no deben tener `@ : / # % $` ni espacios, porque rompen la URL o la expansión.
   Para generarlas: `openssl rand -hex 24`.

## Verificación

**Preparación (una sola vez)**

```bash
cp .env.example .env    # completar contraseñas
uv sync
```

**1. Levanta con un solo comando**

```bash
docker compose up -d --wait
docker compose ps                 # db: Up (healthy)
docker compose port db 5432       # 127.0.0.1:5432
```

**2. Los datos sobreviven a un reinicio**

```bash
docker compose exec db psql -U postgres -d chanchito -c "CREATE TABLE public.prueba (dato text); INSERT INTO public.prueba VALUES ('sigo acá');"
docker compose down               # borra los contenedores, NO el volumen
docker compose up -d --wait
docker compose exec db psql -U postgres -d chanchito -c "SELECT * FROM public.prueba;"
docker compose exec db psql -U postgres -d chanchito -c "DROP TABLE public.prueba;"
```

**3. Conexión con el rol de la app, sin superusuario**

```bash
uv run python scripts/check_db.py
```

Salida esperada (verificada el 2026-11-12):

```
Conectando a postgresql+psycopg://chanchito_app:***@localhost:5432/chanchito
  PostgreSQL 18.7
  ✔ usuario conectado: chanchito_app
  ✔ no es superusuario
  ✔ no puede crear bases
  ✔ no puede crear roles
  ✔ zona horaria: America/Argentina/Buenos_Aires
  ✔ crear tablas: permiso denegado (correcto)
Resultado: OK
```

## Comandos útiles

| Comando | Qué hace |
| --- | --- |
| `docker compose up -d --wait` | Levanta todo y espera a que esté sano |
| `docker compose ps` | Estado de los servicios |
| `docker compose logs -f db` | Logs de Postgres en vivo |
| `docker compose exec db psql -U postgres -d chanchito` | Consola SQL como administrador |
| `docker compose exec db psql -U postgres -c "\du"` | Lista los roles y sus atributos |
| `docker compose down` | Apaga todo y **conserva** los datos |
| `docker compose down -v` | Apaga todo y **borra el volumen** (todos los datos) |
| Adminer: http://localhost:8040 | Visor web. Servidor `db`; entrar con `chanchito_app`, no con `postgres` |

## Problemas comunes

- **Cambié una contraseña en el `.env` y ya no conecta.** El script de inicialización solo corre
  con el volumen vacío. Hay que cambiarla también en la base:
  `docker compose exec db psql -U postgres -c "ALTER ROLE chanchito_app PASSWORD 'nueva';"`.
  En desarrollo, sin datos que cuidar, también se puede recrear todo con `docker compose down -v`.
- **`permission denied ... docker.sock`.** Tu usuario no está en el grupo `docker`. Se soluciona con
  `sudo usermod -aG docker $USER` y abriendo una sesión nueva.
- **El contenedor se reinicia en bucle con la 18.** Revisá que el volumen esté montado en
  `/var/lib/postgresql` y no en `/var/lib/postgresql/data`.

