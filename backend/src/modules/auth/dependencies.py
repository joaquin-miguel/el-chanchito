"""Centralized FastAPI authentication dependency and login rate-limiter provider."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from core.db import get_db
from core.errors import UnauthorizedError
from core.security import SlidingWindowRateLimiter
from modules.auth import service
from modules.auth.models import OwnerAccount

# `auto_error=False` registers Bearer auth in Swagger UI while keeping uniform DomainError JSON.
bearer_scheme = HTTPBearer(auto_error=False)
_login_rate_limiter = SlidingWindowRateLimiter()


def get_login_rate_limiter() -> SlidingWindowRateLimiter:
    """Return the shared in-memory sliding-window limiter for `POST /api/v1/auth/login`."""
    return _login_rate_limiter


def require_authenticated_owner(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: Annotated[Session, Depends(get_db)],
) -> OwnerAccount:
    """Single dependency protecting `/api/v1`; verifies the Bearer access JWT on every request."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise UnauthorizedError(
            "Authentication required.",
            code="missing_access_token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return service.get_authenticated_owner(db, access_token=credentials.credentials)


AuthenticatedOwner = Annotated[OwnerAccount, Depends(require_authenticated_owner)]
