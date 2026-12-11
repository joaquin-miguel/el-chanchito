"""FastAPI router for exchange rates (`/api/v1/rates/*`)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from core.db import get_db
from modules.rates import service
from modules.rates.models import DollarRateType
from modules.rates.schemas import RateQuoteResponse, RatesOverviewResponse

rates_router = APIRouter(prefix="/rates", tags=["rates"])


@rates_router.get(
    "",
    response_model=RatesOverviewResponse,
    summary="List current USD quotes (MEP and Oficial) with TTL cache and DB fallback",
)
def list_rates(
    db: Annotated[Session, Depends(get_db)],
    refresh: Annotated[bool, Query()] = False,
) -> RatesOverviewResponse:
    overview = service.list_current_rates(db, refresh=refresh)
    return RatesOverviewResponse.model_validate(overview)


@rates_router.get(
    "/current",
    response_model=RateQuoteResponse,
    summary="Get the current USD quote (defaults to configured dolar_referencia)",
)
def get_current_rate(
    db: Annotated[Session, Depends(get_db)],
    tipo: Annotated[DollarRateType | None, Query()] = None,
    refresh: Annotated[bool, Query()] = False,
) -> RateQuoteResponse:
    quote = service.get_current_rate(db, tipo=tipo, refresh=refresh)
    return RateQuoteResponse.model_validate(quote)
