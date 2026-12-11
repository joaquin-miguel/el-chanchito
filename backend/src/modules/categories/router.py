"""FastAPI router for expense categories (`/api/v1/categories`)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from core.db import get_db
from modules.categories import service
from modules.categories.schemas import CategoryCreateRequest, CategoryResponse

categories_router = APIRouter(prefix="/categories", tags=["categories"])


@categories_router.get(
    "",
    response_model=list[CategoryResponse],
    summary="List all expense categories",
)
def list_categories(
    db: Annotated[Session, Depends(get_db)],
) -> list[CategoryResponse]:
    categories = service.list_categories(db)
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
