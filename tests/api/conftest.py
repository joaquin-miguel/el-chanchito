"""API test fixtures: wire FastAPI's ``get_session`` to the rolled-back ``db_session``."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from api.main import create_app
from core.db import get_session


@pytest.fixture
def client(db_session: Session) -> Iterator[TestClient]:
    """HTTP test client backed by a real PostgreSQL transaction that always rolls back."""
    app = create_app()

    def _override_get_session() -> Iterator[Session]:
        yield db_session

    app.dependency_overrides[get_session] = _override_get_session
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
