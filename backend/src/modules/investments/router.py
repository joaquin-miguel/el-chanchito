"""FastAPI router for investments (`/api/v1/investments`)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response, status
from sqlalchemy.orm import Session

from core.clock import MAX_CALENDAR_YEAR, MIN_CALENDAR_YEAR
from core.db import get_db
from core.errors import UNSET
from modules.investments import service
from modules.investments.schemas import (
    InvestmentCreateRequest,
    InvestmentResponse,
    InvestmentUpdateRequest,
)

MIN_FILTER_MONTH = 1
MAX_FILTER_MONTH = 12

investments_router = APIRouter(prefix="/investments", tags=["investments"])


@investments_router.get(
    "",
    response_model=list[InvestmentResponse],
    summary="List investments for a calendar month or full history (`include_all=true`)",
)
def list_investments(
    db: Annotated[Session, Depends(get_db)],
    year: Annotated[int | None, Query(ge=MIN_CALENDAR_YEAR, le=MAX_CALENDAR_YEAR)] = None,
    month: Annotated[int | None, Query(ge=MIN_FILTER_MONTH, le=MAX_FILTER_MONTH)] = None,
    include_all: Annotated[bool, Query()] = False,
) -> list[InvestmentResponse]:
    investments = service.list_investments(db, year=year, month=month, include_all=include_all)
    return [InvestmentResponse.model_validate(item) for item in investments]


@investments_router.post(
    "",
    response_model=InvestmentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new investment operation",
)
def create_investment(
    payload: InvestmentCreateRequest,
    db: Annotated[Session, Depends(get_db)],
) -> InvestmentResponse:
    investment = service.create_investment(
        db,
        fecha=payload.fecha,
        tipo=payload.tipo,
        monto_ars=payload.monto_ars,
        monto_usd=payload.monto_usd,
        cotizacion=payload.cotizacion,
    )
    return InvestmentResponse.model_validate(investment)


@investments_router.patch(
    "/{id_inversion}",
    response_model=InvestmentResponse,
    summary="Partially update an existing investment operation",
)
def update_investment(
    id_inversion: Annotated[int, Path(ge=1)],
    payload: InvestmentUpdateRequest,
    db: Annotated[Session, Depends(get_db)],
) -> InvestmentResponse:
    provided = payload.model_fields_set
    investment = service.update_investment(
        db,
        investment_id=id_inversion,
        fecha=payload.fecha if "fecha" in provided else UNSET,
        tipo=payload.tipo if "tipo" in provided else UNSET,
        monto_ars=payload.monto_ars if "monto_ars" in provided else UNSET,
        monto_usd=payload.monto_usd if "monto_usd" in provided else UNSET,
        cotizacion=payload.cotizacion if "cotizacion" in provided else UNSET,
    )
    return InvestmentResponse.model_validate(investment)


@investments_router.delete(
    "/{id_inversion}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an investment operation",
)
def delete_investment(
    id_inversion: Annotated[int, Path(ge=1)],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    service.delete_investment(db, investment_id=id_inversion)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
