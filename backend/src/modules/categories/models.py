"""SQLAlchemy ORM model for expense categories (`negocio.categorias`)."""

from __future__ import annotations

from sqlalchemy import Boolean, CheckConstraint, Index, Integer, String, func, text
from sqlalchemy.orm import Mapped, mapped_column

from core.db import Base

CATEGORY_NAME_MAX_LENGTH = 60


class Category(Base):
    """Catalog of expense categories; names are unique case-insensitively."""

    __tablename__ = "categorias"
    __table_args__ = (CheckConstraint("btrim(nombre) <> ''", name="nombre_not_blank"),)

    id_categoria: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )
    nombre: Mapped[str] = mapped_column(
        String(CATEGORY_NAME_MAX_LENGTH),
        nullable=False,
    )
    activa: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )


# Expression index enforces case-insensitive uniqueness while keeping display casing for the UI.
Index(
    "uq_categorias_nombre_lower",
    func.lower(Category.nombre),
    unique=True,
)
