"""Use cases and domain rules for expense categories."""

from __future__ import annotations

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from core.errors import ConflictError, NotFoundError, ValidationDomainError
from modules.categories import repository
from modules.categories.models import CATEGORY_NAME_MAX_LENGTH, Category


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


def list_categories(session: Session) -> list[Category]:
    """Return all available categories ordered by creation/seed order."""
    return repository.list_categories(session)


def ensure_category_exists(session: Session, *, category_id: int) -> None:
    """Verify a category exists or raise `NotFoundError` without leaking ORM models cross-module."""
    if repository.get_category_by_id(session, category_id=category_id) is None:
        raise NotFoundError(
            f"Category {category_id} was not found.",
            code="category_not_found",
        )


def create_category(session: Session, *, nombre: str) -> Category:
    """Create a new category enforcing case-insensitive uniqueness."""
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
