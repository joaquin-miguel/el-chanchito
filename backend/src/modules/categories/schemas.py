"""Pydantic v2 HTTP request/response schemas for expense category endpoints."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, model_validator

from modules.categories.models import CATEGORY_NAME_MAX_LENGTH


class CategoryCreateRequest(BaseModel):
    """Payload submitted to `POST /api/v1/categories`."""

    nombre: str = Field(
        min_length=1,
        max_length=CATEGORY_NAME_MAX_LENGTH,
        description="Display name for the category (trimmed and unique case-insensitively).",
    )


class CategoryUpdateRequest(BaseModel):
    """Partial update payload submitted to `PATCH /api/v1/categories/{category_id}`."""

    nombre: str | None = Field(
        default=None,
        min_length=1,
        max_length=CATEGORY_NAME_MAX_LENGTH,
        description="Updated display name (trimmed and unique case-insensitively).",
    )
    activa: bool | None = Field(
        default=None,
        description="Set to false to soft-deactivate without breaking historical movements.",
    )

    @model_validator(mode="after")
    def validate_non_empty_patch(self) -> CategoryUpdateRequest:
        """Require at least one mutable field in a PATCH payload."""
        if self.nombre is None and self.activa is None:
            raise ValueError("Provide at least one field to update ('nombre' or 'activa').")
        return self


class CategoryResponse(BaseModel):
    """Serialized category returned by `/api/v1/categories` endpoints."""

    model_config = ConfigDict(from_attributes=True)

    id_categoria: int
    nombre: str
    activa: bool
