"""Seed AAA tests for category rename, soft-deactivation, and active-category guards."""

from __future__ import annotations

import pytest
from sqlalchemy.orm import Session

from core.errors import ValidationDomainError
from modules.categories import repository, service
from modules.categories.models import Category


def test_update_category_renames_preserving_id_and_allows_case_change(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange: seed an existing active category whose name differs only by casing and whitespace.
    category = Category(id_categoria=3, nombre="comida", activa=True)
    commits: list[str] = []

    monkeypatch.setattr(
        repository,
        "get_category_by_id",
        lambda _session, *, category_id, for_update=False: category if category_id == 3 else None,
    )
    monkeypatch.setattr(
        repository,
        "get_category_by_name",
        lambda _session, *, nombre: category if nombre.lower() == category.nombre.lower() else None,
    )
    monkeypatch.setattr(
        repository,
        "save_category",
        lambda _session, *, category: category,
    )

    session = Session()
    monkeypatch.setattr(session, "commit", lambda: commits.append("commit"))

    # Act: rename the category with normalized spacing and updated capitalization.
    updated = service.update_category(session, category_id=3, nombre="  Comida  ")

    # Assert: primary key and active state stay intact while display casing updates cleanly.
    assert updated.id_categoria == 3
    assert updated.nombre == "Comida"
    assert updated.activa is True
    assert commits == ["commit"]


def test_update_category_deactivate_last_active_raises_validation_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange: only one active category remains in the catalog.
    last_active = Category(id_categoria=1, nombre="Otros", activa=True)
    commits: list[str] = []

    monkeypatch.setattr(
        repository,
        "get_category_by_id",
        lambda _session, *, category_id, for_update=False: (
            last_active if category_id == 1 else None
        ),
    )
    monkeypatch.setattr(
        repository,
        "count_active_categories",
        lambda _session, *, for_update=False: 1,
    )

    session = Session()
    monkeypatch.setattr(session, "commit", lambda: commits.append("commit"))

    # Act & Assert: deactivating the sole active category is rejected without mutating state.
    with pytest.raises(ValidationDomainError) as exc_info:
        service.update_category(session, category_id=1, activa=False)

    assert exc_info.value.code == "last_active_category"
    assert last_active.activa is True
    assert commits == []


def test_ensure_category_active_rejects_inactive_category(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange: a historical category has been soft-deactivated.
    inactive = Category(id_categoria=9, nombre="Educación", activa=False)
    monkeypatch.setattr(
        repository,
        "get_category_by_id",
        lambda _session, *, category_id: inactive if category_id == 9 else None,
    )
    session = Session()

    # Act & Assert: new assignments are blocked, while historical existence checks still pass.
    with pytest.raises(ValidationDomainError) as exc_info:
        service.ensure_category_active(session, category_id=9)

    assert exc_info.value.code == "category_inactive"
    service.ensure_category_exists(session, category_id=9)
