"""FastAPI router for expense categories (`/api/v1/categories`)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status
from sqlalchemy.orm import Session

from core.db import get_db
from modules.categories import service
from modules.categories.schemas import (
    CategoryCreateRequest,
    CategoryResponse,
    CategoryUpdateRequest,
)

categories_router = APIRouter(prefix="/categories", tags=["categories"])


@categories_router.get(
    "",
    response_model=list[CategoryResponse],
    summary="List expense categories",
)
def list_categories(
    db: Annotated[Session, Depends(get_db)],
    include_inactive: Annotated[
        bool,
        Query(description="Include deactivated categories (needed to resolve historical labels)."),
    ] = True,
) -> list[CategoryResponse]:
    categories = service.list_categories(db, include_inactive=include_inactive)
    return [CategoryResponse.model_validate(category) for category in categories]


@categories_router.post(
    "",
    response_model=CategoryResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new expense category",
)
def create_category(
    payload: CategoryCreateRequest,
    db: Annotated[Session, Depends(get_db)],
) -> CategoryResponse:
    category = service.create_category(db, nombre=payload.nombre)
    return CategoryResponse.model_validate(category)


@categories_router.patch(
    "/{category_id}",
    response_model=CategoryResponse,
    summary="Rename or activate/deactivate an expense category",
)
def update_category(
    category_id: Annotated[int, Path(ge=1)],
    payload: CategoryUpdateRequest,
    db: Annotated[Session, Depends(get_db)],
) -> CategoryResponse:
    category = service.update_category(
        db,
        category_id=category_id,
        nombre=payload.nombre,
        activa=payload.activa,
    )
    return CategoryResponse.model_validate(category)
