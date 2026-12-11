"""FastAPI application entrypoint for el-chanchito."""

from __future__ import annotations

from typing import Literal

from fastapi import FastAPI, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from core.config import get_settings
from core.db import check_db_connection
from core.errors import register_error_handlers


class HealthResponse(BaseModel):
    """Health-check payload reporting API and PostgreSQL readiness."""

    status: Literal["ok", "error"]
    database: Literal["ok", "unavailable"]


def create_app() -> FastAPI:
    """Build and configure the FastAPI application instance."""
    settings = get_settings()

    application = FastAPI(
        title="el-chanchito API",
        version="0.1.0",
    )

    # Explicit CORS origins with credentials enabled to support HttpOnly refresh cookies (Fase 1).
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_error_handlers(application)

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

    return application


app = create_app()
