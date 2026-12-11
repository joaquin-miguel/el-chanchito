"""Pydantic v2 HTTP request/response schemas for expense category endpoints."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from modules.categories.models import CATEGORY_NAME_MAX_LENGTH


class CategoryCreateRequest(BaseModel):
    """Payload submitted to `POST /api/v1/categories`."""

    nombre: str = Field(
        min_length=1,
        max_length=CATEGORY_NAME_MAX_LENGTH,
        description="Display name for the category (trimmed and unique case-insensitively).",
    )


class CategoryResponse(BaseModel):
    """Serialized category returned by `GET` and `POST /api/v1/categories`."""

    model_config = ConfigDict(from_attributes=True)

    id_categoria: int
    nombre: str
