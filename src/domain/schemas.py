"""Pydantic input/output schemas shared across the service layer and adapters (API, UI, bot).

Validation lives here in a single place so neither FastAPI nor Streamlit nor the future
Telegram bot have to repeat domain checks.
"""

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Final, Self

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from core.clock import today
from domain.enums import (
    Currency,
    IncomeType,
    ReferenceDollarType,
    TripCategory,
    TripCurrency,
    TripItemStatus,
)
from domain.installments import (
    MAX_INSTALLMENT_COUNT,
    MIN_INSTALLMENT_COUNT,
    InstallmentPlan,
)
from domain.money import ZERO, NonNegativePercentage, PositiveExchangeRate, PositiveMoney
from domain.months import add_months, first_day_of_month

CONCEPT_MAX_LENGTH: Final = 200
CATEGORY_NAME_MAX_LENGTH: Final = 50
TRIP_NAME_MAX_LENGTH: Final = 120
TRIP_NOTES_MAX_LENGTH: Final = 500


def _reject_datetime(value: object) -> object:
    """Forbid ``datetime`` where a calendar ``date`` is expected (avoids timezone ambiguity)."""
    if isinstance(value, datetime):
        raise ValueError("Expected a calendar date, not a datetime.")
    return value


def _strip_optional_text(value: object) -> object:
    if isinstance(value, str):
        stripped = value.strip()
        return stripped or None
    return value


StrictDate = Annotated[date, BeforeValidator(_reject_datetime)]
RequiredConcept = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=CONCEPT_MAX_LENGTH),
]
OptionalConcept = Annotated[
    Annotated[str, Field(max_length=CONCEPT_MAX_LENGTH)] | None,
    BeforeValidator(_strip_optional_text),
]
CategoryName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=CATEGORY_NAME_MAX_LENGTH),
]


# -----------------------------------------------------------------------------
# Categories
# -----------------------------------------------------------------------------
class CategoryRead(BaseModel):
    """An expense category available for movements."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: int
    name: str


# -----------------------------------------------------------------------------
# Variable expenses
# -----------------------------------------------------------------------------
class VariableExpenseCreate(BaseModel):
    """Payload to register a daily variable expense.

    Minimal load defined in the brief: ``amount`` and ``category`` are required;
    ``occurred_on`` defaults to today (Buenos Aires) and ``concept`` is optional.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    amount: PositiveMoney
    category: CategoryName
    occurred_on: StrictDate = Field(default_factory=today)
    concept: OptionalConcept = None


class VariableExpenseRead(BaseModel):
    """A persisted variable expense."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: int
    occurred_on: date
    concept: str | None
    category_id: int
    category: str
    amount: Decimal
    created_at: datetime


# -----------------------------------------------------------------------------
# Incomes
# -----------------------------------------------------------------------------
class IncomeCreate(BaseModel):
    """Payload to register an income movement."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    amount: PositiveMoney
    concept: RequiredConcept
    kind: IncomeType
    currency: Currency = Currency.ARS
    occurred_on: StrictDate = Field(default_factory=today)


class IncomeRead(BaseModel):
    """A persisted income movement."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: int
    occurred_on: date
    concept: str
    kind: IncomeType
    amount: Decimal
    currency: Currency
    created_at: datetime


# -----------------------------------------------------------------------------
# Installment purchases
# -----------------------------------------------------------------------------
class InstallmentPurchaseCreate(BaseModel):
    """Payload to register a purchase paid in monthly installments."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    concept: RequiredConcept
    category: CategoryName
    total_amount: PositiveMoney
    currency: Currency = Currency.ARS
    installment_count: int = Field(ge=MIN_INSTALLMENT_COUNT, le=MAX_INSTALLMENT_COUNT, strict=True)
    first_installment_month: StrictDate
    interest_rate_pct: NonNegativePercentage = ZERO
    actual_installment_amount: PositiveMoney | None = None
    purchase_date: StrictDate | None = None

    @field_validator("first_installment_month")
    @classmethod
    def _normalize_first_month(cls, value: date) -> date:
        return first_day_of_month(value)

    @model_validator(mode="after")
    def _validate_plan_and_purchase_date(self) -> Self:
        # Delegate every schedule/feasibility rule to InstallmentPlan (single source of truth).
        self.to_plan()
        if self.purchase_date is not None and self.purchase_date >= add_months(
            self.first_installment_month, 1
        ):
            raise ValueError("purchase_date cannot be later than first_installment_month.")
        return self

    def to_plan(self) -> InstallmentPlan:
        """Build the pure domain ``InstallmentPlan`` corresponding to this input."""
        return InstallmentPlan(
            total_amount=self.total_amount,
            installment_count=self.installment_count,
            first_installment_month=self.first_installment_month,
            interest_rate_pct=self.interest_rate_pct,
            actual_installment_amount=self.actual_installment_amount,
        )


class InstallmentPurchaseRead(BaseModel):
    """A persisted installment purchase with its computed financed total."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: int
    concept: str
    category_id: int
    category: str
    total_amount: Decimal
    currency: Currency = Currency.ARS
    installment_count: int
    first_installment_month: date
    interest_rate_pct: Decimal
    actual_installment_amount: Decimal | None
    financed_total: Decimal
    purchase_date: date | None
    created_at: datetime


# -----------------------------------------------------------------------------
# Fixed expenses (subscriptions & recurring bills with SCD Type 2 validity)
# -----------------------------------------------------------------------------
class FixedExpenseCreate(BaseModel):
    """Payload to register a recurring fixed expense or subscription."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    concept: RequiredConcept
    category: CategoryName
    amount: PositiveMoney
    currency: Currency = Currency.ARS
    valid_from: StrictDate = Field(default_factory=today)
    valid_to: StrictDate | None = None

    @model_validator(mode="after")
    def _check_validity_order(self) -> Self:
        if self.valid_to is not None and self.valid_to < self.valid_from:
            raise ValueError("valid_to cannot be earlier than valid_from.")
        return self


class FixedExpenseUpdateAmount(BaseModel):
    """Payload to update a fixed expense's amount preserving historical rows (SCD2)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    new_amount: PositiveMoney
    effective_from: StrictDate = Field(default_factory=today)


class FixedExpenseClose(BaseModel):
    """Payload to end an active fixed expense on ``valid_to``."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    valid_to: StrictDate = Field(default_factory=today)


class FixedExpenseRead(BaseModel):
    """A persisted fixed expense validity row."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: int
    concept: str
    category_id: int
    category: str
    amount: Decimal
    currency: Currency = Currency.ARS
    valid_from: date
    valid_to: date | None
    created_at: datetime


# -----------------------------------------------------------------------------
# User settings (budget allocation rule)
# -----------------------------------------------------------------------------
class BudgetRule(BaseModel):
    """User-configurable percentage targets for committed, variable and savings buckets.

    Defaults to 50 / 30 / 20; the three integer percentages must add up to 100.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    committed_pct: int = Field(ge=0, le=100, strict=True)
    variable_pct: int = Field(ge=0, le=100, strict=True)
    savings_pct: int = Field(ge=0, le=100, strict=True)

    @model_validator(mode="after")
    def _check_sum_equals_hundred(self) -> Self:
        total = self.committed_pct + self.variable_pct + self.savings_pct
        if total != 100:
            raise ValueError(
                f"Los tres porcentajes deben sumar exactamente 100 % (suman {total} %)."
            )
        return self


DEFAULT_BUDGET_RULE: Final = BudgetRule(committed_pct=50, variable_pct=30, savings_pct=20)


class MovementKind(StrEnum):
    """Kind of punctual movement displayed in the monthly history list."""

    VARIABLE_EXPENSE = "variable_expense"
    INCOME = "income"
    INSTALLMENT_PURCHASE = "installment_purchase"


class MovementItem(BaseModel):
    """Unified read item for the recent-movements list in 'Inicio'."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: int
    kind: MovementKind
    occurred_on: date
    concept: str | None
    category: str | None
    amount: Decimal
    currency: Currency
    detail: str | None
    created_at: datetime


# -----------------------------------------------------------------------------
# Monthly summary
# -----------------------------------------------------------------------------
class MonthlyInstallmentItem(BaseModel):
    """One installment billed in the summarized month."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    purchase_id: int
    concept: str
    category: str
    number: int
    count: int
    label: str
    amount: Decimal
    currency: Currency = Currency.ARS


class MonthlySummary(BaseModel):
    """Live snapshot of a calendar month (lightweight SQL, no dbt needed).

    ``balance_ars`` reflects ARS cash flow (``income_ars - total_expenses``).
    USD incomes, fixed expenses and installments are reported separately so currencies
    are never mixed without an explicit exchange rate.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    month: date
    income_ars: Decimal
    income_usd: Decimal
    fixed_expenses: Decimal
    fixed_expenses_usd: Decimal = Decimal("0.00")
    variable_expenses: Decimal
    installments: Decimal
    installments_usd: Decimal = Decimal("0.00")
    total_expenses: Decimal
    balance_ars: Decimal
    installment_items: tuple[MonthlyInstallmentItem, ...]


# -----------------------------------------------------------------------------
# Analytics marts (read-only responses sourced from dbt tables in `analytics`)
# -----------------------------------------------------------------------------
class SavingsEvolutionRow(BaseModel):
    """One month from ``analytics.mart_capacidad_ahorro``."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    month: date
    income_ars: Decimal
    income_usd: Decimal
    fixed_expenses: Decimal
    fixed_expenses_usd: Decimal = Decimal("0.00")
    variable_expenses: Decimal
    installments: Decimal
    installments_usd: Decimal = Decimal("0.00")
    committed_expenses: Decimal
    total_expenses: Decimal
    savings_ars: Decimal
    savings_rate_pct: Decimal | None


class CategoryExpenseRow(BaseModel):
    """Aggregated expenses for one category from ``analytics.mart_movimientos_mensuales``."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    category: str
    total_amount: Decimal


class CommittedInstallmentRow(BaseModel):
    """One month from ``analytics.mart_cuotas_comprometidas``."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    month: date
    installment_count: int
    purchase_count: int
    committed_amount: Decimal
    committed_amount_usd: Decimal = Decimal("0.00")
    is_current_month: bool
    is_future_month: bool


class MonthlyExpenseHistoryRow(BaseModel):
    """One month from ``analytics.mart_gasto_mensual_historico`` (app + Excel history)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    month: date
    total_expense: Decimal
    source: str
    moving_avg_3m: Decimal
    mom_change_pct: Decimal | None


# -----------------------------------------------------------------------------
# Exchange rates (DolarAPI + daily snapshots in negocio.cotizaciones)
# -----------------------------------------------------------------------------
class ExchangeRateRead(BaseModel):
    """One exchange rate quote (live or historical fallback)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    quoted_on: date
    currency: str
    kind: str
    buy: Decimal | None
    sell: Decimal
    source: str
    updated_at: datetime


class ReferenceRateSetting(BaseModel):
    """User-selected USD reference quote variant (e.g. ``mep``, ``blue``)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    reference_type: ReferenceDollarType


class RatesSnapshot(BaseModel):
    """Current exchange rates payload served by ``GET /api/v1/rates``."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    reference_type: ReferenceDollarType
    reference_rate: ExchangeRateRead | None
    rates: tuple[ExchangeRateRead, ...]
    is_stale: bool
    fetched_at: datetime


# -----------------------------------------------------------------------------
# Trips module (separate from personal monthly expenses)
# -----------------------------------------------------------------------------
TripName = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=TRIP_NAME_MAX_LENGTH),
]
OptionalTripNotes = Annotated[
    Annotated[str, Field(max_length=TRIP_NOTES_MAX_LENGTH)] | None,
    BeforeValidator(_strip_optional_text),
]


class TripCreate(BaseModel):
    """Payload to create a new trip plan."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: TripName
    destination: TripName
    start_date: StrictDate
    end_date: StrictDate | None = None
    notes: OptionalTripNotes = None

    @model_validator(mode="after")
    def _check_dates(self) -> Self:
        if self.end_date is not None and self.end_date < self.start_date:
            raise ValueError("La fecha de regreso no puede ser anterior a la fecha de inicio.")
        return self


class TripRead(BaseModel):
    """A persisted trip header."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: int
    name: str
    destination: str
    start_date: date
    end_date: date | None
    notes: str | None
    created_at: datetime


class TripItemCreate(BaseModel):
    """Payload to add a budget or expense item to a trip."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    category: TripCategory
    concept: RequiredConcept
    amount: PositiveMoney
    currency: TripCurrency = TripCurrency.ARS
    status: TripItemStatus = TripItemStatus.ESTIMATED
    manual_exchange_rate: PositiveExchangeRate | None = None

    @model_validator(mode="after")
    def _ignore_manual_rate_for_ars(self) -> Self:
        if self.currency == TripCurrency.ARS and self.manual_exchange_rate is not None:
            raise ValueError("Los ítems en ARS no llevan tipo de cambio manual.")
        return self


class TripItemStatusUpdate(BaseModel):
    """Payload to transition a trip item between estimado, reservado and pagado."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    status: TripItemStatus


class TripItemRead(BaseModel):
    """Persisted trip item enriched with its resolved ARS valuation."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: int
    trip_id: int
    category: TripCategory
    concept: str
    amount: Decimal
    currency: TripCurrency
    status: TripItemStatus
    manual_exchange_rate: Decimal | None
    exchange_rate_used: Decimal | None
    rate_is_manual: bool
    amount_ars: Decimal | None
    created_at: datetime


class TripCategoryBreakdown(BaseModel):
    """Total ARS cost aggregated by trip category."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    category: TripCategory
    total_ars: Decimal


class TripSummary(BaseModel):
    """Complete trip view: converted items, category breakdown and monthly savings plan."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    trip: TripRead
    items: tuple[TripItemRead, ...]
    category_breakdown: tuple[TripCategoryBreakdown, ...]
    total_ars: Decimal
    paid_ars: Decimal
    reserved_ars: Decimal
    estimated_ars: Decimal
    remaining_ars: Decimal
    paid_pct: Decimal
    months_remaining: int
    required_monthly_savings_ars: Decimal
    current_monthly_savings_ars: Decimal
    monthly_gap_ars: Decimal
    on_track: bool
    estimated_months_at_current_pace: int | None
    reference_dollar_type: ReferenceDollarType | None
    usd_reference_sell: Decimal | None
    total_usd: Decimal | None
    remaining_usd: Decimal | None
    required_monthly_savings_usd: Decimal | None
    missing_rate_currencies: tuple[str, ...]
    rates_are_stale: bool
