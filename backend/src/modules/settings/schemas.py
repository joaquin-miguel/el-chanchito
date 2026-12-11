"""Pydantic v2 HTTP schemas for user preferences (`/api/v1/settings`)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict

from modules.settings.models import ReferenceDollarType


class SettingsResponse(BaseModel):
    """Typed preferences returned by `GET/PATCH /api/v1/settings`."""

    model_config = ConfigDict(from_attributes=True)

    dolar_referencia: ReferenceDollarType
    updated_at: datetime | None


class SettingsUpdateRequest(BaseModel):
    """Payload submitted to `PATCH /api/v1/settings`."""

    dolar_referencia: ReferenceDollarType
