"""FastAPI application entrypoint for el-chanchito."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, FastAPI, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from core.config import get_settings
from core.db import check_db_connection
from core.errors import register_error_handlers
from modules.auth.dependencies import require_authenticated_owner
from modules.auth.router import protected_auth_router, public_auth_router

API_V1_PREFIX = "/api/v1"


class HealthResponse(BaseModel):
    """Health-check payload reporting API and PostgreSQL readiness."""

    status: Literal["ok", "error"]
    database: Literal["ok", "unavailable"]


def create_app() -> FastAPI:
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

    # Public auth endpoints (`/login`, `/refresh`, `/logout`) live outside the Bearer guard.
    application.include_router(public_auth_router, prefix=API_V1_PREFIX)

    # Single centralized authentication guard applied once to every protected `/api/v1` route.
    api_v1_router = APIRouter(
        prefix=API_V1_PREFIX,
        dependencies=[Depends(require_authenticated_owner)],
    )
    api_v1_router.include_router(protected_auth_router)
    application.include_router(api_v1_router)

    return application


app = create_app()
