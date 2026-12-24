"""Seed AAA tests for payment methods metadata rules, normalization, and active-state guards."""

from __future__ import annotations

import pytest
from sqlalchemy.orm import Session

from core.errors import ValidationDomainError
from modules.payment_methods import repository, service
from modules.payment_methods.models import PaymentMethod


def test_create_payment_method_normalizes_name_and_last_digits_for_credit_card(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange: empty catalog with repository double returning a persisted credit card row.
    commits: list[str] = []
    monkeypatch.setattr(repository, "get_payment_method_by_name", lambda _s, *, nombre: None)

    def _fake_create(
        _session: Session,
        *,
        nombre: str,
        tipo: str,
        ultimos_digitos: str | None,
        dia_cierre: int | None,
        dia_vencimiento: int | None,
    ) -> PaymentMethod:
        return PaymentMethod(
            id_medio_pago=1,
            nombre=nombre,
            tipo=tipo,
            ultimos_digitos=ultimos_digitos,
            dia_cierre=dia_cierre,
            dia_vencimiento=dia_vencimiento,
            activo=True,
        )

    monkeypatch.setattr(repository, "create_payment_method", _fake_create)
    session = Session()
    monkeypatch.setattr(session, "commit", lambda: commits.append("commit"))

    # Act: create a credit card with messy whitespace around display name and 4-digit suffix.
    created = service.create_payment_method(
        session,
        nombre="  Visa   Galicia  ",
        tipo="credito",
        ultimos_digitos=" 4821 ",
        dia_cierre=24,
        dia_vencimiento=5,
    )

    # Assert: display casing and normalized digits persist cleanly in a single commit.
    assert created.id_medio_pago == 1
    assert created.nombre == "Visa Galicia"
    assert created.tipo == "credito"
    assert created.ultimos_digitos == "4821"
    assert created.dia_cierre == 24
    assert created.dia_vencimiento == 5
    assert created.activo is True
    assert commits == ["commit"]


def test_create_payment_method_rejects_card_and_credit_only_metadata_on_incompatible_types(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange: unbound session tracking commits to confirm invalid writes never persist.
    session = Session()
    commits: list[str] = []
    monkeypatch.setattr(session, "commit", lambda: commits.append("commit"))

    # Act & Assert: `dia_cierre` is forbidden on debit cards and `ultimos_digitos` on cash.
    with pytest.raises(ValidationDomainError) as debit_exc:
        service.create_payment_method(
            session,
            nombre="Débito Banco",
            tipo="debito",
            ultimos_digitos="1234",
            dia_cierre=20,
        )
    assert debit_exc.value.code == "invalid_credit_card_metadata"

    with pytest.raises(ValidationDomainError) as cash_exc:
        service.create_payment_method(
            session,
            nombre="Efectivo",
            tipo="efectivo",
            ultimos_digitos="9999",
        )
    assert cash_exc.value.code == "invalid_card_metadata"

    with pytest.raises(ValidationDomainError) as removed_type_exc:
        service.create_payment_method(
            session,
            nombre="Transferencia",
            tipo="transferencia",
        )
    assert removed_type_exc.value.code == "invalid_payment_method_type"
    assert commits == []


def test_ensure_payment_method_active_rejects_inactive_while_exists_allows_historical(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange: a historical credit card has been soft-deactivated.
    inactive = PaymentMethod(
        id_medio_pago=4,
        nombre="Visa Vieja",
        tipo="credito",
        ultimos_digitos="1234",
        dia_cierre=20,
        dia_vencimiento=2,
        activo=False,
    )
    monkeypatch.setattr(
        repository,
        "get_payment_method_by_id",
        lambda _s, *, payment_method_id, for_update=False: (
            inactive if payment_method_id == 4 else None
        ),
    )
    session = Session()

    # Act & Assert: new assignments are blocked, while historical lookups still resolve metadata.
    with pytest.raises(ValidationDomainError) as exc_info:
        service.ensure_payment_method_active(session, payment_method_id=4)
    assert exc_info.value.code == "payment_method_inactive"

    info = service.ensure_payment_method_exists(session, payment_method_id=4)
    assert info.id_medio_pago == 4
    assert info.nombre == "Visa Vieja"
    assert info.activo is False
