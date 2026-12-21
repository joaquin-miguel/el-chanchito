"""FastAPI router for payment methods and cards (`/api/v1/payment-methods`)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status
from sqlalchemy.orm import Session

from core.clock import MAX_CALENDAR_YEAR, MIN_CALENDAR_YEAR
from core.db import get_db
from core.errors import UNSET
from modules.payment_methods import service
from modules.payment_methods.schemas import (
    PaymentMethodCreateRequest,
    PaymentMethodResponse,
    PaymentMethodsProjectionResponse,
    PaymentMethodsSummaryResponse,
    PaymentMethodUpdateRequest,
)
from modules.payment_methods.service import (
    DEFAULT_PROJECTION_MONTHS,
    MAX_PROJECTION_MONTHS,
    MIN_PROJECTION_MONTHS,
)

MIN_FILTER_MONTH = 1
MAX_FILTER_MONTH = 12

payment_methods_router = APIRouter(prefix="/payment-methods", tags=["payment-methods"])


@payment_methods_router.get(
    "",
    response_model=list[PaymentMethodResponse],
    summary="List payment methods and cards",
)
def list_payment_methods(
    db: Annotated[Session, Depends(get_db)],
    include_inactive: Annotated[
        bool,
        Query(description="Include deactivated payment methods (needed for historical labels)."),
    ] = True,
) -> list[PaymentMethodResponse]:
    items = service.list_payment_methods(db, include_inactive=include_inactive)
    return [PaymentMethodResponse.model_validate(item) for item in items]


@payment_methods_router.post(
    "",
    response_model=PaymentMethodResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new payment method or card",
)
def create_payment_method(
    payload: PaymentMethodCreateRequest,
    db: Annotated[Session, Depends(get_db)],
) -> PaymentMethodResponse:
    payment_method = service.create_payment_method(
        db,
        nombre=payload.nombre,
        tipo=payload.tipo,
        ultimos_digitos=payload.ultimos_digitos,
        dia_cierre=payload.dia_cierre,
        dia_vencimiento=payload.dia_vencimiento,
    )
    return PaymentMethodResponse.model_validate(payment_method)


@payment_methods_router.get(
    "/summary",
    response_model=PaymentMethodsSummaryResponse,
    summary="Live monthly expenses grouped by payment method (variable + fixed + installments)",
)
def get_payment_methods_summary(
    db: Annotated[Session, Depends(get_db)],
    year: Annotated[int | None, Query(ge=MIN_CALENDAR_YEAR, le=MAX_CALENDAR_YEAR)] = None,
    month: Annotated[int | None, Query(ge=MIN_FILTER_MONTH, le=MAX_FILTER_MONTH)] = None,
) -> PaymentMethodsSummaryResponse:
    return service.get_payment_methods_summary(db, year=year, month=month)


@payment_methods_router.get(
    "/projection",
    response_model=PaymentMethodsProjectionResponse,
    summary="Project future monthly statements (active fixed expenses + installments)",
)
def get_payment_methods_projection(
    db: Annotated[Session, Depends(get_db)],
    year: Annotated[int | None, Query(ge=MIN_CALENDAR_YEAR, le=MAX_CALENDAR_YEAR)] = None,
    month: Annotated[int | None, Query(ge=MIN_FILTER_MONTH, le=MAX_FILTER_MONTH)] = None,
    months: Annotated[
        int,
        Query(ge=MIN_PROJECTION_MONTHS, le=MAX_PROJECTION_MONTHS),
    ] = DEFAULT_PROJECTION_MONTHS,
    medio_pago_id: Annotated[int | None, Query(ge=1)] = None,
    sin_medio_pago: Annotated[
        bool,
        Query(description="Project only commitments without an assigned payment method."),
    ] = False,
) -> PaymentMethodsProjectionResponse:
    return service.get_payment_methods_projection(
        db,
        year=year,
        month=month,
        months=months,
        medio_pago_id=medio_pago_id,
        sin_medio_pago=sin_medio_pago,
    )


@payment_methods_router.patch(
    "/{payment_method_id}",
    response_model=PaymentMethodResponse,
    summary="Update or activate/deactivate a payment method",
)
def update_payment_method(
    payment_method_id: Annotated[int, Path(ge=1)],
    payload: PaymentMethodUpdateRequest,
    db: Annotated[Session, Depends(get_db)],
) -> PaymentMethodResponse:
    provided = payload.model_fields_set
    payment_method = service.update_payment_method(
        db,
        payment_method_id=payment_method_id,
        nombre=payload.nombre if "nombre" in provided else UNSET,
        tipo=payload.tipo if "tipo" in provided else UNSET,
        ultimos_digitos=payload.ultimos_digitos if "ultimos_digitos" in provided else UNSET,
        dia_cierre=payload.dia_cierre if "dia_cierre" in provided else UNSET,
        dia_vencimiento=payload.dia_vencimiento if "dia_vencimiento" in provided else UNSET,
        activo=payload.activo if "activo" in provided else UNSET,
    )
    return PaymentMethodResponse.model_validate(payment_method)
