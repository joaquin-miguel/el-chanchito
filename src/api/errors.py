"""Centralized translation from domain/service exceptions into HTTP responses.

Routers never repeat ``try/except`` blocks: raising ``NotFoundError`` or ``DomainError``
in the service layer always produces a consistent JSON response and HTTP status code.
"""

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from core.exceptions import (
    AnalyticsNotReadyError,
    DomainError,
    ExchangeRatesUnavailableError,
    NotFoundError,
)


def _not_found_handler(_request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_404_NOT_FOUND,
        content={"detail": str(exc)},
    )


def _domain_error_handler(_request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content={"detail": str(exc)},
    )


def _service_unavailable_handler(_request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"detail": str(exc)},
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Attach domain exception handlers to ``app``."""
    app.add_exception_handler(NotFoundError, _not_found_handler)
    app.add_exception_handler(DomainError, _domain_error_handler)
    app.add_exception_handler(AnalyticsNotReadyError, _service_unavailable_handler)
    app.add_exception_handler(ExchangeRatesUnavailableError, _service_unavailable_handler)
