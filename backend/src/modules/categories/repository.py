"""SQLAlchemy data-access queries for `negocio.categorias`."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from modules.categories.models import Category


def list_categories(session: Session) -> list[Category]:
    """Return all categories ordered by primary key (preserving the curated seed order)."""
    stmt = select(Category).order_by(Category.id_categoria.asc())
    return list(session.scalars(stmt).all())


def get_category_by_id(session: Session, *, category_id: int) -> Category | None:
    """Return a category by primary key, or None if it does not exist."""
    stmt = select(Category).where(Category.id_categoria == category_id)
    return session.scalar(stmt)


def get_category_by_name(session: Session, *, nombre: str) -> Category | None:
    """Look up a category case-insensitively by its normalized name."""
    stmt = select(Category).where(func.lower(Category.nombre) == nombre.lower())
    return session.scalar(stmt)


def create_category(session: Session, *, nombre: str) -> Category:
    """Stage a new category row and flush so its generated PK and DB constraints apply."""
    category = Category(nombre=nombre)
    session.add(category)
    session.flush()
    return category
