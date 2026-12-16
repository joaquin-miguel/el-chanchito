"""FastAPI application entrypoint for el-chanchito."""

from __future__ import annotations

from typing import Literal

from fastapi import FastAPI, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from api.v1 import build_api_v1_router
from core.alerts import TelegramAlertService
from core.config import get_settings
from core.db import check_db_connection
from core.errors import register_error_handlers


class HealthResponse(BaseModel):
    """Health-check payload reporting API and PostgreSQL readiness."""

    status: Literal["ok", "error"]
    database: Literal["ok", "unavailable"]


def create_app(*, alert_service: TelegramAlertService | None = None) -> FastAPI:
    """Build and configure the FastAPI application instance."""
    settings = get_settings()
    expose_api_docs = settings.app_env != "production"

    application = FastAPI(
        title="el-chanchito API",
        version="0.1.0",
        docs_url="/docs" if expose_api_docs else None,
        redoc_url="/redoc" if expose_api_docs else None,
        openapi_url="/openapi.json" if expose_api_docs else None,
    )

    # Explicit CORS origins with credentials enabled to support HttpOnly refresh cookies.
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_error_handlers(application, alert_service=alert_service)

    @application.get(
        "/health",
        response_model=HealthResponse,
        tags=["health"],
        responses={
            status.HTTP_503_SERVICE_UNAVAILABLE: {"model": HealthResponse},
        },
    )
    def health() -> HealthResponse | JSONResponse:
        if check_db_connection():
            return HealthResponse(status="ok", database="ok")

        payload = HealthResponse(status="error", database="unavailable")
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=payload.model_dump(),
        )

    application.include_router(build_api_v1_router())

    return application


app = create_app()
