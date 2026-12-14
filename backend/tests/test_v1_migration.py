"""Seed AAA tests for T4.4 v1 -> v2 migration rules, SCD2 overlap detection, and cent audit."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal

from core.clock import APP_TIMEZONE
from scripts.v1_migration import (
    ExistingV2Category,
    V1CategoryRow,
    V1Dataset,
    V1FixedExpenseRow,
    V1InstallmentRow,
    V1RateRow,
    V1SettingRow,
    V1TripItemRow,
    V1TripRow,
    V1VariableExpenseRow,
    build_migration_plan,
    compare_audit_snapshots,
)


def test_build_migration_plan_normalizes_categories_rates_trip_ars_and_art_timestamps() -> None:
    # Arrange: synthetic v1 dataset exercising case-insensitive category matching, legacy setting
    # filtering, DolarAPI `bolsa -> mep` alias, blank optional concept, and ARS trip manual rate.
    existing_v2 = (ExistingV2Category(id_categoria=3, nombre="Comida"),)
    utc_ts = datetime(2026, 3, 15, 18, 30, tzinfo=UTC)
    dataset = V1Dataset(
        categories=(
            V1CategoryRow(id=7, nombre="  comida "),
            V1CategoryRow(id=9, nombre="Mascotas"),
        ),
        settings=(
            V1SettingRow(clave="dolar_referencia", valor="OFICIAL", actualizado_en=utc_ts),
            V1SettingRow(clave="legacy_theme", valor="dark", actualizado_en=utc_ts),
        ),
        rates=(
            V1RateRow(
                id=1,
                fecha=date(2026, 3, 15),
                moneda="USD ",
                tipo="bolsa",
                compra=Decimal("1200.50"),
                venta=Decimal("1210.75"),
                fuente="dolarapi",
                actualizado_en=utc_ts,
            ),
            V1RateRow(
                id=2,
                fecha=date(2026, 3, 15),
                moneda="USD",
                tipo="blue",
                compra=Decimal("1250.00"),
                venta=Decimal("1270.00"),
                fuente="dolarapi",
                actualizado_en=utc_ts,
            ),
            V1RateRow(
                id=3,
                fecha=date(2026, 3, 15),
                moneda="EUR",
                tipo="oficial",
                compra=Decimal("1300.00"),
                venta=Decimal("1320.00"),
                fuente="dolarapi",
                actualizado_en=utc_ts,
            ),
        ),
        variable_expenses=(
            V1VariableExpenseRow(
                id=10,
                fecha=date(2026, 3, 15),
                concepto="   ",
                categoria_id=7,
                monto=Decimal("2500.50"),
            ),
        ),
        trips=(
            V1TripRow(
                id=4,
                nombre="Escapada Sur",
                destino="Bariloche",
                fecha_inicio=date(2026, 7, 10),
                fecha_fin=date(2026, 7, 15),
                notas="  ",
            ),
        ),
        trip_items=(
            V1TripItemRow(
                id=40,
                viaje_id=4,
                categoria="Alojamiento",
                concepto="Cabana",
                monto=Decimal("180000.00"),
                moneda="ARS ",
                estado="PAGADO",
                tipo_cambio_manual=Decimal("1.0000"),
            ),
            V1TripItemRow(
                id=41,
                viaje_id=4,
                categoria="Vuelo",
                concepto="Pasajes",
                monto=Decimal("320.00"),
                moneda="usd",
                estado="reservado",
                tipo_cambio_manual=None,
            ),
        ),
    )

    # Act: run the pure transformation and validation planner without touching any database.
    plan = build_migration_plan(dataset, existing_v2_categories=existing_v2)

    # Assert: zero blocking errors, exact remappings/normalizations, ART timezone, and warnings.
    assert plan.has_errors is False
    assert plan.category_resolutions[7].existing_v2_id == 3
    assert plan.category_resolutions[9].existing_v2_id is None
    assert plan.categories_to_create == ("Mascotas",)

    assert len(plan.settings) == 1
    assert plan.settings[0].clave == "dolar_referencia"
    assert plan.settings[0].valor == "oficial"
    assert plan.settings[0].updated_at.tzinfo == APP_TIMEZONE
    assert plan.skipped_setting_keys == ("legacy_theme",)

    assert len(plan.rates) == 1
    assert plan.rates[0].tipo == "mep"
    assert plan.rates[0].moneda == "USD"
    assert plan.rates[0].actualizado_en.tzinfo == APP_TIMEZONE
    assert plan.skipped_rates_by_reason == {"moneda=EUR": 1, "tipo=blue": 1}

    assert plan.variable_expenses[0].concepto is None
    assert plan.trips[0].notas is None
    assert plan.trip_items[0].moneda == "ARS"
    assert plan.trip_items[0].estado == "pagado"
    assert plan.trip_items[0].tipo_cambio_manual is None
    assert any(
        issue.severity == "warning" and issue.table == "viaje_items" for issue in plan.issues
    )


def test_build_migration_plan_rejects_overlapping_fixed_expenses_case_insensitively() -> None:
    # Arrange: two v1 fixed expense versions for the same concept (differing only in casing)
    # whose inclusive ranges collide on 2025-03-01 (forbidden by v2's GiST exclusion constraint).
    existing_v2 = (ExistingV2Category(id_categoria=2, nombre="Servicios"),)
    dataset = V1Dataset(
        categories=(V1CategoryRow(id=1, nombre="Servicios"),),
        fixed_expenses=(
            V1FixedExpenseRow(
                id=101,
                concepto="Internet",
                categoria_id=1,
                monto=Decimal("25000.00"),
                moneda="ARS",
                vigente_desde=date(2025, 1, 1),
                vigente_hasta=date(2025, 3, 1),
            ),
            V1FixedExpenseRow(
                id=102,
                concepto="internet",
                categoria_id=1,
                monto=Decimal("30000.00"),
                moneda="ARS",
                vigente_desde=date(2025, 3, 1),
                vigente_hasta=None,
            ),
        ),
    )

    # Act: validate the v1 dataset against v2 SCD2 non-overlap rules.
    plan = build_migration_plan(dataset, existing_v2_categories=existing_v2)

    # Assert: overlap is caught as a blocking error referencing both conflicting v1 row IDs.
    assert plan.has_errors is True
    assert len(plan.errors) == 1
    assert plan.errors[0].table == "gastos_fijos"
    assert "101" in plan.errors[0].row_ref
    assert "102" in plan.errors[0].row_ref


def test_compare_audit_snapshots_detects_single_cent_installment_schedule_drift() -> None:
    # Arrange: compute expected audit for a $100.00 / 3-installment purchase (33.34 + 33.33 + 33.33)
    # and simulate a 1-cent drift in the first scheduled month read back from v2.
    existing_v2 = (ExistingV2Category(id_categoria=8, nombre="Compras"),)
    dataset = V1Dataset(
        categories=(V1CategoryRow(id=5, nombre="Compras"),),
        installments=(
            V1InstallmentRow(
                id=200,
                concepto="Auriculares",
                categoria_id=5,
                monto_total=Decimal("100.00"),
                moneda="ARS",
                cant_cuotas=3,
                mes_primera_cuota=date(2026, 4, 1),
                tasa_interes_pct=Decimal("0.0000"),
                monto_cuota_real=None,
                fecha_compra=date(2026, 3, 20),
            ),
        ),
    )
    plan = build_migration_plan(dataset, existing_v2_categories=existing_v2)
    expected = plan.expected_audit

    drifted_schedule = dict(expected.installment_schedule_by_month_currency)
    drifted_schedule[(date(2026, 4, 1), "ARS")] = Decimal("33.33")
    drifted_actual = replace(expected, installment_schedule_by_month_currency=drifted_schedule)

    # Act: compare expected audit against both an exact copy and the 1-cent-drifted snapshot.
    exact_mismatches = compare_audit_snapshots(expected, expected)
    drifted_mismatches = compare_audit_snapshots(expected, drifted_actual)

    # Assert: exact match has zero mismatches; a single cent difference is flagged explicitly.
    assert exact_mismatches == []
    assert len(drifted_mismatches) == 1
    assert "v_cuotas_mensuales.by_month_currency" in drifted_mismatches[0]
    assert "-0.01" in drifted_mismatches[0]
