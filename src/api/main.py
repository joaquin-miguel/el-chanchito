"""FastAPI application entrypoint.

Run locally with::

    uv run uvicorn api.main:app --reload
"""

from fastapi import APIRouter, Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict
from sqlalchemy import text

from api.dependencies import DbSession, verify_api_token
from api.errors import register_exception_handlers
from api.routers import analytics, categories, fixed_expenses, movements, rates, summary, trips
from api.routers import settings as settings_router
from core.config import get_settings

API_V1_PREFIX = "/api/v1"


class HealthResponse(BaseModel):
    """Health check payload consumed by Docker Compose and monitoring."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    status: str
    database: str


def create_app() -> FastAPI:
    """Build and configure the FastAPI application."""
    settings = get_settings()

    application = FastAPI(
        title="el-chanchito API",
        version="0.1.0",
        description=(
            "API de finanzas personales desacoplada. Registra ingresos, gastos variables "
            "y compras en cuotas, y calcula el resumen del mes en vivo."
        ),
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
    )

    register_exception_handlers(application)

    @application.get(
        "/health",
        response_model=HealthResponse,
        tags=["Sistema"],
        summary="Estado del servicio",
        description="Verifica que la API esté activa y que PostgreSQL responda.",
    )
    def health(session: DbSession) -> HealthResponse:
        session.execute(text("SELECT 1"))
        return HealthResponse(status="ok", database="ok")

    # Single mount point for all v1 endpoints: Bearer auth is enforced once here,
    # while /health stays public for Docker healthchecks.
    api_v1 = APIRouter(
        prefix=API_V1_PREFIX,
        dependencies=[Depends(verify_api_token)],
    )
    api_v1.include_router(analytics.router)
    api_v1.include_router(categories.router)
    api_v1.include_router(fixed_expenses.router)
    api_v1.include_router(movements.router)
    api_v1.include_router(rates.router)
    api_v1.include_router(settings_router.router)
    api_v1.include_router(summary.router)
    api_v1.include_router(trips.router)
    application.include_router(api_v1)

    return application


app = create_app()
