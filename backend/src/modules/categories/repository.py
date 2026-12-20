"""SQLAlchemy data-access queries for `negocio.categorias`."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from modules.categories.models import Category


def list_categories(session: Session, *, include_inactive: bool = True) -> list[Category]:
    """Return categories ordered by primary key (preserving the curated seed order)."""
    stmt = select(Category)
    if not include_inactive:
        stmt = stmt.where(Category.activa.is_(True))
    stmt = stmt.order_by(Category.id_categoria.asc())
    return list(session.scalars(stmt).all())


def get_category_by_id(
    session: Session,
    *,
    category_id: int,
    for_update: bool = False,
) -> Category | None:
    """Return a category by primary key, optionally acquiring a `FOR UPDATE` row lock."""
    stmt = select(Category).where(Category.id_categoria == category_id)
    if for_update:
        stmt = stmt.with_for_update()
    return session.scalar(stmt)


def get_category_by_name(session: Session, *, nombre: str) -> Category | None:
    """Look up a category case-insensitively by its normalized name."""
    stmt = select(Category).where(func.lower(Category.nombre) == nombre.lower())
    return session.scalar(stmt)


def count_active_categories(session: Session, *, for_update: bool = False) -> int:
    """Return how many categories are currently active (optionally row-locking active rows)."""
    if for_update:
        # Lock active rows in deterministic PK order before counting; PostgreSQL forbids
        # `FOR UPDATE` directly on aggregate `COUNT(*)`.
        locked_stmt = (
            select(Category.id_categoria)
            .where(Category.activa.is_(True))
            .order_by(Category.id_categoria.asc())
            .with_for_update()
        )
        return len(session.scalars(locked_stmt).all())

    stmt = select(func.count()).select_from(Category).where(Category.activa.is_(True))
    return int(session.scalar(stmt) or 0)


def create_category(session: Session, *, nombre: str) -> Category:
    """Stage a new active category row and flush so its generated PK and DB constraints apply."""
    category = Category(nombre=nombre, activa=True)
    session.add(category)
    session.flush()
    return category


def save_category(session: Session, *, category: Category) -> Category:
    """Flush in-place updates on an existing category row so DB constraints run before commit."""
    session.add(category)
    session.flush()
    return category
