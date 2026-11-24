# Fase 1 · Paso 5: API con FastAPI

Guía de lo construido en la rama `feat/fastapi-api`: adaptador HTTP sobre la capa de servicio,
documentación interactiva (Swagger), manejo centralizado de errores, tests con `TestClient`,
y notas para levantarlo tanto en tu compu como en un servidor a futuro.

---

## 1. Arquitectura de `src/api/`

FastAPI no tiene SQL ni reglas de negocio: solo valida HTTP/JSON, llama a `src/services/` y
traduce errores a códigos HTTP claros.

```
src/api/
├── main.py          ← create_app(), CORS cerrado, GET /health y montaje de /api/v1
├── dependencies.py  ← DbSession = Annotated[Session, Depends(get_session)]
├── errors.py        ← NotFoundError → 404, DomainError → 422
└── routers/
    ├── categories.py  ← GET /api/v1/categories
    ├── movements.py   ← POST /api/v1/expenses/variable, /incomes, /installments
    └── summary.py     ← GET /api/v1/summary
```

Todos los routers de negocio cuelgan de un único router padre `api_v1 = APIRouter(prefix="/api/v1")`.
Así, en el **Paso 5b**, la autenticación con Bearer token se enchufa en un solo lugar y protege
todos los endpoints a la vez (dejando `/health` libre para Docker).

---

## 2. Endpoints disponibles

| Método y ruta | Descripción | Código éxito |
| --- | --- | :---: |
| `GET /health` | Verifica que la API y PostgreSQL respondan (`SELECT 1`) | `200` |
| `GET /api/v1/categories` | Lista las 10 categorías | `200` |
| `POST /api/v1/expenses/variable` | Registra un gasto variable diario | `201` |
| `POST /api/v1/incomes` | Registra un ingreso (`ARS` o `USD`) | `201` |
| `POST /api/v1/installments` | Registra una compra en cuotas | `201` |
| `GET /api/v1/summary` | Resumen del mes en vivo (`?month=2026-11` o `?month=2026-11-24`; opcional) | `200` |

### Códigos de error

- **`422 Unprocessable Content`**: monto `<= 0`, llega un `float` JSON (`2500.5` en vez de
  `"2500.50"` o `2500`), falta un campo obligatorio, `month` inválido o plan de cuotas inviable.
- **`404 Not Found`**: la categoría indicada no existe en `negocio.categorias`.

> **Importante al probar en Swagger:** para montos con decimales enviá **texto numérico**
> (`"2500.50"`) o un **entero** (`2500`). Si enviás `2500.5` sin comillas, JSON lo parsea como
> `float` y la API lo rechaza a propósito con `422`. En la respuesta, todos los montos salen
> siempre como texto con 2 decimales (`"2500.50"`, `"3000.00"`).

---

## 3. Cómo levantar la API en local (y verla en pantalla)

Con PostgreSQL corriendo en Docker:

```bash
uv run uvicorn api.main:app --reload
```

Abrí en tu navegador:
- **Swagger UI (interactivo, para probar todos los endpoints):** http://127.0.0.1:8000/docs
- **ReDoc (documentación de lectura):** http://127.0.0.1:8000/redoc
- **Healthcheck:** http://127.0.0.1:8000/health

Para frenar el servidor: `Ctrl + C` en la terminal.

> **Cuidado al probar POST en Swagger:** a diferencia de los tests (que hacen `rollback`), lo que
> cargues desde Swagger **sí se guarda en tu Postgres**. Si hacés pruebas con datos de mentira,
> después los podés borrar desde Adminer (`http://localhost:8040`) o `psql`.

---

## 4. Cómo funcionan los tests con `TestClient`

En [tests/api/conftest.py](../../tests/api/conftest.py):
- Usamos `httpx2` (que Starlette 1.10 recomienda en reemplazo de `httpx` para `TestClient`).
- Sobrescribimos `get_session` con `app.dependency_overrides[get_session]` para inyectar nuestra
  fixture `db_session` (transacción real en Postgres con `rollback()` al final).
- Resultado: los 20 tests de [tests/api/test_api.py](../../tests/api/test_api.py) recorren
  **HTTP → FastAPI → Pydantic → Service → Repository → Postgres 18.7** y dejan 0 filas en la base.

```bash
uv run pytest tests/api/ -v
```

---

## 5. Notas para cuando quieras hostearlo a futuro (VPS / servidor propio)

Hoy la API está pensada para correr en tu compu (CORS cerrado a `localhost:8501` y sin HTTPS).
Si más adelante decidís subirla a un VPS o equipo siempre encendido, seguí esta lista:

1. **Activar la autenticación Bearer (Paso 5b):** nunca expongas la API a Internet sin token.
2. **Configurar `CORS_ORIGINS` en `.env`:** agregá el dominio real donde viva tu interfaz (en
   formato lista JSON), sin usar `*`:
   ```dotenv
   CORS_ORIGINS=["https://chanchito.tudominio.com"]
   ```
3. **Correr Uvicorn sin `--reload` y solo en localhost** (o red interna de Docker):
   ```bash
   uv run uvicorn api.main:app --host 127.0.0.1 --port 8000 --workers 1
   ```
   *(Con `--workers 1` sobra para un usuario; `--reload` es solo para desarrollo).*
4. **Poner un reverse proxy con HTTPS adelante (Caddy o Nginx):**
   - El proxy recibe el tráfico HTTPS en el puerto 443 (con certificado Let's Encrypt automático si
     usás Caddy) y lo reenvía por red interna a `127.0.0.1:8000`.
   - Así el Bearer token nunca viaja en texto plano por la red.
5. **Mantener Postgres cerrado:** nunca publiques el puerto `5432` hacia afuera; la API y Postgres
   se hablan solo por la red interna de Docker Compose.
6. **Healthcheck automático:** en `docker-compose.yml` (Fase 3), el servicio `api` usará
   `GET /health` para que Docker sepa si está sano y reiniciarlo si falla.

---

## 6. Verificaciones de calidad

```bash
uv run ruff check . && uv run ruff format --check . && uv run mypy src tests scripts && uv run pytest
```
