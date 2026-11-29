"""Service integration tests for Trips (DB persistence, currency conversion & isolation)."""

import json
from datetime import date
from decimal import Decimal

import httpx2
import pytest
from sqlalchemy.orm import Session

from core.exceptions import NotFoundError
from domain.enums import Currency, IncomeType, TripCategory, TripCurrency, TripItemStatus
from domain.schemas import IncomeCreate, TripCreate, TripItemCreate, TripItemStatusUpdate
from services import movements as movements_service
from services import summary as summary_service
from services import trips as trips_service
from services.dolarapi_client import DolarApiClient

D = Decimal

MOCK_DOLARES = [
    {
        "moneda": "USD",
        "casa": "bolsa",
        "compra": 1580.0,
        "venta": 1600.0,
        "fechaActualizacion": "2026-11-29T12:00:00.000Z",
    },
    {
        "moneda": "USD",
        "casa": "oficial",
        "compra": 1500.0,
        "venta": 1550.0,
        "fechaActualizacion": "2026-11-29T12:00:00.000Z",
    },
]

MOCK_COTIZACIONES = [
    {
        "moneda": "EUR",
        "casa": "oficial",
        "compra": 1700.0,
        "venta": 1750.0,
        "fechaActualizacion": "2026-11-29T12:00:00.000Z",
    },
    {
        "moneda": "BRL",
        "casa": "oficial",
        "compra": 280.0,
        "venta": 290.0,
        "fechaActualizacion": "2026-11-29T12:00:00.000Z",
    },
]


def _make_dolarapi_client(*, fail_all: bool = False) -> DolarApiClient:
    def _handler(request: httpx2.Request) -> httpx2.Response:
        if fail_all:
            raise httpx2.ConnectError("offline", request=request)
        if request.url.path == "/v1/dolares":
            return httpx2.Response(200, text=json.dumps(MOCK_DOLARES))
        if request.url.path == "/v1/cotizaciones":
            return httpx2.Response(200, text=json.dumps(MOCK_COTIZACIONES))
        return httpx2.Response(404)

    return DolarApiClient("https://dolarapi.test", transport=httpx2.MockTransport(_handler))


class TestTripsService:
    def test_multicurrency_summary_savings_plan_and_personal_isolation(
        self, db_session: Session
    ) -> None:
        # Personal monthly balance for Nov 2026 = 500,000 ARS.
        movements_service.register_income(
            db_session,
            IncomeCreate(
                amount=D("500000.00"),
                concept="Sueldo",
                kind=IncomeType.SALARY,
                currency=Currency.ARS,
                occurred_on=date(2026, 11, 5),
            ),
        )

        trip = trips_service.create_trip(
            db_session,
            TripCreate(
                name="Europa 2027",
                destination="Madrid y Roma",
                start_date=date(2027, 3, 10),
                end_date=date(2027, 3, 25),
            ),
        )
        dolarapi = _make_dolarapi_client()

        trips_service.add_trip_item(
            db_session,
            trip.id,
            TripItemCreate(
                category=TripCategory.FLIGHTS,
                concept="Aéreo ida y vuelta",
                amount=D("1000.00"),
                currency=TripCurrency.USD,
                status=TripItemStatus.PAID,
            ),
            dolarapi_client=dolarapi,
        )
        museum = trips_service.add_trip_item(
            db_session,
            trip.id,
            TripItemCreate(
                category=TripCategory.ACTIVITIES,
                concept="Entrada Museo del Prado",
                amount=D("200.00"),
                currency=TripCurrency.EUR,
                status=TripItemStatus.ESTIMATED,
            ),
            dolarapi_client=dolarapi,
        )
        trips_service.add_trip_item(
            db_session,
            trip.id,
            TripItemCreate(
                category=TripCategory.TRAIN,
                concept="Tren alta velocidad",
                amount=D("100.00"),
                currency=TripCurrency.EUR,
                status=TripItemStatus.RESERVED,
                manual_exchange_rate=D("1800.0000"),
            ),
            dolarapi_client=dolarapi,
        )
        trips_service.add_trip_item(
            db_session,
            trip.id,
            TripItemCreate(
                category=TripCategory.LOCAL_TRANSPORT,
                concept="Subte y traslados",
                amount=D("70000.00"),
                currency=TripCurrency.ARS,
                status=TripItemStatus.ESTIMATED,
            ),
            dolarapi_client=dolarapi,
        )

        # Personal monthly summary must remain completely unaffected by trip items.
        personal = summary_service.get_monthly_summary(db_session, month=date(2026, 11, 1))
        assert personal.total_expenses == D("0.00")
        assert personal.balance_ars == D("500000.00")

        trip_summary = trips_service.get_trip_summary(
            db_session,
            trip.id,
            reference_month=date(2026, 11, 1),
            dolarapi_client=dolarapi,
        )
        # Paid: 1000*1600 = 1,600,000; Reserved: 100*1800 = 180,000;
        # Estimated: 200*1750 + 70,000 = 420,000 -> Remaining: 600,000 / 4 months = 150,000/mes.
        assert trip_summary.paid_ars == D("1600000.00")
        assert trip_summary.reserved_ars == D("180000.00")
        assert trip_summary.estimated_ars == D("420000.00")
        assert trip_summary.remaining_ars == D("600000.00")
        assert trip_summary.months_remaining == 4
        assert trip_summary.required_monthly_savings_ars == D("150000.00")
        assert trip_summary.on_track is True
        assert trip_summary.missing_rate_currencies == ()

        # Marking museum as PAID reduces remaining by 350,000 -> 250,000 / 4 = 62,500/mes.
        trips_service.update_trip_item_status(
            db_session,
            trip.id,
            museum.id,
            TripItemStatusUpdate(status=TripItemStatus.PAID),
            dolarapi_client=dolarapi,
        )
        after_paid = trips_service.get_trip_summary(
            db_session,
            trip.id,
            reference_month=date(2026, 11, 1),
            dolarapi_client=dolarapi,
        )
        assert after_paid.remaining_ars == D("250000.00")
        assert after_paid.required_monthly_savings_ars == D("62500.00")

    def test_offline_dolarapi_reports_missing_currency_without_failing(
        self, db_session: Session
    ) -> None:
        trip = trips_service.create_trip(
            db_session,
            TripCreate(name="Escapada", destination="Montevideo", start_date=date(2027, 1, 15)),
        )
        offline = _make_dolarapi_client(fail_all=True)

        trips_service.add_trip_item(
            db_session,
            trip.id,
            TripItemCreate(
                category=TripCategory.BUS,
                concept="Pasaje buquebus",
                amount=D("120000.00"),
                currency=TripCurrency.ARS,
            ),
            dolarapi_client=offline,
        )
        trips_service.add_trip_item(
            db_session,
            trip.id,
            TripItemCreate(
                category=TripCategory.FOOD,
                concept="Comidas",
                amount=D("100.00"),
                currency=TripCurrency.EUR,
            ),
            dolarapi_client=offline,
        )

        summary = trips_service.get_trip_summary(
            db_session, trip.id, reference_month=date(2026, 11, 1), dolarapi_client=offline
        )
        assert summary.total_ars == D("120000.00")
        assert summary.missing_rate_currencies == ("EUR",)

    def test_delete_trip_cascades_and_missing_raises_not_found(self, db_session: Session) -> None:
        trip = trips_service.create_trip(
            db_session,
            TripCreate(name="Bariloche", destination="Río Negro", start_date=date(2027, 7, 1)),
        )
        trips_service.delete_trip(db_session, trip.id)
        with pytest.raises(NotFoundError):
            trips_service.get_trip_summary(db_session, trip.id)
