"""FastAPI routers for single-owner authentication (`/api/v1/auth/*`)."""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from core.config import get_settings
from core.db import get_db
from core.errors import UnauthorizedError
from core.security import SlidingWindowRateLimiter
from modules.auth import service
from modules.auth.dependencies import AuthenticatedOwner, get_login_rate_limiter
from modules.auth.schemas import (
    AccessTokenResponse,
    DemoLoginHintResponse,
    LoginRequest,
    OwnerProfileResponse,
)

REFRESH_COOKIE_NAME = "chanchito_refresh_token"
# Restrict cookie path strictly to `/api/v1/auth` so normal API requests never carry it.
REFRESH_COOKIE_PATH = "/api/v1/auth"
REFRESH_COOKIE_SAMESITE: Literal["lax"] = "lax"
UNKNOWN_CLIENT_IP = "unknown"

public_auth_router = APIRouter(prefix="/auth", tags=["auth"])
protected_auth_router = APIRouter(prefix="/auth", tags=["auth"])


def _extract_client_ip(request: Request) -> str:
    """Return the client IP resolved by uvicorn's ProxyHeadersMiddleware.

    Application code never reads raw `X-Forwarded-For` directly; forwarded client IPs are only
    accepted when the connecting peer belongs to uvicorn's `--forwarded-allow-ips` proxy allowlist.
    """
    if request.client is None or not request.client.host:
        return UNKNOWN_CLIENT_IP
    return request.client.host


def _set_refresh_cookie(response: Response, *, refresh_token: str, max_age: int) -> None:
    """Attach the rotating refresh token inside an HttpOnly cookie."""
    settings = get_settings()
    response.set_cookie(
        key=REFRESH_COOKIE_NAME,
        value=refresh_token,
        max_age=max_age,
        path=REFRESH_COOKIE_PATH,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=REFRESH_COOKIE_SAMESITE,
    )


def _clear_refresh_cookie(response: Response) -> None:
    """Expire the HttpOnly refresh cookie using matching attributes."""
    settings = get_settings()
    response.delete_cookie(
        key=REFRESH_COOKIE_NAME,
        path=REFRESH_COOKIE_PATH,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=REFRESH_COOKIE_SAMESITE,
    )


@public_auth_router.get(
    "/demo-hint",
    response_model=DemoLoginHintResponse,
    summary="Return public Demo login credentials only when explicitly enabled via env vars",
)
def demo_hint(response: Response) -> DemoLoginHintResponse:
    response.headers["Cache-Control"] = "no-store"
    settings = get_settings()
    if not settings.demo_login_banner_enabled:
        return DemoLoginHintResponse(enabled=False)
    return DemoLoginHintResponse(
        enabled=True,
        username=settings.demo_login_username,
        password=settings.demo_login_password,
    )


@public_auth_router.post(
    "/login",
    response_model=AccessTokenResponse,
    summary="Authenticate the single owner and issue Access JWT + HttpOnly Refresh cookie",
)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    rate_limiter: Annotated[SlidingWindowRateLimiter, Depends(get_login_rate_limiter)],
) -> AccessTokenResponse:
    client_ip = _extract_client_ip(request)
    rate_limiter.check_allowed(client_ip)

    try:
        tokens = service.authenticate_owner(
            db,
            username=payload.username,
            plain_password=payload.password,
            user_agent=request.headers.get("user-agent"),
            ip_address=client_ip,
        )
    except UnauthorizedError:
        rate_limiter.record_failure(client_ip)
        raise

    rate_limiter.reset(client_ip)
    _set_refresh_cookie(
        response,
        refresh_token=tokens.refresh_token,
        max_age=tokens.refresh_max_age,
    )
    return AccessTokenResponse(
        access_token=tokens.access_token,
        expires_in=tokens.expires_in,
    )


@public_auth_router.post(
    "/refresh",
    response_model=AccessTokenResponse,
    summary="Rotate the HttpOnly Refresh cookie and issue a fresh Access JWT",
)
def refresh(
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
) -> AccessTokenResponse:
    raw_refresh_token = request.cookies.get(REFRESH_COOKIE_NAME)
    tokens = service.rotate_refresh_session(
        db,
        raw_refresh_token=raw_refresh_token,
        user_agent=request.headers.get("user-agent"),
        ip_address=_extract_client_ip(request),
    )
    _set_refresh_cookie(
        response,
        refresh_token=tokens.refresh_token,
        max_age=tokens.refresh_max_age,
    )
    return AccessTokenResponse(
        access_token=tokens.access_token,
        expires_in=tokens.expires_in,
    )


@public_auth_router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Revoke the active Refresh session and clear the HttpOnly cookie",
)
def logout(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    raw_refresh_token = request.cookies.get(REFRESH_COOKIE_NAME)
    service.logout_session(db, raw_refresh_token=raw_refresh_token)
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    _clear_refresh_cookie(response)
    return response


@protected_auth_router.get(
    "/me",
    response_model=OwnerProfileResponse,
    summary="Return the profile of the authenticated single owner",
)
def me(current_owner: AuthenticatedOwner) -> OwnerProfileResponse:
    return OwnerProfileResponse.model_validate(current_owner)
