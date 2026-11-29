"""Shared pytest fixtures.

``db_session`` runs every database test inside a real PostgreSQL transaction that is
always rolled back on teardown: tests exercise real constraints and queries without
ever leaving data behind or modifying real records.
"""

from collections.abc import Iterator

import pytest
from sqlalchemy import Engine, delete
from sqlalchemy.orm import Session

from core.config import get_settings
from core.db import create_db_engine
from repositories.models import (
    ExchangeRate,
    FixedExpense,
    Income,
    InstallmentPurchase,
    Setting,
    Trip,
    TripItem,
    VariableExpense,
)
from services.exchange_rates import clear_rates_cache


@pytest.fixture(autouse=True)
def _reset_rates_cache() -> Iterator[None]:
    """Ensure the process-wide in-memory rates cache never leaks across tests."""
    clear_rates_cache()
    yield
    clear_rates_cache()


@pytest.fixture(scope="session")
def db_engine() -> Iterator[Engine]:
    """Process-wide engine connected as the least-privilege ``chanchito_app`` role."""
    engine = create_db_engine(get_settings().database_url.get_secret_value())
    yield engine
    engine.dispose()


@pytest.fixture
def db_session(db_engine: Engine) -> Iterator[Session]:
    """Isolated transactional session that rolls back completely after each test.

    Movement tables and user budget-rule preferences are cleared inside the transaction
    (never committed) so tests remain deterministic even once real data exists in the
    local database. Seeded categories and default settings are preserved.
    """
    connection = db_engine.connect()
    outer_tx = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    try:
        for model in (
            TripItem,
            Trip,
            VariableExpense,
            Income,
            InstallmentPurchase,
            FixedExpense,
            ExchangeRate,
        ):
            session.execute(delete(model))
        session.execute(
            delete(Setting).where(
                Setting.key.like("regla_%") | (Setting.key == "cotizacion_referencia")
            )
        )
        session.flush()
        yield session
    finally:
        session.close()
        outer_tx.rollback()
        connection.close()
