"""Pydantic v2 HTTP request/response schemas for authentication endpoints."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from core.clock import ensure_aware_art
from modules.auth.models import USERNAME_MAX_LENGTH

MAX_LOGIN_PASSWORD_LENGTH = 256


class LoginRequest(BaseModel):
    """Credentials payload submitted to `POST /api/v1/auth/login`."""

    username: str = Field(min_length=1, max_length=USERNAME_MAX_LENGTH)
    password: str = Field(min_length=1, max_length=MAX_LOGIN_PASSWORD_LENGTH)


class AccessTokenResponse(BaseModel):
    """Short-lived Bearer JWT returned after login or refresh rotation."""

    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int = Field(description="Access token lifetime in seconds.")


class OwnerProfileResponse(BaseModel):
    """Authenticated single-owner profile returned by `GET /api/v1/auth/me`."""

    model_config = ConfigDict(from_attributes=True)

    id_owner_account: int
    username: str
    created_at: datetime
    updated_at: datetime

    @field_validator("created_at", "updated_at", mode="after")
    @classmethod
    def normalize_timestamps_to_art(cls, value: datetime) -> datetime:
        """Always emit API timestamps in Argentina time (ART) rather than raw DB session TZ."""
        return ensure_aware_art(value)


class DemoLoginHintResponse(BaseModel):
    """Optional public Demo credentials returned only when `DEMO_LOGIN_BANNER_ENABLED=true`."""

    enabled: bool = False
    username: str | None = None
    password: str | None = None
