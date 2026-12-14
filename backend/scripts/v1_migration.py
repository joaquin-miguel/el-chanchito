"""Pure transformation, validation, and cent-exact reconciliation engine for v1 -> v2 migration.

Zero database I/O lives in this module so every domain rule (Decimal precision, ART timezone,
case-insensitive category mapping, SCD2 fixed-expense overlap detection, rate filtering, trip
FX normalization, and cent-exact audit comparison) can be unit-tested deterministically.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from core import clock
from core.errors import ValidationDomainError
from core.money import (
    EXCHANGE_RATE_PRECISION,
    EXCHANGE_RATE_SCALE,
    MAX_EXCHANGE_RATE,
    MAX_MONEY_AMOUNT,
    MONEY_QUANT,
    RATE_QUANT,
    ZERO_AMOUNT,
    ZERO_EXCHANGE_RATE,
    CurrencyCode,
    DollarRateType,
    round_half_up,
    to_decimal,
    validate_currency,
)
from core.months import ensure_month_start
from modules.installments.domain import (
    MAX_INSTALLMENTS,
    MAX_INTEREST_RATE_PCT,
    MIN_INSTALLMENTS,
    ZERO_RATE,
    build_installment_schedule,
    create_installment_terms,
)
from modules.trips.domain import (
    TripCurrency,
    TripItemStatus,
    validate_item_exchange_rate,
    validate_trip_currency,
    validate_trip_dates,
    validate_trip_item_status,
)

# Column limits mirrored from v2 Alembic migrations (single source of truth for validation).
CATEGORY_NAME_MAX_LENGTH = 60
CONCEPT_MAX_LENGTH = 120
SETTING_KEY_MAX_LENGTH = 60
SETTING_VALUE_MAX_LENGTH = 120
RATE_SOURCE_MAX_LENGTH = 30
TRIP_NAME_MAX_LENGTH = 120
TRIP_DESTINATION_MAX_LENGTH = 120
TRIP_NOTES_MAX_LENGTH = 500
TRIP_ITEM_CATEGORY_MAX_LENGTH = 60
TRIP_ITEM_CONCEPT_MAX_LENGTH = 120

VALID_INCOME_TYPES: frozenset[str] = frozenset({"sueldo", "bono", "otro"})
VALID_RATE_TYPES: frozenset[str] = frozenset({"mep", "oficial"})
RATE_TYPE_ALIASES: Mapping[str, DollarRateType] = {"bolsa": "mep"}
SUPPORTED_SETTING_KEYS: frozenset[str] = frozenset({"dolar_referencia"})
VALID_REFERENCE_DOLLARS: frozenset[str] = frozenset({"mep", "oficial"})
DEFAULT_RATE_SOURCE = "dolarapi"

IssueSeverity = Literal["error", "warning", "info"]


@dataclass(frozen=True, slots=True)
class MigrationIssue:
    """Structured validation error, warning, or informational note emitted during planning."""

    severity: IssueSeverity
    table: str
    row_ref: str
    message: str


# ---------------------------------------------------------------------------
# Raw rows extracted from v1 (`v1.negocio.*`) and existing v2 category catalog
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class ExistingV2Category:
    """Category already present in target v2 (`negocio.categorias`)."""

    id_categoria: int
    nombre: str


@dataclass(frozen=True, slots=True)
class V1CategoryRow:
    id: int
    nombre: str


@dataclass(frozen=True, slots=True)
class V1SettingRow:
    clave: str
    valor: str
    actualizado_en: datetime


@dataclass(frozen=True, slots=True)
class V1RateRow:
    id: int
    fecha: date
    moneda: str
    tipo: str
    compra: Decimal | None
    venta: Decimal
    fuente: str
    actualizado_en: datetime


@dataclass(frozen=True, slots=True)
class V1IncomeRow:
    id: int
    fecha: date
    concepto: str
    tipo: str
    monto: Decimal
    moneda: str


@dataclass(frozen=True, slots=True)
class V1VariableExpenseRow:
    id: int
    fecha: date
    concepto: str | None
    categoria_id: int
    monto: Decimal


@dataclass(frozen=True, slots=True)
class V1FixedExpenseRow:
    id: int
    concepto: str
    categoria_id: int
    monto: Decimal
    moneda: str
    vigente_desde: date
    vigente_hasta: date | None


@dataclass(frozen=True, slots=True)
class V1InstallmentRow:
    id: int
    concepto: str
    categoria_id: int
    monto_total: Decimal
    moneda: str
    cant_cuotas: int
    mes_primera_cuota: date
    tasa_interes_pct: Decimal
    monto_cuota_real: Decimal | None
    fecha_compra: date | None


@dataclass(frozen=True, slots=True)
class V1TripRow:
    id: int
    nombre: str
    destino: str
    fecha_inicio: date
    fecha_fin: date | None
    notas: str | None


@dataclass(frozen=True, slots=True)
class V1TripItemRow:
    id: int
    viaje_id: int
    categoria: str
    concepto: str
    monto: Decimal
    moneda: str
    estado: str
    tipo_cambio_manual: Decimal | None


@dataclass(frozen=True, slots=True)
class OmittedTableSummary:
    """Read-only summary of a v1 table intentionally omitted in v2."""

    table_name: str
    reason: str
    row_count: int
    totals: Mapping[str, Decimal] = field(default_factory=dict)
    date_range: tuple[date, date] | None = None


@dataclass(frozen=True, slots=True)
class V1Dataset:
    """Complete read-only snapshot extracted from `v1.negocio.*`."""

    categories: tuple[V1CategoryRow, ...] = ()
    settings: tuple[V1SettingRow, ...] = ()
    rates: tuple[V1RateRow, ...] = ()
    incomes: tuple[V1IncomeRow, ...] = ()
    variable_expenses: tuple[V1VariableExpenseRow, ...] = ()
    fixed_expenses: tuple[V1FixedExpenseRow, ...] = ()
    installments: tuple[V1InstallmentRow, ...] = ()
    trips: tuple[V1TripRow, ...] = ()
    trip_items: tuple[V1TripItemRow, ...] = ()
    omitted_tables: tuple[OmittedTableSummary, ...] = ()


# ---------------------------------------------------------------------------
# Validated target v2 rows ready for insertion
# ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class CategoryResolution:
    """Maps a v1 category ID either to an existing v2 ID or to a new category to insert."""

    v1_id: int
    normalized_name: str
    existing_v2_id: int | None
    v2_canonical_name: str


@dataclass(frozen=True, slots=True)
class V2SettingRow:
    clave: str
    valor: str
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class V2RateRow:
    source_id: int
    fecha: date
    moneda: Literal["USD"]
    tipo: DollarRateType
    compra: Decimal | None
    venta: Decimal
    fuente: str
    actualizado_en: datetime


@dataclass(frozen=True, slots=True)
class V2IncomeRow:
    source_id: int
    fecha: date
    concepto: str
    tipo: str
    monto: Decimal
    moneda: CurrencyCode


@dataclass(frozen=True, slots=True)
class V2VariableExpenseRow:
    source_id: int
    fecha: date
    concepto: str | None
    v1_categoria_id: int
    category_key: str
    monto: Decimal


@dataclass(frozen=True, slots=True)
class V2FixedExpenseRow:
    source_id: int
    concepto: str
    v1_categoria_id: int
    category_key: str
    monto: Decimal
    moneda: CurrencyCode
    vigente_desde: date
    vigente_hasta: date | None


@dataclass(frozen=True, slots=True)
class V2InstallmentRow:
    source_id: int
    concepto: str
    v1_categoria_id: int
    category_key: str
    monto_total: Decimal
    moneda: CurrencyCode
    cant_cuotas: int
    mes_primera_cuota: date
    tasa_interes_pct: Decimal
    monto_cuota_real: Decimal | None
    fecha_compra: date | None


@dataclass(frozen=True, slots=True)
class V2TripRow:
    source_id: int
    nombre: str
    destino: str
    fecha_inicio: date
    fecha_fin: date | None
    notas: str | None


@dataclass(frozen=True, slots=True)
class V2TripItemRow:
    source_id: int
    v1_viaje_id: int
    categoria: str
    concepto: str
    monto: Decimal
    moneda: TripCurrency
    estado: TripItemStatus
    tipo_cambio_manual: Decimal | None


@dataclass(frozen=True, slots=True)
class AuditSnapshot:
    """Cent-exact totals and row counts used to verify source plan == persisted v2 database."""

    row_counts: Mapping[str, int]
    settings_by_key: Mapping[str, str]
    rates_by_key: Mapping[tuple[date, str, str], tuple[Decimal | None, Decimal]]
    incomes_by_currency: Mapping[str, Decimal]
    variable_expenses_total: Decimal
    fixed_expenses_by_currency: Mapping[str, Decimal]
    installments_principal_by_currency: Mapping[str, Decimal]
    installments_real_quota_sum_by_currency: Mapping[str, Decimal]
    installment_schedule_by_month_currency: Mapping[tuple[date, str], Decimal]
    variable_expenses_by_category: Mapping[str, Decimal]
    fixed_expenses_by_category_currency: Mapping[tuple[str, str], Decimal]
    installments_by_category_currency: Mapping[tuple[str, str], Decimal]
    trip_items_by_currency_status: Mapping[tuple[str, str], Decimal]


@dataclass(frozen=True, slots=True)
class MigrationPlan:
    """Validated transformation output ready for `--dry-run` reporting or atomic `--apply`."""

    category_resolutions: Mapping[int, CategoryResolution]
    categories_to_create: tuple[str, ...]
    settings: tuple[V2SettingRow, ...]
    skipped_setting_keys: tuple[str, ...]
    rates: tuple[V2RateRow, ...]
    skipped_rates_by_reason: Mapping[str, int]
    incomes: tuple[V2IncomeRow, ...]
    variable_expenses: tuple[V2VariableExpenseRow, ...]
    fixed_expenses: tuple[V2FixedExpenseRow, ...]
    installments: tuple[V2InstallmentRow, ...]
    trips: tuple[V2TripRow, ...]
    trip_items: tuple[V2TripItemRow, ...]
    omitted_tables: tuple[OmittedTableSummary, ...]
    issues: tuple[MigrationIssue, ...]
    expected_audit: AuditSnapshot

    @property
    def errors(self) -> tuple[MigrationIssue, ...]:
        return tuple(issue for issue in self.issues if issue.severity == "error")

    @property
    def warnings(self) -> tuple[MigrationIssue, ...]:
        return tuple(issue for issue in self.issues if issue.severity == "warning")

    @property
    def has_errors(self) -> bool:
        return any(issue.severity == "error" for issue in self.issues)


# ---------------------------------------------------------------------------
# Field-level pure validators (Decimal-only, explicit ART timezone)
# ---------------------------------------------------------------------------


def _collapse_spaces(raw: str) -> str:
    return " ".join(raw.split())


def _validate_required_text(
    raw: str | None,
    *,
    max_length: int,
    table: str,
    row_ref: str,
    field_name: str,
    issues: list[MigrationIssue],
) -> str | None:
    if raw is None:
        issues.append(MigrationIssue("error", table, row_ref, f"'{field_name}' is NULL."))
        return None
    normalized = _collapse_spaces(raw)
    if not normalized:
        issues.append(MigrationIssue("error", table, row_ref, f"'{field_name}' is blank."))
        return None
    if len(normalized) > max_length:
        issues.append(
            MigrationIssue(
                "error",
                table,
                row_ref,
                f"'{field_name}' length {len(normalized)} exceeds v2 limit {max_length}.",
            )
        )
        return None
    return normalized


def _validate_optional_text(
    raw: str | None,
    *,
    max_length: int,
    table: str,
    row_ref: str,
    field_name: str,
    issues: list[MigrationIssue],
) -> str | None:
    if raw is None:
        return None
    normalized = _collapse_spaces(raw)
    if not normalized:
        issues.append(
            MigrationIssue(
                "warning",
                table,
                row_ref,
                f"Blank optional '{field_name}' normalized to NULL to satisfy v2 check.",
            )
        )
        return None
    if len(normalized) > max_length:
        issues.append(
            MigrationIssue(
                "error",
                table,
                row_ref,
                f"'{field_name}' length {len(normalized)} exceeds v2 limit {max_length}.",
            )
        )
        return None
    return normalized


def _validate_calendar_date(
    raw: date | None,
    *,
    required: bool,
    table: str,
    row_ref: str,
    field_name: str,
    issues: list[MigrationIssue],
) -> date | None:
    if raw is None:
        if required:
            issues.append(MigrationIssue("error", table, row_ref, f"'{field_name}' is NULL."))
        return None
    try:
        return clock.validate_calendar_date(raw, field_name=field_name)
    except ValidationDomainError as exc:
        issues.append(MigrationIssue("error", table, row_ref, str(exc)))
        return None


def _validate_timestamp_art(
    raw: datetime | None,
    *,
    table: str,
    row_ref: str,
    field_name: str,
    issues: list[MigrationIssue],
) -> datetime | None:
    if raw is None:
        issues.append(MigrationIssue("error", table, row_ref, f"'{field_name}' is NULL."))
        return None
    try:
        return clock.ensure_aware_art(raw)
    except ValueError as exc:
        issues.append(MigrationIssue("error", table, row_ref, f"'{field_name}': {exc}"))
        return None


def _validate_positive_money_checked(
    raw: Decimal | None,
    *,
    table: str,
    row_ref: str,
    field_name: str,
    issues: list[MigrationIssue],
) -> Decimal | None:
    if raw is None:
        issues.append(MigrationIssue("error", table, row_ref, f"'{field_name}' is NULL."))
        return None
    try:
        parsed = to_decimal(raw)
    except (TypeError, ValueError) as exc:
        issues.append(MigrationIssue("error", table, row_ref, f"'{field_name}': {exc}"))
        return None

    quantized = round_half_up(parsed, quant=MONEY_QUANT)
    if parsed != quantized:
        issues.append(
            MigrationIssue(
                "warning",
                table,
                row_ref,
                f"'{field_name}' rounded from {parsed} to {quantized} (NUMERIC(14, 2)).",
            )
        )
    if quantized <= ZERO_AMOUNT:
        issues.append(
            MigrationIssue(
                "error",
                table,
                row_ref,
                f"'{field_name}' must be strictly positive (got {quantized}).",
            )
        )
        return None
    if quantized > MAX_MONEY_AMOUNT:
        issues.append(
            MigrationIssue(
                "error",
                table,
                row_ref,
                f"'{field_name}' exceeds NUMERIC(14, 2) max {MAX_MONEY_AMOUNT} (got {quantized}).",
            )
        )
        return None
    return quantized


def _validate_positive_rate_checked(
    raw: Decimal | None,
    *,
    required: bool,
    table: str,
    row_ref: str,
    field_name: str,
    issues: list[MigrationIssue],
) -> Decimal | None:
    if raw is None:
        if required:
            issues.append(MigrationIssue("error", table, row_ref, f"'{field_name}' is NULL."))
        return None
    try:
        parsed = to_decimal(raw)
    except (TypeError, ValueError) as exc:
        issues.append(MigrationIssue("error", table, row_ref, f"'{field_name}': {exc}"))
        return None

    quantized = round_half_up(parsed, quant=RATE_QUANT)
    if parsed != quantized:
        issues.append(
            MigrationIssue(
                "warning",
                table,
                row_ref,
                f"'{field_name}' rounded from {parsed} to {quantized} "
                f"(NUMERIC({EXCHANGE_RATE_PRECISION}, {EXCHANGE_RATE_SCALE})).",
            )
        )
    if quantized <= ZERO_EXCHANGE_RATE:
        issues.append(
            MigrationIssue(
                "error",
                table,
                row_ref,
                f"'{field_name}' must be strictly positive (got {quantized}).",
            )
        )
        return None
    if quantized > MAX_EXCHANGE_RATE:
        issues.append(
            MigrationIssue(
                "error",
                table,
                row_ref,
                f"'{field_name}' exceeds max {MAX_EXCHANGE_RATE} (got {quantized}).",
            )
        )
        return None
    return quantized


def _validate_interest_rate_checked(
    raw: Decimal | None,
    *,
    table: str,
    row_ref: str,
    field_name: str,
    issues: list[MigrationIssue],
) -> Decimal | None:
    if raw is None:
        return ZERO_RATE
    try:
        parsed = to_decimal(raw)
    except (TypeError, ValueError) as exc:
        issues.append(MigrationIssue("error", table, row_ref, f"'{field_name}': {exc}"))
        return None

    quantized = round_half_up(parsed, quant=RATE_QUANT)
    if parsed != quantized:
        issues.append(
            MigrationIssue(
                "warning",
                table,
                row_ref,
                f"'{field_name}' rounded from {parsed} to {quantized} (NUMERIC(7, 4)).",
            )
        )
    if quantized < ZERO_RATE or quantized > MAX_INTEREST_RATE_PCT:
        issues.append(
            MigrationIssue(
                "error",
                table,
                row_ref,
                f"'{field_name}' out of v2 bounds [0, {MAX_INTEREST_RATE_PCT}] (got {quantized}).",
            )
        )
        return None
    return quantized


def _validate_ars_usd(
    raw: str | None,
    *,
    table: str,
    row_ref: str,
    issues: list[MigrationIssue],
) -> CurrencyCode | None:
    if raw is None:
        issues.append(MigrationIssue("error", table, row_ref, "'moneda' is NULL."))
        return None
    normalized = raw.strip().upper()
    try:
        return validate_currency(normalized)
    except ValidationDomainError as exc:
        issues.append(MigrationIssue("error", table, row_ref, f"'moneda'={raw!r}: {exc}"))
        return None


# ---------------------------------------------------------------------------
# Per-table transformation stages
# ---------------------------------------------------------------------------


def _plan_categories(
    v1_categories: Sequence[V1CategoryRow],
    existing_v2: Sequence[ExistingV2Category],
    issues: list[MigrationIssue],
) -> tuple[dict[int, CategoryResolution], tuple[str, ...]]:
    v2_by_lower: dict[str, ExistingV2Category] = {
        _collapse_spaces(cat.nombre).lower(): cat for cat in existing_v2
    }
    seen_v1_lower: dict[str, int] = {}
    resolutions: dict[int, CategoryResolution] = {}
    to_create: list[str] = []

    for row in sorted(v1_categories, key=lambda item: item.id):
        row_ref = f"id={row.id}"
        normalized = _validate_required_text(
            row.nombre,
            max_length=CATEGORY_NAME_MAX_LENGTH,
            table="categorias",
            row_ref=row_ref,
            field_name="nombre",
            issues=issues,
        )
        if normalized is None:
            continue

        key = normalized.lower()
        if key in seen_v1_lower:
            issues.append(
                MigrationIssue(
                    "error",
                    "categorias",
                    row_ref,
                    f"Case-insensitive collision with v1 category id={seen_v1_lower[key]} "
                    f"for name '{normalized}' (v2 enforces UNIQUE(lower(nombre))).",
                )
            )
            continue
        seen_v1_lower[key] = row.id

        matched_v2 = v2_by_lower.get(key)
        if matched_v2 is not None:
            if matched_v2.nombre != normalized:
                issues.append(
                    MigrationIssue(
                        "info",
                        "categorias",
                        row_ref,
                        f"Matched v1 '{normalized}' to existing v2 category "
                        f"'{matched_v2.nombre}' (id_categoria={matched_v2.id_categoria}).",
                    )
                )
            resolutions[row.id] = CategoryResolution(
                v1_id=row.id,
                normalized_name=normalized,
                existing_v2_id=matched_v2.id_categoria,
                v2_canonical_name=matched_v2.nombre,
            )
        else:
            to_create.append(normalized)
            resolutions[row.id] = CategoryResolution(
                v1_id=row.id,
                normalized_name=normalized,
                existing_v2_id=None,
                v2_canonical_name=normalized,
            )

    return resolutions, tuple(to_create)


def _plan_settings(
    v1_settings: Sequence[V1SettingRow],
    issues: list[MigrationIssue],
) -> tuple[tuple[V2SettingRow, ...], tuple[str, ...]]:
    planned: list[V2SettingRow] = []
    skipped_keys: list[str] = []
    seen_keys: set[str] = set()

    for row in sorted(v1_settings, key=lambda item: item.clave):
        key = row.clave.strip().lower()
        row_ref = f"clave={key!r}"
        if not key or len(key) > SETTING_KEY_MAX_LENGTH:
            issues.append(MigrationIssue("error", "configuracion", row_ref, "Invalid setting key."))
            continue
        if key not in SUPPORTED_SETTING_KEYS:
            # Never log raw setting values in case legacy v1 rows ever held sensitive data.
            skipped_keys.append(key)
            issues.append(
                MigrationIssue(
                    "info",
                    "configuracion",
                    row_ref,
                    "Ignored legacy setting key not used in v2.",
                )
            )
            continue
        if key in seen_keys:
            issues.append(
                MigrationIssue(
                    "error",
                    "configuracion",
                    row_ref,
                    f"Duplicate setting key '{key}' after case normalization.",
                )
            )
            continue
        seen_keys.add(key)

        raw_val = row.valor.strip().lower()
        if raw_val == "bolsa":
            issues.append(
                MigrationIssue(
                    "warning",
                    "configuracion",
                    row_ref,
                    "Normalized dolar_referencia='bolsa' to 'mep'.",
                )
            )
            raw_val = "mep"

        if raw_val not in VALID_REFERENCE_DOLLARS or len(raw_val) > SETTING_VALUE_MAX_LENGTH:
            issues.append(
                MigrationIssue(
                    "error",
                    "configuracion",
                    row_ref,
                    f"Unsupported value {row.valor!r} for 'dolar_referencia' "
                    f"(expected one of: {', '.join(sorted(VALID_REFERENCE_DOLLARS))}).",
                )
            )
            continue

        updated_at = _validate_timestamp_art(
            row.actualizado_en,
            table="configuracion",
            row_ref=row_ref,
            field_name="actualizado_en",
            issues=issues,
        )
        if updated_at is None:
            continue

        planned.append(V2SettingRow(clave=key, valor=raw_val, updated_at=updated_at))

    return tuple(planned), tuple(skipped_keys)


def _plan_rates(
    v1_rates: Sequence[V1RateRow],
    issues: list[MigrationIssue],
) -> tuple[tuple[V2RateRow, ...], dict[str, int]]:
    skipped_counts: dict[str, int] = defaultdict(int)
    by_key: dict[tuple[date, Literal["USD"], DollarRateType], tuple[bool, V2RateRow]] = {}

    for row in sorted(v1_rates, key=lambda item: (item.fecha, item.id)):
        row_ref = f"id={row.id}"
        currency = row.moneda.strip().upper()
        if currency != "USD":
            skipped_counts[f"moneda={currency}"] += 1
            continue

        raw_type = row.tipo.strip().lower()
        is_alias = raw_type in RATE_TYPE_ALIASES
        mapped_type_str = RATE_TYPE_ALIASES[raw_type] if is_alias else raw_type
        if mapped_type_str not in VALID_RATE_TYPES:
            skipped_counts[f"tipo={raw_type}"] += 1
            continue
        mapped_type: DollarRateType = "mep" if mapped_type_str == "mep" else "oficial"

        if is_alias:
            issues.append(
                MigrationIssue(
                    "info",
                    "cotizaciones",
                    row_ref,
                    f"Mapped v1 rate tipo='{raw_type}' -> '{mapped_type}' for fecha={row.fecha}.",
                )
            )

        fecha = _validate_calendar_date(
            row.fecha,
            required=True,
            table="cotizaciones",
            row_ref=row_ref,
            field_name="fecha",
            issues=issues,
        )
        compra = _validate_positive_rate_checked(
            row.compra,
            required=False,
            table="cotizaciones",
            row_ref=row_ref,
            field_name="compra",
            issues=issues,
        )
        venta = _validate_positive_rate_checked(
            row.venta,
            required=True,
            table="cotizaciones",
            row_ref=row_ref,
            field_name="venta",
            issues=issues,
        )
        fuente = _validate_required_text(
            row.fuente or DEFAULT_RATE_SOURCE,
            max_length=RATE_SOURCE_MAX_LENGTH,
            table="cotizaciones",
            row_ref=row_ref,
            field_name="fuente",
            issues=issues,
        )
        actualizado_en = _validate_timestamp_art(
            row.actualizado_en,
            table="cotizaciones",
            row_ref=row_ref,
            field_name="actualizado_en",
            issues=issues,
        )
        if fecha is None or venta is None or fuente is None or actualizado_en is None:
            continue
        if row.compra is not None and compra is None:
            continue

        candidate = V2RateRow(
            source_id=row.id,
            fecha=fecha,
            moneda="USD",
            tipo=mapped_type,
            compra=compra,
            venta=venta,
            fuente=fuente,
            actualizado_en=actualizado_en,
        )
        key: tuple[date, Literal["USD"], DollarRateType] = (fecha, "USD", mapped_type)
        existing = by_key.get(key)
        if existing is None:
            by_key[key] = (is_alias, candidate)
            continue

        existing_is_alias, existing_row = existing
        # Native `mep` rows always win over aliased `bolsa` rows for the same date.
        if existing_is_alias and not is_alias:
            issues.append(
                MigrationIssue(
                    "warning",
                    "cotizaciones",
                    row_ref,
                    f"Replaced aliased 'bolsa' row id={existing_row.source_id} with native "
                    f"'{mapped_type}' row id={row.id} on fecha={fecha}.",
                )
            )
            skipped_counts["alias_collision_bolsa_vs_mep"] += 1
            by_key[key] = (False, candidate)
        elif not existing_is_alias and is_alias:
            issues.append(
                MigrationIssue(
                    "warning",
                    "cotizaciones",
                    row_ref,
                    f"Skipped aliased 'bolsa' row id={row.id} because native '{mapped_type}' "
                    f"row id={existing_row.source_id} already exists on fecha={fecha}.",
                )
            )
            skipped_counts["alias_collision_bolsa_vs_mep"] += 1
        else:
            issues.append(
                MigrationIssue(
                    "error",
                    "cotizaciones",
                    row_ref,
                    f"Duplicate rate key {key} collides with v1 row id={existing_row.source_id}.",
                )
            )

    planned = tuple(entry[1] for _, entry in sorted(by_key.items(), key=lambda pair: pair[0]))
    return planned, dict(sorted(skipped_counts.items()))


def _plan_incomes(
    v1_incomes: Sequence[V1IncomeRow],
    issues: list[MigrationIssue],
) -> tuple[V2IncomeRow, ...]:
    planned: list[V2IncomeRow] = []
    for row in sorted(v1_incomes, key=lambda item: item.id):
        row_ref = f"id={row.id}"
        fecha = _validate_calendar_date(
            row.fecha,
            required=True,
            table="ingresos",
            row_ref=row_ref,
            field_name="fecha",
            issues=issues,
        )
        concepto = _validate_required_text(
            row.concepto,
            max_length=CONCEPT_MAX_LENGTH,
            table="ingresos",
            row_ref=row_ref,
            field_name="concepto",
            issues=issues,
        )
        tipo = row.tipo.strip().lower() if row.tipo is not None else ""
        if tipo not in VALID_INCOME_TYPES:
            issues.append(
                MigrationIssue(
                    "error",
                    "ingresos",
                    row_ref,
                    f"Unsupported income 'tipo'={row.tipo!r} "
                    f"(v2 allows: {', '.join(sorted(VALID_INCOME_TYPES))}).",
                )
            )
            tipo = ""
        monto = _validate_positive_money_checked(
            row.monto,
            table="ingresos",
            row_ref=row_ref,
            field_name="monto",
            issues=issues,
        )
        moneda = _validate_ars_usd(row.moneda, table="ingresos", row_ref=row_ref, issues=issues)
        if fecha is None or concepto is None or not tipo or monto is None or moneda is None:
            continue
        planned.append(
            V2IncomeRow(
                source_id=row.id,
                fecha=fecha,
                concepto=concepto,
                tipo=tipo,
                monto=monto,
                moneda=moneda,
            )
        )
    return tuple(planned)


def _plan_variable_expenses(
    v1_expenses: Sequence[V1VariableExpenseRow],
    category_resolutions: Mapping[int, CategoryResolution],
    issues: list[MigrationIssue],
) -> tuple[V2VariableExpenseRow, ...]:
    planned: list[V2VariableExpenseRow] = []
    for row in sorted(v1_expenses, key=lambda item: item.id):
        row_ref = f"id={row.id}"
        fecha = _validate_calendar_date(
            row.fecha,
            required=True,
            table="gastos_variables",
            row_ref=row_ref,
            field_name="fecha",
            issues=issues,
        )
        had_errors_before = len(issues)
        concepto = _validate_optional_text(
            row.concepto,
            max_length=CONCEPT_MAX_LENGTH,
            table="gastos_variables",
            row_ref=row_ref,
            field_name="concepto",
            issues=issues,
        )
        concept_errored = any(i.severity == "error" for i in issues[had_errors_before:])
        resolution = category_resolutions.get(row.categoria_id)
        if resolution is None:
            issues.append(
                MigrationIssue(
                    "error",
                    "gastos_variables",
                    row_ref,
                    f"Unknown v1 categoria_id={row.categoria_id}.",
                )
            )
        monto = _validate_positive_money_checked(
            row.monto,
            table="gastos_variables",
            row_ref=row_ref,
            field_name="monto",
            issues=issues,
        )
        if fecha is None or concept_errored or resolution is None or monto is None:
            continue
        planned.append(
            V2VariableExpenseRow(
                source_id=row.id,
                fecha=fecha,
                concepto=concepto,
                v1_categoria_id=row.categoria_id,
                category_key=resolution.v2_canonical_name.lower(),
                monto=monto,
            )
        )
    return tuple(planned)


def detect_fixed_expense_overlaps(
    rows: Sequence[V2FixedExpenseRow],
) -> list[MigrationIssue]:
    """Detect any inclusive date-range overlaps per case-insensitive concept (v2 GiST rule).

    Mirrors PostgreSQL `EXCLUDE USING gist (lower(concepto) WITH =,
    daterange(vigente_desde, vigente_hasta, '[]') WITH &&)` so overlaps fail cleanly during
    `--dry-run` with actionable row IDs instead of aborting mid-INSERT with SQLSTATE 23P01.
    """
    grouped: dict[str, list[V2FixedExpenseRow]] = defaultdict(list)
    for row in rows:
        grouped[row.concepto.lower()].append(row)

    overlaps: list[MigrationIssue] = []
    for _concept_key, series in sorted(grouped.items()):
        ordered = sorted(
            series,
            key=lambda item: (item.vigente_desde, item.vigente_hasta or date.max, item.source_id),
        )
        active_prev = ordered[0]
        for current in ordered[1:]:
            prev_end = active_prev.vigente_hasta
            if prev_end is None or current.vigente_desde <= prev_end:
                prev_label = f"[{active_prev.vigente_desde}..{prev_end or '∞'}]"
                curr_label = f"[{current.vigente_desde}..{current.vigente_hasta or '∞'}]"
                overlaps.append(
                    MigrationIssue(
                        "error",
                        "gastos_fijos",
                        f"id={active_prev.source_id},id={current.source_id}",
                        f"SCD2 overlap for concept '{current.concepto}': "
                        f"row id={active_prev.source_id} {prev_label} overlaps "
                        f"row id={current.source_id} {curr_label} "
                        f"(v2 requires inclusive non-overlapping ranges).",
                    )
                )
            # Keep whichever interval reaches furthest right to catch multi-row overlaps too.
            if prev_end is not None and (
                current.vigente_hasta is None or current.vigente_hasta > prev_end
            ):
                active_prev = current

    return overlaps


def _plan_fixed_expenses(
    v1_fixed: Sequence[V1FixedExpenseRow],
    category_resolutions: Mapping[int, CategoryResolution],
    issues: list[MigrationIssue],
) -> tuple[V2FixedExpenseRow, ...]:
    planned: list[V2FixedExpenseRow] = []
    for row in sorted(v1_fixed, key=lambda item: item.id):
        row_ref = f"id={row.id}"
        concepto = _validate_required_text(
            row.concepto,
            max_length=CONCEPT_MAX_LENGTH,
            table="gastos_fijos",
            row_ref=row_ref,
            field_name="concepto",
            issues=issues,
        )
        resolution = category_resolutions.get(row.categoria_id)
        if resolution is None:
            issues.append(
                MigrationIssue(
                    "error",
                    "gastos_fijos",
                    row_ref,
                    f"Unknown v1 categoria_id={row.categoria_id}.",
                )
            )
        monto = _validate_positive_money_checked(
            row.monto,
            table="gastos_fijos",
            row_ref=row_ref,
            field_name="monto",
            issues=issues,
        )
        moneda = _validate_ars_usd(row.moneda, table="gastos_fijos", row_ref=row_ref, issues=issues)
        vigente_desde = _validate_calendar_date(
            row.vigente_desde,
            required=True,
            table="gastos_fijos",
            row_ref=row_ref,
            field_name="vigente_desde",
            issues=issues,
        )
        vigente_hasta = _validate_calendar_date(
            row.vigente_hasta,
            required=False,
            table="gastos_fijos",
            row_ref=row_ref,
            field_name="vigente_hasta",
            issues=issues,
        )
        if row.vigente_hasta is not None and vigente_hasta is None:
            continue
        if (
            vigente_desde is not None
            and vigente_hasta is not None
            and vigente_hasta < vigente_desde
        ):
            issues.append(
                MigrationIssue(
                    "error",
                    "gastos_fijos",
                    row_ref,
                    f"vigente_hasta ({vigente_hasta}) is earlier than "
                    f"vigente_desde ({vigente_desde}).",
                )
            )
            continue
        if (
            concepto is None
            or resolution is None
            or monto is None
            or moneda is None
            or vigente_desde is None
        ):
            continue

        planned.append(
            V2FixedExpenseRow(
                source_id=row.id,
                concepto=concepto,
                v1_categoria_id=row.categoria_id,
                category_key=resolution.v2_canonical_name.lower(),
                monto=monto,
                moneda=moneda,
                vigente_desde=vigente_desde,
                vigente_hasta=vigente_hasta,
            )
        )

    issues.extend(detect_fixed_expense_overlaps(planned))
    return tuple(planned)


def _plan_installments(
    v1_installments: Sequence[V1InstallmentRow],
    category_resolutions: Mapping[int, CategoryResolution],
    issues: list[MigrationIssue],
) -> tuple[V2InstallmentRow, ...]:
    planned: list[V2InstallmentRow] = []
    for row in sorted(v1_installments, key=lambda item: item.id):
        row_ref = f"id={row.id}"
        concepto = _validate_required_text(
            row.concepto,
            max_length=CONCEPT_MAX_LENGTH,
            table="compras_cuotas",
            row_ref=row_ref,
            field_name="concepto",
            issues=issues,
        )
        resolution = category_resolutions.get(row.categoria_id)
        if resolution is None:
            issues.append(
                MigrationIssue(
                    "error",
                    "compras_cuotas",
                    row_ref,
                    f"Unknown v1 categoria_id={row.categoria_id}.",
                )
            )
        monto_total = _validate_positive_money_checked(
            row.monto_total,
            table="compras_cuotas",
            row_ref=row_ref,
            field_name="monto_total",
            issues=issues,
        )
        moneda = _validate_ars_usd(
            row.moneda, table="compras_cuotas", row_ref=row_ref, issues=issues
        )
        if (
            isinstance(row.cant_cuotas, bool)
            or row.cant_cuotas < MIN_INSTALLMENTS
            or row.cant_cuotas > MAX_INSTALLMENTS
        ):
            issues.append(
                MigrationIssue(
                    "error",
                    "compras_cuotas",
                    row_ref,
                    f"cant_cuotas={row.cant_cuotas} outside v2 range "
                    f"[{MIN_INSTALLMENTS}, {MAX_INSTALLMENTS}].",
                )
            )
            valid_count = False
        else:
            valid_count = True

        mes_primera_cuota = _validate_calendar_date(
            row.mes_primera_cuota,
            required=True,
            table="compras_cuotas",
            row_ref=row_ref,
            field_name="mes_primera_cuota",
            issues=issues,
        )
        if mes_primera_cuota is not None:
            try:
                mes_primera_cuota = ensure_month_start(mes_primera_cuota)
            except ValueError:
                issues.append(
                    MigrationIssue(
                        "error",
                        "compras_cuotas",
                        row_ref,
                        f"mes_primera_cuota ({mes_primera_cuota}) must fall on day 1.",
                    )
                )
                mes_primera_cuota = None

        tasa_interes_pct = _validate_interest_rate_checked(
            row.tasa_interes_pct,
            table="compras_cuotas",
            row_ref=row_ref,
            field_name="tasa_interes_pct",
            issues=issues,
        )
        monto_cuota_real: Decimal | None = None
        if row.monto_cuota_real is not None:
            monto_cuota_real = _validate_positive_money_checked(
                row.monto_cuota_real,
                table="compras_cuotas",
                row_ref=row_ref,
                field_name="monto_cuota_real",
                issues=issues,
            )
            if monto_cuota_real is None:
                continue

        fecha_compra = _validate_calendar_date(
            row.fecha_compra,
            required=False,
            table="compras_cuotas",
            row_ref=row_ref,
            field_name="fecha_compra",
            issues=issues,
        )
        if row.fecha_compra is not None and fecha_compra is None:
            continue

        if (
            concepto is None
            or resolution is None
            or monto_total is None
            or moneda is None
            or not valid_count
            or mes_primera_cuota is None
            or tasa_interes_pct is None
        ):
            continue

        # Validate full financing invariants against v2's pure installments domain engine.
        try:
            create_installment_terms(
                monto_total=monto_total,
                cant_cuotas=row.cant_cuotas,
                mes_primera_cuota=mes_primera_cuota,
                tasa_interes_pct=tasa_interes_pct,
                monto_cuota_real=monto_cuota_real,
                moneda=moneda,
            )
        except ValidationDomainError as exc:
            issues.append(MigrationIssue("error", "compras_cuotas", row_ref, str(exc)))
            continue

        planned.append(
            V2InstallmentRow(
                source_id=row.id,
                concepto=concepto,
                v1_categoria_id=row.categoria_id,
                category_key=resolution.v2_canonical_name.lower(),
                monto_total=monto_total,
                moneda=moneda,
                cant_cuotas=row.cant_cuotas,
                mes_primera_cuota=mes_primera_cuota,
                tasa_interes_pct=tasa_interes_pct,
                monto_cuota_real=monto_cuota_real,
                fecha_compra=fecha_compra,
            )
        )
    return tuple(planned)


def _plan_trips(
    v1_trips: Sequence[V1TripRow],
    v1_trip_items: Sequence[V1TripItemRow],
    issues: list[MigrationIssue],
) -> tuple[tuple[V2TripRow, ...], tuple[V2TripItemRow, ...]]:
    planned_trips: list[V2TripRow] = []
    valid_trip_ids: set[int] = set()

    for row in sorted(v1_trips, key=lambda item: item.id):
        row_ref = f"id={row.id}"
        nombre = _validate_required_text(
            row.nombre,
            max_length=TRIP_NAME_MAX_LENGTH,
            table="viajes",
            row_ref=row_ref,
            field_name="nombre",
            issues=issues,
        )
        destino = _validate_required_text(
            row.destino,
            max_length=TRIP_DESTINATION_MAX_LENGTH,
            table="viajes",
            row_ref=row_ref,
            field_name="destino",
            issues=issues,
        )
        had_errors_before = len(issues)
        notas = _validate_optional_text(
            row.notas,
            max_length=TRIP_NOTES_MAX_LENGTH,
            table="viajes",
            row_ref=row_ref,
            field_name="notas",
            issues=issues,
        )
        notas_errored = any(i.severity == "error" for i in issues[had_errors_before:])

        dates_ok: tuple[date, date | None] | None = None
        try:
            dates_ok = validate_trip_dates(
                fecha_inicio=row.fecha_inicio,
                fecha_fin=row.fecha_fin,
            )
        except ValidationDomainError as exc:
            issues.append(MigrationIssue("error", "viajes", row_ref, str(exc)))

        if nombre is None or destino is None or notas_errored or dates_ok is None:
            continue

        fecha_inicio, fecha_fin = dates_ok
        valid_trip_ids.add(row.id)
        planned_trips.append(
            V2TripRow(
                source_id=row.id,
                nombre=nombre,
                destino=destino,
                fecha_inicio=fecha_inicio,
                fecha_fin=fecha_fin,
                notas=notas,
            )
        )

    planned_items: list[V2TripItemRow] = []
    for item in sorted(v1_trip_items, key=lambda entry: entry.id):
        row_ref = f"id={item.id}"
        if item.viaje_id not in valid_trip_ids:
            issues.append(
                MigrationIssue(
                    "error",
                    "viaje_items",
                    row_ref,
                    f"References missing or invalid v1 viaje_id={item.viaje_id}.",
                )
            )
        categoria = _validate_required_text(
            item.categoria,
            max_length=TRIP_ITEM_CATEGORY_MAX_LENGTH,
            table="viaje_items",
            row_ref=row_ref,
            field_name="categoria",
            issues=issues,
        )
        concepto = _validate_required_text(
            item.concepto,
            max_length=TRIP_ITEM_CONCEPT_MAX_LENGTH,
            table="viaje_items",
            row_ref=row_ref,
            field_name="concepto",
            issues=issues,
        )
        monto = _validate_positive_money_checked(
            item.monto,
            table="viaje_items",
            row_ref=row_ref,
            field_name="monto",
            issues=issues,
        )

        moneda: TripCurrency | None = None
        try:
            moneda = validate_trip_currency(item.moneda)
        except ValidationDomainError as exc:
            issues.append(MigrationIssue("error", "viaje_items", row_ref, str(exc)))

        estado: TripItemStatus | None = None
        try:
            estado = validate_trip_item_status(item.estado)
        except ValidationDomainError as exc:
            issues.append(MigrationIssue("error", "viaje_items", row_ref, str(exc)))

        # Confirmed rule: v1 ARS items carrying a manual rate (e.g. 1.0000) normalize to NULL.
        raw_manual_rate = item.tipo_cambio_manual
        normalized_manual_rate: Decimal | None = None
        manual_rate_ok = True
        if moneda == "ARS":
            if raw_manual_rate is not None:
                issues.append(
                    MigrationIssue(
                        "warning",
                        "viaje_items",
                        row_ref,
                        f"Normalized tipo_cambio_manual={raw_manual_rate} to NULL for ARS item "
                        f"to satisfy v2 constraint 'ck_viaje_items_no_manual_rate_for_ars'.",
                    )
                )
            normalized_manual_rate = None
        elif moneda is not None:
            if raw_manual_rate is not None:
                normalized_manual_rate = _validate_positive_rate_checked(
                    raw_manual_rate,
                    required=True,
                    table="viaje_items",
                    row_ref=row_ref,
                    field_name="tipo_cambio_manual",
                    issues=issues,
                )
                manual_rate_ok = normalized_manual_rate is not None
            if manual_rate_ok:
                try:
                    normalized_manual_rate = validate_item_exchange_rate(
                        moneda=moneda,
                        tipo_cambio_manual=normalized_manual_rate,
                    )
                except ValidationDomainError as exc:
                    issues.append(MigrationIssue("error", "viaje_items", row_ref, str(exc)))
                    manual_rate_ok = False

        if (
            item.viaje_id not in valid_trip_ids
            or categoria is None
            or concepto is None
            or monto is None
            or moneda is None
            or estado is None
            or not manual_rate_ok
        ):
            continue

        planned_items.append(
            V2TripItemRow(
                source_id=item.id,
                v1_viaje_id=item.viaje_id,
                categoria=categoria,
                concepto=concepto,
                monto=monto,
                moneda=moneda,
                estado=estado,
                tipo_cambio_manual=normalized_manual_rate,
            )
        )

    return tuple(planned_trips), tuple(planned_items)


# ---------------------------------------------------------------------------
# Cent-exact audit snapshot builder & comparator
# ---------------------------------------------------------------------------


def build_expected_audit_snapshot(
    *,
    settings: Sequence[V2SettingRow],
    rates: Sequence[V2RateRow],
    incomes: Sequence[V2IncomeRow],
    variable_expenses: Sequence[V2VariableExpenseRow],
    fixed_expenses: Sequence[V2FixedExpenseRow],
    installments: Sequence[V2InstallmentRow],
    trips: Sequence[V2TripRow],
    trip_items: Sequence[V2TripItemRow],
) -> AuditSnapshot:
    """Compute exact expected row counts and Decimal sums from the validated migration plan."""
    settings_by_key = {row.clave: row.valor for row in settings}
    rates_by_key: dict[tuple[date, str, str], tuple[Decimal | None, Decimal]] = {
        (row.fecha, row.moneda, row.tipo): (row.compra, row.venta) for row in rates
    }
    incomes_by_currency: dict[str, Decimal] = defaultdict(lambda: ZERO_AMOUNT)
    for inc in incomes:
        incomes_by_currency[inc.moneda] += inc.monto

    var_total = ZERO_AMOUNT
    var_by_cat: dict[str, Decimal] = defaultdict(lambda: ZERO_AMOUNT)
    for exp in variable_expenses:
        var_total += exp.monto
        var_by_cat[exp.category_key] += exp.monto

    fixed_by_currency: dict[str, Decimal] = defaultdict(lambda: ZERO_AMOUNT)
    fixed_by_cat_curr: dict[tuple[str, str], Decimal] = defaultdict(lambda: ZERO_AMOUNT)
    for fx in fixed_expenses:
        fixed_by_currency[fx.moneda] += fx.monto
        fixed_by_cat_curr[(fx.category_key, fx.moneda)] += fx.monto

    inst_principal_by_curr: dict[str, Decimal] = defaultdict(lambda: ZERO_AMOUNT)
    inst_real_quota_by_curr: dict[str, Decimal] = defaultdict(lambda: ZERO_AMOUNT)
    inst_by_cat_curr: dict[tuple[str, str], Decimal] = defaultdict(lambda: ZERO_AMOUNT)
    schedule_by_month_curr: dict[tuple[date, str], Decimal] = defaultdict(lambda: ZERO_AMOUNT)
    for inst in installments:
        inst_principal_by_curr[inst.moneda] += inst.monto_total
        if inst.monto_cuota_real is not None:
            inst_real_quota_by_curr[inst.moneda] += inst.monto_cuota_real
        inst_by_cat_curr[(inst.category_key, inst.moneda)] += inst.monto_total

        terms = create_installment_terms(
            monto_total=inst.monto_total,
            cant_cuotas=inst.cant_cuotas,
            mes_primera_cuota=inst.mes_primera_cuota,
            tasa_interes_pct=inst.tasa_interes_pct,
            monto_cuota_real=inst.monto_cuota_real,
            moneda=inst.moneda,
        )
        for entry in build_installment_schedule(terms):
            schedule_by_month_curr[(entry.mes, inst.moneda)] += entry.monto

    trip_items_by_curr_status: dict[tuple[str, str], Decimal] = defaultdict(lambda: ZERO_AMOUNT)
    for item in trip_items:
        trip_items_by_curr_status[(item.moneda, item.estado)] += item.monto

    row_counts = {
        "cotizaciones": len(rates),
        "ingresos": len(incomes),
        "gastos_variables": len(variable_expenses),
        "gastos_fijos": len(fixed_expenses),
        "compras_cuotas": len(installments),
        "viajes": len(trips),
        "viaje_items": len(trip_items),
    }

    return AuditSnapshot(
        row_counts=row_counts,
        settings_by_key=settings_by_key,
        rates_by_key=rates_by_key,
        incomes_by_currency=dict(sorted(incomes_by_currency.items())),
        variable_expenses_total=var_total,
        fixed_expenses_by_currency=dict(sorted(fixed_by_currency.items())),
        installments_principal_by_currency=dict(sorted(inst_principal_by_curr.items())),
        installments_real_quota_sum_by_currency=dict(sorted(inst_real_quota_by_curr.items())),
        installment_schedule_by_month_currency=dict(sorted(schedule_by_month_curr.items())),
        variable_expenses_by_category=dict(sorted(var_by_cat.items())),
        fixed_expenses_by_category_currency=dict(sorted(fixed_by_cat_curr.items())),
        installments_by_category_currency=dict(sorted(inst_by_cat_curr.items())),
        trip_items_by_currency_status=dict(sorted(trip_items_by_curr_status.items())),
    )


def _diff_decimal_maps[K](
    label: str,
    expected: Mapping[K, Decimal],
    actual: Mapping[K, Decimal],
) -> list[str]:
    mismatches: list[str] = []
    all_keys = set(expected.keys()) | set(actual.keys())
    for key in sorted(all_keys, key=repr):
        exp_val = expected.get(key, ZERO_AMOUNT)
        act_val = actual.get(key, ZERO_AMOUNT)
        if exp_val != act_val:
            delta = act_val - exp_val
            mismatches.append(
                f"{label}[{key}]: expected={exp_val} actual={act_val} (delta={delta:+})"
            )
    return mismatches


def compare_audit_snapshots(expected: AuditSnapshot, actual: AuditSnapshot) -> list[str]:
    """Compare expected vs persisted v2 snapshots with zero cent tolerance.

    Returns an empty list when every count and Decimal sum matches to the exact cent.
    """
    mismatches: list[str] = []

    for table_name in sorted(set(expected.row_counts) | set(actual.row_counts)):
        exp_count = expected.row_counts.get(table_name, 0)
        act_count = actual.row_counts.get(table_name, 0)
        if table_name == "cotizaciones":
            # Target may already contain fresh DolarAPI snapshots; require at least all migrated.
            if act_count < exp_count:
                mismatches.append(
                    f"row_counts[cotizaciones]: expected>={exp_count} actual={act_count}"
                )
            continue
        if exp_count != act_count:
            mismatches.append(f"row_counts[{table_name}]: expected={exp_count} actual={act_count}")

    for key, exp_val in sorted(expected.settings_by_key.items()):
        act_val = actual.settings_by_key.get(key)
        if act_val != exp_val:
            mismatches.append(f"configuracion[{key}]: expected={exp_val!r} actual={act_val!r}")

    for rate_key, exp_quote in sorted(expected.rates_by_key.items()):
        act_quote = actual.rates_by_key.get(rate_key)
        if act_quote != exp_quote:
            mismatches.append(f"cotizaciones[{rate_key}]: expected={exp_quote} actual={act_quote}")

    if expected.variable_expenses_total != actual.variable_expenses_total:
        delta = actual.variable_expenses_total - expected.variable_expenses_total
        mismatches.append(
            f"gastos_variables.total_ars: expected={expected.variable_expenses_total} "
            f"actual={actual.variable_expenses_total} (delta={delta:+})"
        )

    mismatches.extend(
        _diff_decimal_maps(
            "ingresos.by_currency",
            expected.incomes_by_currency,
            actual.incomes_by_currency,
        )
    )
    mismatches.extend(
        _diff_decimal_maps(
            "gastos_fijos.by_currency",
            expected.fixed_expenses_by_currency,
            actual.fixed_expenses_by_currency,
        )
    )
    mismatches.extend(
        _diff_decimal_maps(
            "compras_cuotas.principal_by_currency",
            expected.installments_principal_by_currency,
            actual.installments_principal_by_currency,
        )
    )
    mismatches.extend(
        _diff_decimal_maps(
            "compras_cuotas.real_quota_by_currency",
            expected.installments_real_quota_sum_by_currency,
            actual.installments_real_quota_sum_by_currency,
        )
    )
    mismatches.extend(
        _diff_decimal_maps(
            "v_cuotas_mensuales.by_month_currency",
            expected.installment_schedule_by_month_currency,
            actual.installment_schedule_by_month_currency,
        )
    )
    mismatches.extend(
        _diff_decimal_maps(
            "gastos_variables.by_category",
            expected.variable_expenses_by_category,
            actual.variable_expenses_by_category,
        )
    )
    mismatches.extend(
        _diff_decimal_maps(
            "gastos_fijos.by_category_currency",
            expected.fixed_expenses_by_category_currency,
            actual.fixed_expenses_by_category_currency,
        )
    )
    mismatches.extend(
        _diff_decimal_maps(
            "compras_cuotas.by_category_currency",
            expected.installments_by_category_currency,
            actual.installments_by_category_currency,
        )
    )
    mismatches.extend(
        _diff_decimal_maps(
            "viaje_items.by_currency_status",
            expected.trip_items_by_currency_status,
            actual.trip_items_by_currency_status,
        )
    )
    return mismatches


def build_migration_plan(
    dataset: V1Dataset,
    *,
    existing_v2_categories: Sequence[ExistingV2Category],
) -> MigrationPlan:
    """Transform and validate a complete v1 snapshot into an executable v2 migration plan."""
    issues: list[MigrationIssue] = []

    category_resolutions, categories_to_create = _plan_categories(
        dataset.categories, existing_v2_categories, issues
    )
    settings, skipped_setting_keys = _plan_settings(dataset.settings, issues)
    rates, skipped_rates_by_reason = _plan_rates(dataset.rates, issues)
    incomes = _plan_incomes(dataset.incomes, issues)
    variable_expenses = _plan_variable_expenses(
        dataset.variable_expenses, category_resolutions, issues
    )
    fixed_expenses = _plan_fixed_expenses(dataset.fixed_expenses, category_resolutions, issues)
    installments = _plan_installments(dataset.installments, category_resolutions, issues)
    trips, trip_items = _plan_trips(dataset.trips, dataset.trip_items, issues)

    expected_audit = build_expected_audit_snapshot(
        settings=settings,
        rates=rates,
        incomes=incomes,
        variable_expenses=variable_expenses,
        fixed_expenses=fixed_expenses,
        installments=installments,
        trips=trips,
        trip_items=trip_items,
    )

    return MigrationPlan(
        category_resolutions=category_resolutions,
        categories_to_create=categories_to_create,
        settings=settings,
        skipped_setting_keys=skipped_setting_keys,
        rates=rates,
        skipped_rates_by_reason=skipped_rates_by_reason,
        incomes=incomes,
        variable_expenses=variable_expenses,
        fixed_expenses=fixed_expenses,
        installments=installments,
        trips=trips,
        trip_items=trip_items,
        omitted_tables=dataset.omitted_tables,
        issues=tuple(issues),
        expected_audit=expected_audit,
    )
