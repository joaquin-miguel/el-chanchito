"""Repository for the ``negocio.categorias`` catalog table."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from repositories.models import Category


def list_all(session: Session) -> list[Category]:
    """Return every category ordered by id."""
    statement = select(Category).order_by(Category.id)
    return list(session.scalars(statement))


def get_by_name(session: Session, name: str) -> Category | None:
    """Find a category by name (case-insensitive)."""
    statement = select(Category).where(func.lower(Category.name) == name.lower())
    return session.scalar(statement)


def get_by_id(session: Session, category_id: int) -> Category | None:
    """Find a category by its primary key."""
    return session.get(Category, category_id)
