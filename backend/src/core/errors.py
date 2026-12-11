"""Base domain exceptions and centralized FastAPI HTTP exception handlers."""

from __future__ import annotations

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse


class DomainError(Exception):
    """Base class for explicit business-rule errors raised by module services."""

    default_status_code: int = status.HTTP_400_BAD_REQUEST
    default_code: str = "domain_error"

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        status_code: int | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code or self.default_code
        self.status_code = status_code or self.default_status_code
        self.headers = headers


class ValidationDomainError(DomainError):
    """Raised when a domain invariant or business validation rule is violated."""

    default_status_code = status.HTTP_422_UNPROCESSABLE_CONTENT
    default_code = "validation_error"


class NotFoundError(DomainError):
    """Raised when a requested domain entity does not exist."""

    default_status_code = status.HTTP_404_NOT_FOUND
    default_code = "not_found"


class ConflictError(DomainError):
    """Raised when an operation conflicts with existing state (e.g. duplicate or overlap)."""

    default_status_code = status.HTTP_409_CONFLICT
    default_code = "conflict"


class UnauthorizedError(DomainError):
    """Raised when authentication credentials or session tokens are missing or invalid."""

    default_status_code = status.HTTP_401_UNAUTHORIZED
    default_code = "unauthorized"


class ForbiddenError(DomainError):
    """Raised when an authenticated caller is not allowed to perform an action."""

    default_status_code = status.HTTP_403_FORBIDDEN
    default_code = "forbidden"


class TooManyRequestsError(DomainError):
    """Raised when a caller exceeds rate limits on sensitive endpoints (e.g. login)."""

    default_status_code = status.HTTP_429_TOO_MANY_REQUESTS
    default_code = "rate_limited"


class ServiceUnavailableError(DomainError):
    """Raised when an upstream provider fails and no local fallback data is available."""

    default_status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    default_code = "service_unavailable"


class UnsetType:
    """Sentinel type distinguishing omitted PATCH fields from explicit `None` values."""


UNSET = UnsetType()


def null_patch_error(field_name: str) -> ValidationDomainError:
    """Build a uniform domain error when a PATCH explicitly passes `null` on a required field."""
    return ValidationDomainError(
        f"Field '{field_name}' cannot be null.",
        code="invalid_patch_field",
    )


def require_not_none[T](value: T | None, *, field_name: str) -> T:
    """Reject explicit `None` on non-nullable PATCH fields with a uniform domain error."""
    if value is None:
        raise null_patch_error(field_name)
    return value


def register_error_handlers(app: FastAPI) -> None:
    """Attach a uniform JSON handler for all `DomainError` subclasses."""

    @app.exception_handler(DomainError)
    async def handle_domain_error(_request: Request, exc: DomainError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.message, "code": exc.code},
            headers=exc.headers,
        )
