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
    FixedExpense,
    Income,
    InstallmentPurchase,
    Setting,
    VariableExpense,
)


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
        for model in (VariableExpense, Income, InstallmentPurchase, FixedExpense):
            session.execute(delete(model))
        session.execute(delete(Setting).where(Setting.key.like("regla_%")))
        session.flush()
        yield session
    finally:
        session.close()
        outer_tx.rollback()
        connection.close()
