# Fase 2 · Bot de Telegram (`src/bot/`)

Guía de lo implementado en el **Paso 11** (`feat/telegram-bot`): captura rápida de movimientos desde
el celular y consulta del saldo del mes en un solo mensaje, completamente desacoplado de la base
de datos y listo para usarse cuando quieras activarlo.

> **Regla de diseño:** el bot **solo registra movimientos nuevos y consulta `/saldo`**. No tiene
> comandos para editar ni eliminar movimientos — esas operaciones quedan reservadas a la web.

---

## 1. Qué archivos se agregaron o actualizaron

| Archivo | Qué hace |
| --- | --- |
| `src/bot/shortcuts.py` | Tabla editable `CATEGORY_ALIASES` con atajos sin distinguir mayúsculas ni tildes (`com`, `super`, `uber`, `birra`, `edu`, etc.) |
| `src/bot/parser.py` | Parser puro (cero Telegram/HTTP/BD), 100 % `Decimal` validado contra `PositiveMoney` y `NonNegativePercentage` |
| `src/bot/telegram_client.py` | Cliente HTTPS minimalista sobre `httpx2` contra la Telegram Bot API oficial (`getUpdates`, `sendMessage`, `answerCallbackQuery`, `editMessageText`); nunca filtra el token en logs ni errores |
| `src/bot/handlers.py` | Filtro estricto por `TELEGRAM_ALLOWED_CHAT_ID`, llamadas a FastAPI vía `ChanchitoApiClient`, botones inline cuando falta la categoría y confirmación de una sola línea con el sobrante del mes |
| `src/bot/main.py` | Runner de long-polling (`uv run python -m bot.main`); avisa si falta `.env` o si `API_BASE_URL` remota no usa HTTPS |
| `src/core/config.py`, `.env.example`, `pyproject.toml` | Agrega `TELEGRAM_BOT_TOKEN` y `TELEGRAM_ALLOWED_CHAT_ID` opcionales y registra el paquete `src/bot` |
| `tests/bot/test_parser.py`, `tests/bot/test_handlers.py` | 21 tests sin internet: parser puro, bloqueo de `chat_id` no autorizado, botones inline + callback, confirmación de 1 línea y cliente Telegram simulado |

---

## 2. Sintaxis de mensajes

| Acción | Ejemplos | Qué hace |
| --- | --- | --- |
| Gasto variable | `4500 comida empanadas` · `4.500,50 com empanadas` · `3200 uber` | Crea gasto variable con fecha de hoy y responde en 1 línea con el sobrante |
| Gasto sin categoría | `4500 empanadas` · `4500` | Muestra botones con tus categorías de la API + botón **Cancelar** |
| Ingreso | `+150000 sueldo` · `+200 usd bono` · `+50000 venta bici` | Registra ingreso en `ARS` o `USD` detectando `sueldo` / `bono` / `otro` |
| Compra en cuotas | `120000 6c compras zapatillas` | 6 cuotas sin interés desde el mes actual |
| Cuotas con recargo | `120000 6c 20% compras tele` · `90000 3c auriculares` | Recargo total en `%`; si falta categoría, también abre botones |
| Resumen del mes | `/saldo` · `/saldo 2026-10` | Ingresos, Fijos, Cuotas, Variables, **Sobrante ARS/USD** y `% usado` |
| Ayuda | `/start` · `/ayuda` | Chuleta rápida de comandos |

Ejemplo de confirmación de una línea:

```text
✓ Gasto $ 4.500,00 en Comida (empanadas) · Te quedan $ 245.500,00 este mes (≈ USD 147,72 MEP)
```

---

## 3. Cómo activar el bot el día que quieras usarlo

### Paso 1: crear el bot en Telegram (`@BotFather`)
1. En Telegram buscá **`@BotFather`** (verificado) y mandale `/newbot`.
2. Elegí un nombre (ej. `El Chanchito`) y un username terminado en `bot` (ej. `mi_chanchito_bot`).
3. `@BotFather` te devuelve el token (`123456789:AA...`). **Guardalo solo en tu `.env`**, nunca en git.

### Paso 2: obtener tu `chat_id` numérico
1. Abrí tu bot recién creado en Telegram y mandale `/start`.
2. En tu terminal (reemplazando `<TU_TOKEN>` sin guardarlo en el historial si preferís):
   ```bash
   curl -s "https://api.telegram.org/bot<TU_TOKEN>/getUpdates" | python3 -m json.tool
   ```
3. Buscá el campo `"chat": { "id": 123456789 }` — ese entero es tu `TELEGRAM_ALLOWED_CHAT_ID`.

### Paso 3: completar `.env` y correrlo
Agregá al final de tu `.env`:

```dotenv
TELEGRAM_BOT_TOKEN=123456789:tu_token_real
TELEGRAM_ALLOWED_CHAT_ID=123456789
```

Levantá la API en una terminal y el bot en otra (recordá **sin** `--env-file`):

```bash
# Terminal 1: API
uv run uvicorn api.main:app --reload

# Terminal 2: Bot
uv run python -m bot.main
```

> **Seguridad y HTTPS en producción:**
> - El bot **ignora en silencio** cualquier mensaje o botón que venga de otro `chat_id`.
> - Contra Telegram siempre habla por `https://api.telegram.org`.
> - Cuando hostees la API en internet, configurá `API_BASE_URL=https://tu-dominio` (el bot emite
>   un warning si detecta `http://` fuera de `localhost`/`127.0.0.1`/red interna Docker).

---

## 4. Personalizar atajos de categoría

Editá `CATEGORY_ALIASES` en `src/bot/shortcuts.py` — no requiere migraciones ni cambios en la BD:

```python
"Comida": ("comida", "com", "super", "almacen", "verdu", ...),
```

---

## 5. Correr los tests del bot

```bash
uv run pytest -v tests/bot/
```
