# syntax=docker/dockerfile:1

# --- Stage 1: build runtime virtualenv with uv (locked dependencies, no dev tools) ---
FROM python:3.15-slim AS builder

COPY --from=ghcr.io/astral-sh/uv:0.13.7 /uv /bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/app/.venv

WORKDIR /app

# Copy lock metadata first so Docker reuses the dependency layer across source edits.
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev --no-install-project

# --- Stage 2: minimal non-root runtime ---
FROM python:3.15-slim AS runtime

ARG APP_UID=10001
ARG APP_GID=10001

# Install IANA tzdata so ZoneInfo("America/Argentina/Buenos_Aires") and OS TZ work in slim images.
RUN apt-get update \
    && apt-get install -y --no-install-recommends tzdata \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid "${APP_GID}" appuser \
    && useradd --uid "${APP_UID}" --gid "${APP_GID}" --create-home --shell /usr/sbin/nologin appuser

WORKDIR /app

# Keep runtime files owned by root (read-only for appuser) to harden the running container.
COPY --from=builder /app/.venv /app/.venv
COPY alembic.ini pyproject.toml ./
COPY src ./src
COPY migrations ./migrations
COPY scripts ./scripts

ENV PATH="/app/.venv/bin:${PATH}" \
    PYTHONPATH="/app/src" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    TZ="America/Argentina/Buenos_Aires" \
    PORT="8000" \
    FORWARDED_ALLOW_IPS="127.0.0.1,::1"

USER 10001:10001

EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\", \"8000\")}/health', timeout=3)"

# Single worker is intentional: Telegram drafts/dedup, login rate limiter, and DolarAPI TTL cache
# live in-process for this single-owner instance. `exec` keeps uvicorn as PID 1 for clean SIGTERM.
CMD ["sh", "-c", "exec uvicorn main:app --app-dir src --host 0.0.0.0 --port \"${PORT:-8000}\" --workers 1 --proxy-headers --forwarded-allow-ips \"${FORWARDED_ALLOW_IPS:-127.0.0.1,::1}\""]
