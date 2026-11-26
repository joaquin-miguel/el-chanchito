# Fase 1 · Paso 5b: Autenticación con Bearer token

Guía de lo construido en la rama `feat/api-auth`: protección de todos los endpoints de `/api/v1`
con un único token leído desde `.env`, dejando `/health` público.

---

## 1. Cómo funciona

```
Cliente (Streamlit / Swagger / Bot / scripts)
        │  Authorization: Bearer <API_TOKEN>
        ▼
  api_v1 (dependencies=[Depends(verify_api_token)])
        │
        ├── falta header / esquema != Bearer / token distinto ──► 401 Unauthorized
        └── secrets.compare_digest(...) == True ──► pasa al endpoint
```

Toda la lógica vive en una sola función: `verify_api_token` en
[src/api/dependencies.py](../../src/api/dependencies.py).

---

## 2. Archivos tocados y por qué

| Archivo | Qué se hizo |
| --- | --- |
| `.env` y `.env.example` | Se sumó `API_TOKEN` (generado con `openssl rand -hex 32` en `.env`; valor de mentira en `.env.example`). |
| `src/core/config.py` | Campo `api_token: SecretStr` en `Settings` + validador que rechaza un token vacío o con solo espacios. |
| `src/api/dependencies.py` | `_bearer_scheme = HTTPBearer(auto_error=False)` y `verify_api_token`: valida en tiempo constante con `secrets.compare_digest` y devuelve `401` con `WWW-Authenticate: Bearer`. |
| `src/api/main.py` | Se pasa `dependencies=[Depends(verify_api_token)]` al construir `api_v1 = APIRouter(...)`. `/health` queda fuera de `api_v1`, así que sigue abierto para Docker. |
| `tests/api/conftest.py` | `client` ahora manda `Authorization: Bearer <API_TOKEN>` por defecto; `unauthenticated_client` va sin header. |
| `tests/api/test_auth.py` | 4 tests concisos: sin token (`401`), token incorrecto (`401`), token correcto (`200`), y `/health` sin token (`200`). |

---

## 3. Aprendizajes clave de la revisión de código

1. **`Settings` necesita declarar el campo:** agregar `API_TOKEN` al `.env` no alcanza; porque
   `Settings` tiene `extra="ignore"`, si no existe `api_token: SecretStr`, la variable se ignora.
2. **Importar el módulo vs. la función:** si hacés `from secrets import compare_digest`, llamás a
   `compare_digest(...)`. Si llamás a `secrets.compare_digest(...)`, tenés que hacer `import secrets`.
3. **`HTTPAuthorizationCredentials | None`:** con `HTTPBearer(auto_error=False)`, cuando no viene
   header FastAPI pasa `None`. Hay que declararlo en el tipo para que `mypy` entienda la rama
   `if credentials is None`.
4. **`APIRouter(..., dependencies=[...])` en el constructor:** mejor que asignar
   `api_v1.dependencies = [...]` después de `include_router()`, para no depender del orden.
5. **Mismo mensaje de error y header `WWW-Authenticate: Bearer`:** devolver el mismo `401` tanto
   si falta el token como si es inválido evita darle pistas a un atacante, y el header
   `WWW-Authenticate` cumple con el estándar HTTP (RFC 6750).

---

## 4. Cómo probarlo en Swagger

1. Levantá la API:
   ```bash
   uv run uvicorn api.main:app --reload
   ```
2. Abrí http://127.0.0.1:8000/docs.
3. Probá `GET /api/v1/categories` sin autorizar → vas a ver **`401`**.
4. Hacé clic en el botón **Authorize 🔒** (arriba a la derecha), pegá el valor de tu `API_TOKEN`
   del `.env` *(sin escribir `Bearer`, Swagger lo antepone solo)* y confirmá.
5. Volvé a probar `GET /api/v1/categories` → **`200`** con las 10 categorías.

---

## 5. Verificaciones

```bash
uv run pytest tests/api/test_auth.py -v
uv run ruff check . && uv run ruff format --check . && uv run mypy src tests scripts && uv run pytest
```
