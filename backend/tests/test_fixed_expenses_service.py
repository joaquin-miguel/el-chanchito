"""Seed AAA tests for T3.1 fixed expenses SCD2 versioning and overlap rejection."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy.orm import Session

from core.errors import ConflictError
from modules.categories import service as categories_service
from modules.fixed_expenses import repository, service
from modules.fixed_expenses.models import FixedExpense, FixedExpenseCurrency


class _InMemoryFixedExpenseStore:
    """Isolated in-memory store mirroring `negocio.gastos_fijos` SCD2 semantics without DB I/O."""

    def __init__(self, initial_rows: list[FixedExpense] | None = None) -> None:
        self.rows: list[FixedExpense] = list(initial_rows or [])
        self._next_id = max((row.id_gasto_fijo for row in self.rows), default=0) + 1
        self.events: list[str] = []

    def get_by_id(
        self,
        _session: Session,
        *,
        fixed_expense_id: int,
        for_update: bool = False,
    ) -> FixedExpense | None:
        _ = for_update
        return next(
            (row for row in self.rows if row.id_gasto_fijo == fixed_expense_id),
            None,
        )

    def has_overlap(
        self,
        _session: Session,
        *,
        concepto: str,
        vigente_desde: date,
        vigente_hasta: date | None,
        exclude_id: int | None = None,
    ) -> bool:
        target_concept = concepto.lower()
        for row in self.rows:
            if exclude_id is not None and row.id_gasto_fijo == exclude_id:
                continue
            if row.concepto.lower() != target_concept:
                continue
            ends_on_or_after_start = row.vigente_hasta is None or row.vigente_hasta >= vigente_desde
            starts_on_or_before_end = vigente_hasta is None or row.vigente_desde <= vigente_hasta
            if ends_on_or_after_start and starts_on_or_before_end:
                return True
        return False

    def create(
        self,
        _session: Session,
        *,
        concepto: str,
        categoria_id: int,
        monto: Decimal,
        moneda: FixedExpenseCurrency,
        vigente_desde: date,
        vigente_hasta: date | None,
        medio_pago_id: int | None = None,
    ) -> FixedExpense:
        row = FixedExpense(
            id_gasto_fijo=self._next_id,
            concepto=concepto,
            categoria_id=categoria_id,
            medio_pago_id=medio_pago_id,
            monto=monto,
            moneda=moneda,
            vigente_desde=vigente_desde,
            vigente_hasta=vigente_hasta,
        )
        self._next_id += 1
        self.rows.append(row)
        self.events.append("insert")
        return row

    def save(
        self,
        _session: Session,
        *,
        fixed_expense: FixedExpense,
    ) -> FixedExpense:
        self.events.append("update")
        return fixed_expense


def _wire_in_memory_store(
    monkeypatch: pytest.MonkeyPatch,
    store: _InMemoryFixedExpenseStore,
) -> tuple[Session, list[str]]:
    """Patch repository and category checks so tests exercise pure service logic."""
    monkeypatch.setattr(
        categories_service,
        "ensure_category_active",
        lambda _session, *, category_id: None,
    )
    monkeypatch.setattr(repository, "get_fixed_expense_by_id", store.get_by_id)
    monkeypatch.setattr(repository, "has_overlapping_fixed_expense", store.has_overlap)
    monkeypatch.setattr(repository, "create_fixed_expense", store.create)
    monkeypatch.setattr(repository, "save_fixed_expense", store.save)

    session = Session()
    monkeypatch.setattr(session, "commit", lambda: store.events.append("commit"))
    monkeypatch.setattr(session, "rollback", lambda: store.events.append("rollback"))
    return session, store.events


def test_update_fixed_expense_amount_closes_previous_and_opens_new_without_overlap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange: seed an active monthly rent fixed expense open since 2026-01-01.
    existing = FixedExpense(
        id_gasto_fijo=1,
        concepto="Alquiler",
        categoria_id=1,
        monto=Decimal("500000.00"),
        moneda="ARS",
        vigente_desde=date(2026, 1, 1),
        vigente_hasta=None,
    )
    store = _InMemoryFixedExpenseStore([existing])
    session, events = _wire_in_memory_store(monkeypatch, store)

    # Act: update the amount starting 2026-03-01 (SCD2 atomic transition).
    previous_version, new_version = service.update_fixed_expense_amount(
        session,
        fixed_expense_id=1,
        monto=Decimal("620000.00"),
        vigente_desde=date(2026, 3, 1),
    )

    # Assert: old row closes the exact day before, new row opens with new amount, in atomic order.
    assert previous_version.id_gasto_fijo == 1
    assert previous_version.monto == Decimal("500000.00")
    assert previous_version.vigente_desde == date(2026, 1, 1)
    assert previous_version.vigente_hasta == date(2026, 2, 28)

    assert new_version.id_gasto_fijo == 2
    assert new_version.concepto == "Alquiler"
    assert new_version.categoria_id == 1
    assert new_version.monto == Decimal("620000.00")
    assert new_version.moneda == "ARS"
    assert new_version.vigente_desde == date(2026, 3, 1)
    assert new_version.vigente_hasta is None
    assert events == ["update", "insert", "commit"]


def test_create_fixed_expense_overlapping_date_range_raises_conflict_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange: an existing closed range for "Internet" covers all of Q1 2026.
    existing = FixedExpense(
        id_gasto_fijo=1,
        concepto="Internet",
        categoria_id=2,
        monto=Decimal("32000.00"),
        moneda="ARS",
        vigente_desde=date(2026, 1, 1),
        vigente_hasta=date(2026, 3, 31),
    )
    store = _InMemoryFixedExpenseStore([existing])
    session, events = _wire_in_memory_store(monkeypatch, store)

    # Act & Assert: creating an overlapping range (even with different casing) raises ConflictError.
    with pytest.raises(ConflictError) as exc_info:
        service.create_fixed_expense(
            session,
            concepto="  internet ",
            categoria_id=2,
            monto=Decimal("38000.00"),
            moneda="ARS",
            vigente_desde=date(2026, 3, 31),
            vigente_hasta=None,
        )

    assert exc_info.value.code == "fixed_expense_overlap"
    assert len(store.rows) == 1
    assert events == []
