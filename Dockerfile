# =============================================================================
# el-chanchito · multi-stage Dockerfile (uv + Python 3.12 + non-root runtime)
#
# Targets:
#   - app : Streamlit multipage UI (talks to `api` over HTTP only)
#   - bot : Telegram long-polling bot (talks to `api` over HTTP only)
#   - api : FastAPI + Alembic + scripts + dbt (FINAL default stage; also used by
#           `migrate`, `demo`, and PaaS deploys like Render that build the last stage)
# =============================================================================

FROM python:3.12-slim AS builder

COPY --from=ghcr.io/astral-sh/uv:0.13.7 /uv /uvx /bin/

WORKDIR /app

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never

# 1. Install locked third-party dependencies first for optimal Docker layer caching.
COPY pyproject.toml uv.lock .python-version README.md ./
RUN uv sync --locked --no-dev --no-install-project

# 2. Install the project itself (non-editable) into /app/.venv.
COPY src ./src
RUN uv sync --locked --no-dev --no-editable


# -----------------------------------------------------------------------------
# Shared hardened runtime base (no uv, no build tools, non-root user)
# -----------------------------------------------------------------------------
FROM python:3.12-slim AS runtime-base

ENV TZ=America/Argentina/Buenos_Aires \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PATH="/app/.venv/bin:$PATH"

RUN groupadd --system --gid 10001 appuser \
    && useradd --system --uid 10001 --gid appuser --create-home --home-dir /home/appuser appuser

WORKDIR /app

COPY --from=builder --chown=appuser:appuser /app/.venv /app/.venv


# -----------------------------------------------------------------------------
# Target 1: Streamlit multipage UI
# -----------------------------------------------------------------------------
FROM runtime-base AS app

COPY --chown=appuser:appuser .streamlit ./.streamlit
COPY --chown=appuser:appuser src/app ./src/app

USER appuser
EXPOSE 8501

CMD ["streamlit", "run", "src/app/main.py", "--server.address=0.0.0.0", "--server.port=8501", "--server.headless=true"]


# -----------------------------------------------------------------------------
# Target 2: Telegram bot (optional profile)
# -----------------------------------------------------------------------------
FROM runtime-base AS bot

USER appuser

CMD ["python", "-m", "bot.main"]


# -----------------------------------------------------------------------------
# Target 3 (FINAL default stage): FastAPI backend + Alembic + scripts + dbt
# Kept last so platforms without multi-stage `--target` (e.g. Render) build `api`.
# -----------------------------------------------------------------------------
FROM runtime-base AS api

COPY --chown=appuser:appuser alembic.ini ./
COPY --chown=appuser:appuser migrations ./migrations
COPY --chown=appuser:appuser scripts ./scripts
COPY --chown=appuser:appuser dbt ./dbt

USER appuser
EXPOSE 8000

CMD ["sh", "scripts/start_api.sh"]
