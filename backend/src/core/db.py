"""SQLAlchemy 2.0 synchronous engine, session management, and declarative ORM base."""

from __future__ import annotations

from collections.abc import Generator
from functools import lru_cache

from sqlalchemy import Engine, MetaData, create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from core.config import get_settings

BUSINESS_SCHEMA = "negocio"

# Deterministic constraint names ensure clean Alembic autogeneration and reversible downgrades.
NAMING_CONVENTION: dict[str, str] = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_N_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Declarative base shared by all modules; targets the `negocio` schema by default."""

    metadata = MetaData(schema=BUSINESS_SCHEMA, naming_convention=NAMING_CONVENTION)


def create_db_engine(database_url: str) -> Engine:
    """Create a synchronous SQLAlchemy engine tuned for both Docker Postgres and Neon.

    `pool_pre_ping=True` transparently recovers from idle disconnects (e.g. Neon scale-to-zero).
    We intentionally avoid passing `-c timezone=...` in `connect_args['options']` because Neon's
    pooled endpoint (PgBouncer) rejects startup `options` parameters; timezones are handled
    explicitly in Python via `core.clock`.
    """
    return create_engine(database_url, pool_pre_ping=True)


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    """Return the singleton application engine (uses the least-privilege `DATABASE_URL`)."""
    return create_db_engine(get_settings().database_url)


@lru_cache(maxsize=1)
def get_session_factory() -> sessionmaker[Session]:
    """Return the singleton SQLAlchemy session factory bound to the app engine."""
    return sessionmaker(
        bind=get_engine(),
        autoflush=False,
        expire_on_commit=False,
    )


def get_db() -> Generator[Session]:
    """FastAPI dependency yielding a scoped database session per request."""
    session_factory = get_session_factory()
    with session_factory() as session:
        yield session


def check_db_connection() -> bool:
    """Execute a lightweight `SELECT 1` probe using the app role to verify DB availability."""
    try:
        session_factory = get_session_factory()
        with session_factory() as session:
            session.execute(text("SELECT 1"))
    except SQLAlchemyError:
        return False
    return True
