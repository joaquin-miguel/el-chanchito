"""FastAPI router for installment purchases and future schedule (`/api/v1/installments`)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Response, status
from sqlalchemy.orm import Session

from core.clock import MAX_CALENDAR_YEAR, MIN_CALENDAR_YEAR
from core.db import get_db
from core.errors import UNSET
from core.money import validate_currency
from modules.installments import service
from modules.installments.domain import (
    DEFAULT_CALENDAR_HORIZON_MONTHS,
    MAX_CALENDAR_HORIZON_MONTHS,
    MIN_CALENDAR_HORIZON_MONTHS,
)
from modules.installments.schemas import (
    FutureCalendarMonthResponse,
    FutureCalendarResponse,
    InstallmentCreateRequest,
    InstallmentDetailResponse,
    InstallmentResponse,
    InstallmentScheduleEntryResponse,
    InstallmentUpdateRequest,
)

MIN_FILTER_MONTH = 1
MAX_FILTER_MONTH = 12

installments_router = APIRouter(prefix="/installments", tags=["installments"])


def _serialize_installment(view: service.InstallmentView) -> InstallmentResponse:
    """Map an `InstallmentView` (ORM row + pure domain snapshot) to its HTTP schema."""
    purchase = view.purchase
    snapshot = view.snapshot
    return InstallmentResponse(
        id_cuota=purchase.id_cuota,
        concepto=purchase.concepto,
        categoria_id=purchase.categoria_id,
        medio_pago_id=purchase.medio_pago_id,
        monto_total=purchase.monto_total,
        moneda=validate_currency(purchase.moneda),
        cant_cuotas=purchase.cant_cuotas,
        mes_primera_cuota=purchase.mes_primera_cuota,
        tasa_interes_pct=purchase.tasa_interes_pct,
        monto_cuota_real=purchase.monto_cuota_real,
        fecha_compra=purchase.fecha_compra,
        reference_month=snapshot.reference_month,
        status=snapshot.status,
        financing_mode=snapshot.financing_mode,
        total_financiado=snapshot.total_financiado,
        recargo_total=snapshot.recargo_total,
        mes_ultima_cuota=snapshot.mes_ultima_cuota,
        cuota_actual=snapshot.cuota_actual,
        monto_cuota_actual=snapshot.monto_cuota_actual,
        cuotas_pagadas=snapshot.cuotas_pagadas,
        cuotas_restantes=snapshot.cuotas_restantes,
        monto_pagado=snapshot.monto_pagado,
        monto_restante=snapshot.monto_restante,
    )


@installments_router.get(
    "",
    response_model=list[InstallmentResponse],
    summary="List installment purchases active in a month (default ART month) or all purchases",
)
def list_installments(
    db: Annotated[Session, Depends(get_db)],
    year: Annotated[int | None, Query(ge=MIN_CALENDAR_YEAR, le=MAX_CALENDAR_YEAR)] = None,
    month: Annotated[int | None, Query(ge=MIN_FILTER_MONTH, le=MAX_FILTER_MONTH)] = None,
    categoria_id: Annotated[int | None, Query(ge=1)] = None,
    medio_pago_id: Annotated[int | None, Query(ge=1)] = None,
    sin_medio_pago: Annotated[
        bool,
        Query(description="Return only installments without an assigned payment method."),
    ] = False,
    include_all: Annotated[bool, Query()] = False,
) -> list[InstallmentResponse]:
    views = service.list_installments(
        db,
        year=year,
        month=month,
        categoria_id=categoria_id,
        medio_pago_id=medio_pago_id,
        sin_medio_pago=sin_medio_pago,
        include_all=include_all,
    )
    return [_serialize_installment(view) for view in views]


@installments_router.get(
    "/calendar",
    response_model=FutureCalendarResponse,
    summary="Project monthly committed installment totals across a future calendar horizon",
)
def get_future_calendar(
    db: Annotated[Session, Depends(get_db)],
    year: Annotated[int | None, Query(ge=MIN_CALENDAR_YEAR, le=MAX_CALENDAR_YEAR)] = None,
    month: Annotated[int | None, Query(ge=MIN_FILTER_MONTH, le=MAX_FILTER_MONTH)] = None,
    months: Annotated[
        int,
        Query(ge=MIN_CALENDAR_HORIZON_MONTHS, le=MAX_CALENDAR_HORIZON_MONTHS),
    ] = DEFAULT_CALENDAR_HORIZON_MONTHS,
    categoria_id: Annotated[int | None, Query(ge=1)] = None,
    medio_pago_id: Annotated[int | None, Query(ge=1)] = None,
    sin_medio_pago: Annotated[
        bool,
        Query(description="Project only installments without an assigned payment method."),
    ] = False,
) -> FutureCalendarResponse:
    start_month, horizon, items = service.get_future_calendar(
        db,
        year=year,
        month=month,
        months=months,
        categoria_id=categoria_id,
        medio_pago_id=medio_pago_id,
        sin_medio_pago=sin_medio_pago,
    )
    return FutureCalendarResponse(
        start_month=start_month,
        months=horizon,
        items=[
            FutureCalendarMonthResponse(
                mes=item.mes,
                total_ars=item.total_ars,
                total_usd=item.total_usd,
                cantidad_cuotas=item.cantidad_cuotas,
            )
            for item in items
        ],
    )


@installments_router.get(
    "/{id_cuota}",
    response_model=InstallmentDetailResponse,
    summary="Get an installment purchase with its full month-by-month schedule",
)
def get_installment_detail(
    id_cuota: Annotated[int, Path(ge=1)],
    db: Annotated[Session, Depends(get_db)],
    year: Annotated[int | None, Query(ge=MIN_CALENDAR_YEAR, le=MAX_CALENDAR_YEAR)] = None,
    month: Annotated[int | None, Query(ge=MIN_FILTER_MONTH, le=MAX_FILTER_MONTH)] = None,
) -> InstallmentDetailResponse:
    detail = service.get_installment_detail(
        db,
        installment_id=id_cuota,
        year=year,
        month=month,
    )
    base = _serialize_installment(
        service.InstallmentView(purchase=detail.purchase, snapshot=detail.snapshot)
    )
    return InstallmentDetailResponse(
        **base.model_dump(),
        cronograma=[
            InstallmentScheduleEntryResponse(
                numero_cuota=entry.numero_cuota,
                mes=entry.mes,
                monto=entry.monto,
            )
            for entry in detail.schedule
        ],
    )


@installments_router.post(
    "",
    response_model=InstallmentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new installment purchase",
)
def create_installment(
    payload: InstallmentCreateRequest,
    db: Annotated[Session, Depends(get_db)],
) -> InstallmentResponse:
    view = service.create_installment(
        db,
        concepto=payload.concepto,
        categoria_id=payload.categoria_id,
        medio_pago_id=payload.medio_pago_id,
        monto_total=payload.monto_total,
        moneda=payload.moneda,
        cant_cuotas=payload.cant_cuotas,
        mes_primera_cuota=payload.mes_primera_cuota,
        tasa_interes_pct=payload.tasa_interes_pct,
        monto_cuota_real=payload.monto_cuota_real,
        fecha_compra=payload.fecha_compra,
    )
    return _serialize_installment(view)


@installments_router.patch(
    "/{id_cuota}",
    response_model=InstallmentResponse,
    summary="Partially update an existing installment purchase",
)
def update_installment(
    id_cuota: Annotated[int, Path(ge=1)],
    payload: InstallmentUpdateRequest,
    db: Annotated[Session, Depends(get_db)],
) -> InstallmentResponse:
    provided = payload.model_fields_set
    view = service.update_installment(
        db,
        installment_id=id_cuota,
        concepto=payload.concepto if "concepto" in provided else UNSET,
        categoria_id=payload.categoria_id if "categoria_id" in provided else UNSET,
        medio_pago_id=payload.medio_pago_id if "medio_pago_id" in provided else UNSET,
        monto_total=payload.monto_total if "monto_total" in provided else UNSET,
        moneda=payload.moneda if "moneda" in provided else UNSET,
        cant_cuotas=payload.cant_cuotas if "cant_cuotas" in provided else UNSET,
        mes_primera_cuota=(payload.mes_primera_cuota if "mes_primera_cuota" in provided else UNSET),
        tasa_interes_pct=(payload.tasa_interes_pct if "tasa_interes_pct" in provided else UNSET),
        monto_cuota_real=(payload.monto_cuota_real if "monto_cuota_real" in provided else UNSET),
        fecha_compra=payload.fecha_compra if "fecha_compra" in provided else UNSET,
    )
    return _serialize_installment(view)


@installments_router.delete(
    "/{id_cuota}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an installment purchase",
)
def delete_installment(
    id_cuota: Annotated[int, Path(ge=1)],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    service.delete_installment(db, installment_id=id_cuota)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
