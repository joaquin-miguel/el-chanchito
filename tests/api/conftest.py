"""API test fixtures: wire FastAPI's ``get_session`` to the rolled-back ``db_session``."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from api.main import create_app
from core.config import get_settings
from core.db import get_session


def _build_client(db_session: Session, *, headers: dict[str, str] | None = None) -> TestClient:
    app = create_app()

    def _override_get_session() -> Iterator[Session]:
        yield db_session

    app.dependency_overrides[get_session] = _override_get_session
    return TestClient(app, headers=headers)


@pytest.fixture
def unauthenticated_client(db_session: Session) -> Iterator[TestClient]:
    """HTTP test client without an ``Authorization`` header (used for auth tests)."""
    with _build_client(db_session) as test_client:
        yield test_client


@pytest.fixture
def client(db_session: Session) -> Iterator[TestClient]:
    """Authenticated HTTP test client backed by a rolled-back PostgreSQL transaction."""
    token = get_settings().api_token.get_secret_value()
    with _build_client(db_session, headers={"Authorization": f"Bearer {token}"}) as test_client:
        yield test_client
