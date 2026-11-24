"""Category catalog endpoints."""

from fastapi import APIRouter

from api.dependencies import DbSession
from domain.schemas import CategoryRead
from services import movements as movement_service

router = APIRouter(prefix="/categories", tags=["Categorías"])


@router.get(
    "",
    response_model=list[CategoryRead],
    summary="Listar categorías",
    description="Devuelve las categorías de gastos disponibles, ordenadas por id.",
)
def get_categories(session: DbSession) -> list[CategoryRead]:
    """Return every expense category."""
    return movement_service.list_categories(session)
