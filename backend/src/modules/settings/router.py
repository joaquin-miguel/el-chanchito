"""FastAPI router for user preferences (`/api/v1/settings`)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from core.db import get_db
from core.errors import UNSET
from modules.settings import service
from modules.settings.schemas import SettingsResponse, SettingsUpdateRequest

settings_router = APIRouter(prefix="/settings", tags=["settings"])


@settings_router.get("", response_model=SettingsResponse, summary="Read user preferences")
def get_settings_preferences(db: Annotated[Session, Depends(get_db)]) -> SettingsResponse:
    return SettingsResponse.model_validate(service.get_preferences(db))


@settings_router.patch("", response_model=SettingsResponse, summary="Update user preferences")
def update_settings_preferences(
    payload: SettingsUpdateRequest,
    db: Annotated[Session, Depends(get_db)],
) -> SettingsResponse:
    provided = payload.model_fields_set
    prefs = service.update_preferences(
        db,
        dolar_referencia=payload.dolar_referencia if "dolar_referencia" in provided else UNSET,
        regla_ahorro_pct=payload.regla_ahorro_pct if "regla_ahorro_pct" in provided else UNSET,
        regla_fijos_pct=payload.regla_fijos_pct if "regla_fijos_pct" in provided else UNSET,
        regla_variables_pct=(
            payload.regla_variables_pct if "regla_variables_pct" in provided else UNSET
        ),
    )
    return SettingsResponse.model_validate(prefs)
