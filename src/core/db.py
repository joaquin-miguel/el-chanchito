"""Database engine, declarative base and session management (SQLAlchemy 2.0, sync, psycopg 3)."""

from collections.abc import Iterator
from contextlib import contextmanager
from decimal import Decimal
from functools import lru_cache
from typing import Final

from sqlalchemy import Engine, MetaData, Numeric, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from core.clock import TIMEZONE_NAME
from core.config import get_settings

# Operational schema: tables written by the app (dbt owns `analytics`).
OPERATIONAL_SCHEMA: Final = "negocio"

MONEY_PRECISION: Final = 14
MONEY_SCALE: Final = 2

# Deterministic constraint names: migrations stay reproducible and diffs stay readable.
NAMING_CONVENTION: Final = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Declarative base for every ORM model of the operational schema."""

    metadata = MetaData(schema=OPERATIONAL_SCHEMA, naming_convention=NAMING_CONVENTION)
    # Any ``Mapped[Decimal]`` without an explicit type is money: NUMERIC, never float.
    type_annotation_map = {  # noqa: RUF012  # SQLAlchemy reads this class attribute
        Decimal: Numeric(MONEY_PRECISION, MONEY_SCALE, asdecimal=True),
    }


def create_db_engine(url: str, *, search_path: str | None = None) -> Engine:
    """Build an engine whose sessions always run in the system timezone.

    Args:
        url: SQLAlchemy URL (``postgresql+psycopg://...``).
        search_path: optional override of the role's ``search_path`` for every session.
    """
    options = f"-c timezone={TIMEZONE_NAME}"
    if search_path is not None:
        options += f" -c search_path={search_path}"
    return create_engine(
        url,
        pool_pre_ping=True,
        pool_recycle=300,
        connect_args={"options": options},
    )


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    """Return the process-wide engine for the application role."""
    return create_db_engine(get_settings().database_url.get_secret_value())


@lru_cache(maxsize=1)
def get_session_factory() -> sessionmaker[Session]:
    """Return the process-wide session factory."""
    return sessionmaker(bind=get_engine(), expire_on_commit=False)


@contextmanager
def session_scope() -> Iterator[Session]:
    """Provide a transactional scope: commit on success, rollback on any error."""
    session = get_session_factory()()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_session() -> Iterator[Session]:
    """FastAPI dependency yielding a transactional session."""
    with session_scope() as session:
        yield session
