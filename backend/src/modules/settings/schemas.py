"""Pydantic v2 HTTP schemas for user preferences (`/api/v1/settings`)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, StrictInt, model_validator

from modules.settings.models import MAX_RULE_PCT, MIN_RULE_PCT, ReferenceDollarType


class SettingsResponse(BaseModel):
    """Typed preferences returned by `GET/PATCH /api/v1/settings`."""

    model_config = ConfigDict(from_attributes=True)

    dolar_referencia: ReferenceDollarType
    regla_ahorro_pct: int = Field(ge=MIN_RULE_PCT, le=MAX_RULE_PCT)
    regla_fijos_pct: int = Field(ge=MIN_RULE_PCT, le=MAX_RULE_PCT)
    regla_variables_pct: int = Field(ge=MIN_RULE_PCT, le=MAX_RULE_PCT)
    updated_at: datetime | None


class SettingsUpdateRequest(BaseModel):
    """Partial update payload submitted to `PATCH /api/v1/settings`."""

    dolar_referencia: ReferenceDollarType | None = None
    regla_ahorro_pct: StrictInt | None = Field(default=None, ge=MIN_RULE_PCT, le=MAX_RULE_PCT)
    regla_fijos_pct: StrictInt | None = Field(default=None, ge=MIN_RULE_PCT, le=MAX_RULE_PCT)
    regla_variables_pct: StrictInt | None = Field(default=None, ge=MIN_RULE_PCT, le=MAX_RULE_PCT)

    @model_validator(mode="after")
    def require_at_least_one_field(self) -> SettingsUpdateRequest:
        if not self.model_fields_set:
            raise ValueError("Provide at least one preference field to update.")
        return self
