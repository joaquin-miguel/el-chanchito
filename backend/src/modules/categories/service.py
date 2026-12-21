"""Use cases and domain rules for expense categories."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from core.errors import ConflictError, NotFoundError, ValidationDomainError
from modules.categories import repository
from modules.categories.models import CATEGORY_NAME_MAX_LENGTH, Category


@dataclass(frozen=True, slots=True)
class CategoryInfo:
    """Read-only cross-module category snapshot (avoids leaking ORM entities)."""

    id_categoria: int
    nombre: str
    activa: bool


def normalize_and_validate_category_name(raw_name: str) -> str:
    """Trim and collapse internal whitespace, preserving display casing within column bounds."""
    normalized = " ".join(raw_name.split())
    if not normalized:
        raise ValidationDomainError(
            "Category name cannot be blank.",
            code="invalid_category_name",
        )
    if len(normalized) > CATEGORY_NAME_MAX_LENGTH:
        raise ValidationDomainError(
            f"Category name must be at most {CATEGORY_NAME_MAX_LENGTH} characters.",
            code="invalid_category_name_length",
        )
    return normalized


def list_categories(session: Session, *, include_inactive: bool = True) -> list[Category]:
    """Return categories ordered by creation/seed order, optionally omitting inactive ones."""
    return repository.list_categories(session, include_inactive=include_inactive)


def get_category_info_map(
    session: Session,
    *,
    include_inactive: bool = True,
) -> dict[int, CategoryInfo]:
    """Return detached read-only category metadata keyed by `id_categoria` for other modules."""
    categories = repository.list_categories(session, include_inactive=include_inactive)
    return {
        cat.id_categoria: CategoryInfo(
            id_categoria=cat.id_categoria,
            nombre=cat.nombre,
            activa=cat.activa,
        )
        for cat in categories
    }


def ensure_category_exists(session: Session, *, category_id: int) -> None:
    """Verify a category exists (active or inactive) without leaking ORM models cross-module."""
    if repository.get_category_by_id(session, category_id=category_id) is None:
        raise NotFoundError(
            f"Category {category_id} was not found.",
            code="category_not_found",
        )


def ensure_category_active(session: Session, *, category_id: int) -> CategoryInfo:
    """Verify a category exists and is active, returning its detached read-only metadata."""
    category = repository.get_category_by_id(session, category_id=category_id)
    if category is None:
        raise NotFoundError(
            f"Category {category_id} was not found.",
            code="category_not_found",
        )
    if not category.activa:
        raise ValidationDomainError(
            f"Category '{category.nombre}' is inactive and cannot be assigned to new records.",
            code="category_inactive",
        )
    return CategoryInfo(
        id_categoria=category.id_categoria,
        nombre=category.nombre,
        activa=category.activa,
    )


def create_category(session: Session, *, nombre: str) -> Category:
    """Create a new active category enforcing case-insensitive uniqueness."""
    normalized_name = normalize_and_validate_category_name(nombre)

    if repository.get_category_by_name(session, nombre=normalized_name) is not None:
        raise ConflictError(
            f"Category '{normalized_name}' already exists.",
            code="category_already_exists",
        )

    try:
        category = repository.create_category(session, nombre=normalized_name)
        session.commit()
    except IntegrityError as exc:
        # Defensive guard against concurrent inserts racing into the case-insensitive unique index.
        session.rollback()
        raise ConflictError(
            f"Category '{normalized_name}' already exists.",
            code="category_already_exists",
        ) from exc

    return category


def update_category(
    session: Session,
    *,
    category_id: int,
    nombre: str | None = None,
    activa: bool | None = None,
) -> Category:
    """Rename and/or activate/deactivate a category without breaking historical references."""
    if nombre is None and activa is None:
        raise ValidationDomainError(
            "Provide at least one field to update ('nombre' or 'activa').",
            code="empty_category_update",
        )

    # When deactivating, lock all active rows in ascending PK order first to close any
    # concurrent TOCTOU window that could leave zero active categories (and avoid deadlocks).
    locked_active_count: int | None = None
    if activa is False:
        locked_active_count = repository.count_active_categories(session, for_update=True)

    category = repository.get_category_by_id(session, category_id=category_id, for_update=True)
    if category is None:
        raise NotFoundError(
            f"Category {category_id} was not found.",
            code="category_not_found",
        )

    normalized_name: str | None = None
    if nombre is not None:
        normalized_name = normalize_and_validate_category_name(nombre)
        existing = repository.get_category_by_name(session, nombre=normalized_name)
        if existing is not None and existing.id_categoria != category.id_categoria:
            raise ConflictError(
                f"Category '{normalized_name}' already exists.",
                code="category_already_exists",
            )

    # Guard: keep at least one active category so web and Telegram can always record expenses.
    if activa is False and category.activa and (locked_active_count or 0) <= 1:
        raise ValidationDomainError(
            "At least one active category must remain.",
            code="last_active_category",
        )

    if normalized_name is not None:
        category.nombre = normalized_name
    if activa is not None:
        category.activa = activa

    try:
        repository.save_category(session, category=category)
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        conflict_label = normalized_name or category.nombre
        raise ConflictError(
            f"Category '{conflict_label}' already exists.",
            code="category_already_exists",
        ) from exc

    return category
