"""FastAPI dependency wiring: database session and Bearer token authentication.

All API authentication lives in ``verify_api_token`` so it stays isolated in a single
point and can evolve later without touching any endpoint.
"""

import re
import secrets
from datetime import date
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from core.config import get_settings
from core.db import get_session

DbSession = Annotated[Session, Depends(get_session)]
"""Transactional SQLAlchemy session scoped to a single HTTP request."""

# auto_error=False lets us always return HTTP 401 (with WWW-Authenticate) instead of
# FastAPI's default behavior when the Authorization header is missing.
_bearer_scheme = HTTPBearer(auto_error=False)
_YEAR_MONTH_PATTERN = re.compile(r"^\d{4}-\d{2}$")


def parse_month_query(raw: str | None) -> date | None:
    """Parse ``YYYY-MM`` or ``YYYY-MM-DD`` query input into a calendar ``date``."""
    if raw is None:
        return None
    normalized = f"{raw}-01" if _YEAR_MONTH_PATTERN.match(raw) else raw
    try:
        return date.fromisoformat(normalized)
    except ValueError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="El parámetro 'month' debe tener formato AAAA-MM (ej. 2026-11) o AAAA-MM-DD.",
        ) from error


def verify_api_token(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
) -> None:
    """Verify the Bearer token against ``API_TOKEN`` from settings in constant time.

    Raises:
        HTTPException: 401 Unauthorized when the header is missing, uses another scheme,
            or the token does not match.
    """
    expected_token = get_settings().api_token.get_secret_value()
    is_valid = (
        credentials is not None
        and credentials.scheme.lower() == "bearer"
        and secrets.compare_digest(credentials.credentials, expected_token)
    )
    if not is_valid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token de acceso inválido o ausente.",
            headers={"WWW-Authenticate": "Bearer"},
        )
