"""Use cases for monthly spending caps and per-category budgets (`budgets`)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import TypedDict

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from core import clock
from core.errors import NotFoundError, ValidationDomainError
from core.money import (
    ZERO_AMOUNT,
    CurrencyCode,
    DollarRateType,
    MoneyInput,
    validate_currency,
    validate_positive_money,
)
from core.months import first_day_of_month, resolve_month_bounds
from modules.analytics import service as analytics_service
from modules.budgets import domain, repository
from modules.budgets.domain import (
    BudgetAlertStatus,
    BudgetEvaluation,
    BudgetTarget,
    MonthlyExpenseSnapshot,
)
from modules.budgets.models import (
    CATEGORY_BUDGET_SCOPE,
    DEFAULT_BUDGET_CURRENCY,
    GLOBAL_BUDGET_SCOPE,
    Budget,
)
from modules.categories import service as categories_service
from modules.categories.service import CategoryInfo
from modules.settings import service as settings_service


@dataclass(frozen=True, slots=True)
class BudgetConfigView:
    """Typed configuration for the global monthly spending cap."""

    id_presupuesto: int
    monto: Decimal
    moneda: CurrencyCode
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class CategoryBudgetConfigView:
    """Typed configuration for one category's monthly spending cap."""

    id_presupuesto: int
    categoria_id: int
    categoria_nombre: str
    categoria_activa: bool
    monto: Decimal
    moneda: CurrencyCode
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class BudgetConfigListView:
    """Complete active budget configuration split into global and per-category caps."""

    global_budget: BudgetConfigView | None
    category_budgets: list[CategoryBudgetConfigView]


@dataclass(frozen=True, slots=True)
class GlobalBudgetStatusView(BudgetEvaluation):
    """Evaluated global monthly cap status and projection."""

    id_presupuesto: int


@dataclass(frozen=True, slots=True)
class CategoryBudgetStatusView(GlobalBudgetStatusView):
    """Evaluated per-category monthly cap status and projection."""

    categoria_id: int
    categoria_nombre: str
    categoria_activa: bool


@dataclass(frozen=True, slots=True)
class MonthlyBudgetStatusView:
    """Live monthly evaluation across global and category spending caps."""

    mes: date
    es_mes_actual: bool
    dias_mes: int
    dias_transcurridos: int
    dias_restantes: int
    dolar_referencia: DollarRateType
    cotizacion_usd: Decimal | None
    global_status: GlobalBudgetStatusView | None
    categories: list[CategoryBudgetStatusView]
    suma_presupuestos_categorias_ars_eq: Decimal | None


@dataclass(frozen=True, slots=True)
class _BudgetSnapshot:
    """Detached budget row snapshot immune to `session.rollback()` expiration during FX fetches."""

    id_presupuesto: int
    alcance: str
    categoria_id: int | None
    monto: Decimal
    moneda: CurrencyCode
    updated_at: datetime


class _EvaluationFields(TypedDict):
    """Typed field map unpacking `BudgetEvaluation` into status view subclasses."""

    monto_tope: Decimal
    moneda: CurrencyCode
    tope_ars_eq: Decimal | None
    tope_usd_eq: Decimal | None
    gastado_ars: Decimal
    gastado_usd: Decimal
    gastado_ars_eq: Decimal | None
    comprometido_ars_eq: Decimal | None
    variables_ars: Decimal
    restante_ars_eq: Decimal | None
    porcentaje_usado: Decimal | None
    estado: BudgetAlertStatus
    proyeccion_cierre_ars_eq: Decimal | None
    proyeccion_porcentaje: Decimal | None
    proyeccion_excede_tope: bool | None
    margen_diario_ars_eq: Decimal | None


def _snapshot_budget(row: Budget) -> _BudgetSnapshot:
    return _BudgetSnapshot(
        id_presupuesto=row.id_presupuesto,
        alcance=row.alcance,
        categoria_id=row.categoria_id,
        monto=row.monto,
        moneda=validate_currency(row.moneda),
        updated_at=clock.ensure_aware_art(row.updated_at),
    )


def _partition_budgets(
    rows: Sequence[Budget],
) -> tuple[_BudgetSnapshot | None, list[_BudgetSnapshot]]:
    """Detach and split budget rows into the optional global cap and per-category caps."""
    global_budget: _BudgetSnapshot | None = None
    category_budgets: list[_BudgetSnapshot] = []
    for row in rows:
        snapshot = _snapshot_budget(row)
        if snapshot.alcance == GLOBAL_BUDGET_SCOPE:
            global_budget = snapshot
        elif snapshot.alcance == CATEGORY_BUDGET_SCOPE:
            category_budgets.append(snapshot)
    return global_budget, category_budgets


def _require_category_info(
    snapshot: _BudgetSnapshot,
    *,
    category_meta: dict[int, CategoryInfo],
) -> tuple[int, CategoryInfo]:
    if snapshot.categoria_id is None:
        raise RuntimeError(
            f"Category budget row {snapshot.id_presupuesto} is missing categoria_id."
        )
    meta = category_meta.get(snapshot.categoria_id)
    if meta is None:
        raise RuntimeError(
            f"Budget row {snapshot.id_presupuesto} references missing category "
            f"{snapshot.categoria_id}."
        )
    return snapshot.categoria_id, meta


def _evaluation_fields(evaluation: BudgetEvaluation) -> _EvaluationFields:
    return {
        "monto_tope": evaluation.monto_tope,
        "moneda": evaluation.moneda,
        "tope_ars_eq": evaluation.tope_ars_eq,
        "tope_usd_eq": evaluation.tope_usd_eq,
        "gastado_ars": evaluation.gastado_ars,
        "gastado_usd": evaluation.gastado_usd,
        "gastado_ars_eq": evaluation.gastado_ars_eq,
        "comprometido_ars_eq": evaluation.comprometido_ars_eq,
        "variables_ars": evaluation.variables_ars,
        "restante_ars_eq": evaluation.restante_ars_eq,
        "porcentaje_usado": evaluation.porcentaje_usado,
        "estado": evaluation.estado,
        "proyeccion_cierre_ars_eq": evaluation.proyeccion_cierre_ars_eq,
        "proyeccion_porcentaje": evaluation.proyeccion_porcentaje,
        "proyeccion_excede_tope": evaluation.proyeccion_excede_tope,
        "margen_diario_ars_eq": evaluation.margen_diario_ars_eq,
    }


def _to_global_config(snapshot: _BudgetSnapshot) -> BudgetConfigView:
    return BudgetConfigView(
        id_presupuesto=snapshot.id_presupuesto,
        monto=snapshot.monto,
        moneda=snapshot.moneda,
        updated_at=snapshot.updated_at,
    )


def _to_category_config(
    snapshot: _BudgetSnapshot,
    *,
    meta: CategoryInfo,
) -> CategoryBudgetConfigView:
    return CategoryBudgetConfigView(
        id_presupuesto=snapshot.id_presupuesto,
        categoria_id=meta.id_categoria,
        categoria_nombre=meta.nombre,
        categoria_activa=meta.activa,
        monto=snapshot.monto,
        moneda=snapshot.moneda,
        updated_at=snapshot.updated_at,
    )


def _validate_category_id(categoria_id: int) -> int:
    if isinstance(categoria_id, bool) or not isinstance(categoria_id, int) or categoria_id < 1:
        raise ValidationDomainError(
            "Parameter 'categoria_id' must be a positive integer.",
            code="invalid_category_id",
        )
    return categoria_id


def list_budgets(session: Session) -> BudgetConfigListView:
    """Return the active global cap (if any) and all configured category caps sorted by name."""
    global_budget, category_budgets = _partition_budgets(repository.list_budgets(session))
    category_meta = (
        categories_service.get_category_info_map(session, include_inactive=True)
        if category_budgets
        else {}
    )
    category_views = [
        _to_category_config(
            snapshot,
            meta=_require_category_info(snapshot, category_meta=category_meta)[1],
        )
        for snapshot in category_budgets
    ]
    category_views.sort(key=lambda item: item.categoria_nombre.lower())

    return BudgetConfigListView(
        global_budget=_to_global_config(global_budget) if global_budget is not None else None,
        category_budgets=category_views,
    )


def upsert_global_budget(
    session: Session,
    *,
    monto: MoneyInput,
    moneda: str = DEFAULT_BUDGET_CURRENCY,
) -> BudgetConfigView:
    """Create or update the single global monthly spending cap."""
    validated_amount = validate_positive_money(monto, field_name="monto")
    validated_currency = validate_currency(moneda.strip().upper())
    now = clock.now_art()

    try:
        row = repository.upsert_global_budget(
            session,
            monto=validated_amount,
            moneda=validated_currency,
            updated_at=now,
        )
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise ValidationDomainError(
            "Unable to save global budget due to a database constraint.",
            code="budget_constraint_error",
        ) from exc

    return _to_global_config(_snapshot_budget(row))


def delete_global_budget(session: Session) -> None:
    """Remove the configured global monthly spending cap."""
    row = repository.get_global_budget(session)
    if row is None:
        raise NotFoundError(
            "Global monthly budget is not configured.",
            code="global_budget_not_found",
        )
    repository.delete_budget(session, budget=row)
    session.commit()


def upsert_category_budget(
    session: Session,
    *,
    categoria_id: int,
    monto: MoneyInput,
    moneda: str = DEFAULT_BUDGET_CURRENCY,
) -> CategoryBudgetConfigView:
    """Create or update the monthly spending cap for an active expense category."""
    validated_category_id = _validate_category_id(categoria_id)
    validated_amount = validate_positive_money(monto, field_name="monto")
    validated_currency = validate_currency(moneda.strip().upper())
    category_info = categories_service.ensure_category_active(
        session, category_id=validated_category_id
    )
    now = clock.now_art()

    try:
        row = repository.upsert_category_budget(
            session,
            categoria_id=validated_category_id,
            monto=validated_amount,
            moneda=validated_currency,
            updated_at=now,
        )
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise ValidationDomainError(
            "Unable to save category budget due to a database constraint.",
            code="budget_constraint_error",
        ) from exc

    return _to_category_config(_snapshot_budget(row), meta=category_info)


def delete_category_budget(session: Session, *, categoria_id: int) -> None:
    """Remove a configured category budget (works even if the category was later deactivated)."""
    validated_category_id = _validate_category_id(categoria_id)
    row = repository.get_category_budget(session, categoria_id=validated_category_id)
    if row is None:
        raise NotFoundError(
            f"Budget for category {validated_category_id} is not configured.",
            code="category_budget_not_found",
        )
    repository.delete_budget(session, budget=row)
    session.commit()


def get_monthly_budget_status(
    session: Session,
    *,
    year: int | None = None,
    month: int | None = None,
) -> MonthlyBudgetStatusView:
    """Evaluate configured budgets against live monthly spending from `analytics.service`."""
    today = clock.today_art()
    if year is None and month is None:
        target_month = first_day_of_month(today)
    else:
        target_month, _ = resolve_month_bounds(year, month)

    window = domain.compute_month_progress_window(target_month=target_month, today=today)
    # Detach budget rows immediately so a cold-cache rollback in `rates.service` cannot expire ORM
    # attributes and trigger N+1 lazy refreshes or `ObjectDeletedError`.
    global_budget, category_budgets = _partition_budgets(repository.list_budgets(session))

    if global_budget is None and not category_budgets:
        return MonthlyBudgetStatusView(
            mes=window.mes,
            es_mes_actual=window.es_mes_actual,
            dias_mes=window.dias_mes,
            dias_transcurridos=window.dias_transcurridos,
            dias_restantes=window.dias_restantes,
            dolar_referencia=settings_service.get_reference_dollar(session),
            cotizacion_usd=None,
            global_status=None,
            categories=[],
            suma_presupuestos_categorias_ars_eq=ZERO_AMOUNT,
        )

    summary = (
        analytics_service.get_monthly_summary(
            session,
            year=target_month.year,
            month=target_month.month,
        )
        if global_budget is not None
        else None
    )
    breakdown = (
        analytics_service.get_category_breakdown(
            session,
            year=target_month.year,
            month=target_month.month,
        )
        if category_budgets
        else None
    )

    if summary is not None:
        dolar_referencia: DollarRateType = summary.dolar_referencia
        effective_rate: Decimal | None = summary.cotizacion_usd
    elif breakdown is not None:
        dolar_referencia = breakdown.dolar_referencia
        effective_rate = breakdown.cotizacion_usd
    else:
        raise RuntimeError("At least one analytics snapshot must be loaded when budgets exist.")

    global_status: GlobalBudgetStatusView | None = None
    if global_budget is not None and summary is not None:
        global_eval = domain.evaluate_budget(
            BudgetTarget(monto=global_budget.monto, moneda=global_budget.moneda),
            MonthlyExpenseSnapshot(
                gastos_variables_ars=summary.gastos_variables_ars,
                gastos_fijos_ars=summary.gastos_fijos_ars,
                gastos_fijos_usd=summary.gastos_fijos_usd,
                cuotas_ars=summary.cuotas_ars,
                cuotas_usd=summary.cuotas_usd,
            ),
            window=window,
            usd_rate=effective_rate,
        )
        global_status = GlobalBudgetStatusView(
            id_presupuesto=global_budget.id_presupuesto,
            **_evaluation_fields(global_eval),
        )

    category_statuses: list[CategoryBudgetStatusView] = []
    category_targets: list[BudgetTarget] = []
    if category_budgets and breakdown is not None:
        category_meta = categories_service.get_category_info_map(session, include_inactive=True)
        expenses_by_cat_id = {item.categoria_id: item for item in breakdown.items}

        for snapshot in category_budgets:
            cat_id, meta = _require_category_info(snapshot, category_meta=category_meta)
            target = BudgetTarget(monto=snapshot.monto, moneda=snapshot.moneda)
            category_targets.append(target)

            cat_item = expenses_by_cat_id.get(cat_id)
            cat_expenses = (
                MonthlyExpenseSnapshot(
                    gastos_variables_ars=cat_item.gastos_variables_ars,
                    gastos_fijos_ars=cat_item.gastos_fijos_ars,
                    gastos_fijos_usd=cat_item.gastos_fijos_usd,
                    cuotas_ars=cat_item.cuotas_ars,
                    cuotas_usd=cat_item.cuotas_usd,
                )
                if cat_item is not None
                else MonthlyExpenseSnapshot()
            )
            cat_eval = domain.evaluate_budget(
                target,
                cat_expenses,
                window=window,
                usd_rate=effective_rate,
            )
            category_statuses.append(
                CategoryBudgetStatusView(
                    id_presupuesto=snapshot.id_presupuesto,
                    categoria_id=cat_id,
                    categoria_nombre=meta.nombre,
                    categoria_activa=meta.activa,
                    **_evaluation_fields(cat_eval),
                )
            )

        category_statuses.sort(
            key=lambda item: (
                item.porcentaje_usado is None,
                -(item.porcentaje_usado or ZERO_AMOUNT),
                item.categoria_nombre.lower(),
            )
        )

    suma_categorias_ars_eq = domain.sum_budget_targets_ars_eq(
        category_targets,
        usd_rate=effective_rate,
    )

    return MonthlyBudgetStatusView(
        mes=window.mes,
        es_mes_actual=window.es_mes_actual,
        dias_mes=window.dias_mes,
        dias_transcurridos=window.dias_transcurridos,
        dias_restantes=window.dias_restantes,
        dolar_referencia=dolar_referencia,
        cotizacion_usd=effective_rate,
        global_status=global_status,
        categories=category_statuses,
        suma_presupuestos_categorias_ars_eq=suma_categorias_ars_eq,
    )
