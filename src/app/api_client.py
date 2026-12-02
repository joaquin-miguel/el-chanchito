"""HTTP client for the Streamlit UI to talk exclusively to FastAPI.

The UI never touches SQLAlchemy or services directly: every read and write goes through
this client with the configured Bearer token.
"""

from datetime import date
from typing import Any, Final

import httpx2
from pydantic import TypeAdapter

from core.exceptions import ElChanchitoError
from domain.enums import (
    Currency,
    IncomeType,
    ReferenceDollarType,
    TripCategory,
    TripCurrency,
    TripItemStatus,
)
from domain.schemas import (
    BudgetRule,
    CategoryExpenseRow,
    CategoryRead,
    CommittedInstallmentRow,
    FixedExpenseRead,
    IncomeRead,
    InstallmentPurchaseRead,
    MonthlyExpenseHistoryRow,
    MonthlySummary,
    MovementItem,
    RatesSnapshot,
    ReferenceRateSetting,
    SavingsEvolutionRow,
    TripItemRead,
    TripRead,
    TripSummary,
    VariableExpenseRead,
)

DEFAULT_TIMEOUT_SECONDS: Final = 10
_CATEGORY_LIST_ADAPTER = TypeAdapter(list[CategoryRead])
_FIXED_EXPENSE_LIST_ADAPTER = TypeAdapter(list[FixedExpenseRead])
_MOVEMENT_LIST_ADAPTER = TypeAdapter(list[MovementItem])
_SAVINGS_LIST_ADAPTER = TypeAdapter(list[SavingsEvolutionRow])
_CATEGORY_EXPENSE_LIST_ADAPTER = TypeAdapter(list[CategoryExpenseRow])
_COMMITTED_INSTALLMENT_LIST_ADAPTER = TypeAdapter(list[CommittedInstallmentRow])
_EXPENSE_HISTORY_LIST_ADAPTER = TypeAdapter(list[MonthlyExpenseHistoryRow])
_TRIP_LIST_ADAPTER = TypeAdapter(list[TripRead])

_FIELD_LABELS_ES: Final[dict[str, str]] = {
    "amount": "monto",
    "new_amount": "nuevo monto",
    "category": "categoría",
    "concept": "concepto",
    "occurred_on": "fecha",
    "valid_from": "vigente desde",
    "valid_to": "vigente hasta",
    "effective_from": "fecha de cambio",
    "committed_pct": "porcentaje de fijos + cuotas",
    "variable_pct": "porcentaje de variables",
    "savings_pct": "porcentaje de ahorro",
    "kind": "tipo",
    "currency": "moneda",
    "total_amount": "monto total",
    "installment_count": "cantidad de cuotas",
    "first_installment_month": "mes de primera cuota",
    "interest_rate_pct": "recargo (%)",
    "actual_installment_amount": "monto real por cuota",
    "purchase_date": "fecha de compra",
    "month": "mes",
    "reference_type": "cotización de referencia",
    "name": "nombre",
    "destination": "destino",
    "start_date": "fecha de inicio",
    "end_date": "fecha de regreso",
    "notes": "notas",
    "status": "estado",
    "manual_exchange_rate": "tipo de cambio manual",
}


class ApiClientError(ElChanchitoError):
    """Error communicating with the FastAPI backend, carrying a user-facing message."""

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


def _format_validation_detail(detail: Any) -> str:
    """Turn FastAPI's 422 ``detail`` (string or list of Pydantic errors) into readable Spanish."""
    if isinstance(detail, str):
        return detail
    if isinstance(detail, list):
        messages: list[str] = []
        for item in detail:
            if not isinstance(item, dict):
                continue
            loc = item.get("loc", ())
            raw_field = str(loc[-1]) if loc else ""
            field_label = _FIELD_LABELS_ES.get(raw_field, raw_field)
            msg = str(item.get("msg", "valor inválido"))
            messages.append(f"{field_label}: {msg}" if field_label else msg)
        if messages:
            return "Revisá los datos ingresados — " + "; ".join(messages)
    return "Los datos ingresados no son válidos."


class ChanchitoApiClient:
    """Synchronous HTTP client bound to one API base URL and Bearer token."""

    def __init__(
        self,
        base_url: str,
        api_token: str,
        *,
        timeout: int = DEFAULT_TIMEOUT_SECONDS,
        transport: httpx2.BaseTransport | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._headers = {"Authorization": f"Bearer {api_token}"}
        self._timeout = timeout
        self._transport = transport

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, str] | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> Any:
        try:
            with httpx2.Client(
                base_url=self._base_url,
                headers=self._headers,
                timeout=self._timeout,
                transport=self._transport,
            ) as http:
                response = http.request(method, path, params=params, json=json_body)
        except httpx2.TimeoutException as error:
            raise ApiClientError(
                f"La API en {self._base_url} tardó demasiado en responder. "
                "Si estás en la demo gratuita, el servidor puede estar despertando "
                "tras inactividad; volvé a intentar en unos segundos."
            ) from error
        except httpx2.RequestError as error:
            raise ApiClientError(
                f"No se pudo conectar con la API en {self._base_url}. "
                "Verificá que el servidor (uvicorn) esté corriendo."
            ) from error

        self._check_response(response)
        if response.status_code == 204 or not response.content:
            return None
        return response.json()

    def _check_response(self, response: httpx2.Response) -> None:
        if response.is_success:
            return

        detail: Any = None
        try:
            payload = response.json()
            if isinstance(payload, dict):
                detail = payload.get("detail")
        except ValueError:
            detail = None

        code = response.status_code
        if code == 401:
            raise ApiClientError(
                "Error de autenticación (401): revisá que API_TOKEN en tu .env "
                "coincida con el de la API.",
                status_code=code,
            )
        if code == 404:
            msg = detail if isinstance(detail, str) else "Recurso no encontrado."
            raise ApiClientError(msg, status_code=code)
        if code == 422:
            raise ApiClientError(_format_validation_detail(detail), status_code=code)
        if code == 503:
            msg = (
                detail
                if isinstance(detail, str)
                else "El servicio no está disponible en este momento."
            )
            raise ApiClientError(msg, status_code=code)
        if code >= 500:
            raise ApiClientError(
                "La API devolvió un error interno (500). Revisá la consola donde corre uvicorn.",
                status_code=code,
            )
        raise ApiClientError(f"Error inesperado de la API (HTTP {code}).", status_code=code)

    def get_categories(self) -> list[CategoryRead]:
        """Fetch all available expense categories."""
        data = self._request("GET", "/api/v1/categories")
        return _CATEGORY_LIST_ADAPTER.validate_python(data)

    def get_monthly_summary(self, month: date | None = None) -> MonthlySummary:
        """Fetch the live financial summary for ``month`` (or current month if omitted)."""
        params = {"month": month.strftime("%Y-%m")} if month is not None else None
        data = self._request("GET", "/api/v1/summary", params=params)
        return MonthlySummary.model_validate(data)

    def create_variable_expense(
        self,
        *,
        amount: str,
        category: str,
        occurred_on: date,
        concept: str | None = None,
    ) -> VariableExpenseRead:
        """Register a variable expense through the API."""
        payload: dict[str, Any] = {
            "amount": amount,
            "category": category,
            "occurred_on": occurred_on.isoformat(),
            "concept": concept,
        }
        data = self._request("POST", "/api/v1/expenses/variable", json_body=payload)
        return VariableExpenseRead.model_validate(data)

    def create_income(
        self,
        *,
        amount: str,
        concept: str,
        kind: IncomeType,
        currency: Currency,
        occurred_on: date,
    ) -> IncomeRead:
        """Register an income movement through the API."""
        payload: dict[str, Any] = {
            "amount": amount,
            "concept": concept,
            "kind": kind.value,
            "currency": currency.value,
            "occurred_on": occurred_on.isoformat(),
        }
        data = self._request("POST", "/api/v1/incomes", json_body=payload)
        return IncomeRead.model_validate(data)

    def create_installment_purchase(
        self,
        *,
        concept: str,
        category: str,
        total_amount: str,
        installment_count: int,
        first_installment_month: date,
        currency: Currency = Currency.ARS,
        interest_rate_pct: str = "0",
        actual_installment_amount: str | None = None,
        purchase_date: date | None = None,
    ) -> InstallmentPurchaseRead:
        """Register an installment purchase plan through the API."""
        payload: dict[str, Any] = {
            "concept": concept,
            "category": category,
            "total_amount": total_amount,
            "currency": currency.value,
            "installment_count": installment_count,
            "first_installment_month": first_installment_month.isoformat(),
            "interest_rate_pct": interest_rate_pct,
            "actual_installment_amount": actual_installment_amount,
            "purchase_date": purchase_date.isoformat() if purchase_date is not None else None,
        }
        data = self._request("POST", "/api/v1/installments", json_body=payload)
        return InstallmentPurchaseRead.model_validate(data)

    def get_fixed_expenses(self) -> list[FixedExpenseRead]:
        """Fetch currently active fixed expenses and subscriptions."""
        data = self._request("GET", "/api/v1/expenses/fixed")
        return _FIXED_EXPENSE_LIST_ADAPTER.validate_python(data)

    def create_fixed_expense(
        self,
        *,
        concept: str,
        category: str,
        amount: str,
        valid_from: date,
        currency: Currency = Currency.ARS,
        valid_to: date | None = None,
    ) -> FixedExpenseRead:
        """Register a new recurring fixed expense or subscription."""
        payload: dict[str, Any] = {
            "concept": concept,
            "category": category,
            "amount": amount,
            "currency": currency.value,
            "valid_from": valid_from.isoformat(),
            "valid_to": valid_to.isoformat() if valid_to is not None else None,
        }
        data = self._request("POST", "/api/v1/expenses/fixed", json_body=payload)
        return FixedExpenseRead.model_validate(data)

    def update_fixed_expense_amount(
        self,
        fixed_expense_id: int,
        *,
        new_amount: str,
        effective_from: date,
    ) -> FixedExpenseRead:
        """Update a fixed expense amount preserving history (SCD Type 2)."""
        payload: dict[str, Any] = {
            "new_amount": new_amount,
            "effective_from": effective_from.isoformat(),
        }
        data = self._request(
            "PUT", f"/api/v1/expenses/fixed/{fixed_expense_id}/amount", json_body=payload
        )
        return FixedExpenseRead.model_validate(data)

    def close_fixed_expense(
        self,
        fixed_expense_id: int,
        *,
        valid_to: date,
    ) -> FixedExpenseRead:
        """Close an active fixed expense on ``valid_to``."""
        payload: dict[str, Any] = {"valid_to": valid_to.isoformat()}
        data = self._request(
            "PATCH", f"/api/v1/expenses/fixed/{fixed_expense_id}/close", json_body=payload
        )
        return FixedExpenseRead.model_validate(data)

    def get_budget_rule(self) -> BudgetRule:
        """Fetch the user's configured budget allocation percentages (default 50/30/20)."""
        data = self._request("GET", "/api/v1/settings/budget-rule")
        return BudgetRule.model_validate(data)

    def update_budget_rule(self, rule: BudgetRule) -> BudgetRule:
        """Persist custom budget allocation percentages."""
        data = self._request(
            "PUT",
            "/api/v1/settings/budget-rule",
            json_body={
                "committed_pct": rule.committed_pct,
                "variable_pct": rule.variable_pct,
                "savings_pct": rule.savings_pct,
            },
        )
        return BudgetRule.model_validate(data)

    def get_movements(
        self,
        month: date | None = None,
        *,
        limit: int = 20,
    ) -> list[MovementItem]:
        """Fetch recent punctual movements for ``month``."""
        params: dict[str, str] = {"limit": str(limit)}
        if month is not None:
            params["month"] = month.strftime("%Y-%m")
        data = self._request("GET", "/api/v1/movements", params=params)
        return _MOVEMENT_LIST_ADAPTER.validate_python(data)

    def delete_variable_expense(self, expense_id: int) -> None:
        """Delete a variable expense by id."""
        self._request("DELETE", f"/api/v1/expenses/variable/{expense_id}")

    def delete_income(self, income_id: int) -> None:
        """Delete an income movement by id."""
        self._request("DELETE", f"/api/v1/incomes/{income_id}")

    def delete_installment_purchase(self, purchase_id: int) -> None:
        """Delete an installment purchase plan by id."""
        self._request("DELETE", f"/api/v1/installments/{purchase_id}")

    def get_savings_evolution(self, *, year: int | None = None) -> list[SavingsEvolutionRow]:
        """Fetch monthly savings evolution built by dbt."""
        params = {"year": str(year)} if year is not None else None
        data = self._request("GET", "/api/v1/analytics/savings-evolution", params=params)
        return _SAVINGS_LIST_ADAPTER.validate_python(data)

    def get_expenses_by_category(
        self,
        *,
        year: int | None = None,
        month: date | None = None,
    ) -> list[CategoryExpenseRow]:
        """Fetch aggregated expenses per category built by dbt."""
        params: dict[str, str] = {}
        if year is not None:
            params["year"] = str(year)
        if month is not None:
            params["month"] = month.strftime("%Y-%m")
        data = self._request(
            "GET",
            "/api/v1/analytics/expenses-by-category",
            params=params or None,
        )
        return _CATEGORY_EXPENSE_LIST_ADAPTER.validate_python(data)

    def get_committed_installments(self) -> list[CommittedInstallmentRow]:
        """Fetch the monthly schedule of committed card installments built by dbt."""
        data = self._request("GET", "/api/v1/analytics/committed-installments")
        return _COMMITTED_INSTALLMENT_LIST_ADAPTER.validate_python(data)

    def get_monthly_expenses_history(
        self,
        *,
        year: int | None = None,
        include_excel: bool = True,
    ) -> list[MonthlyExpenseHistoryRow]:
        """Fetch unified monthly total expenses (app + historical Excel) built by dbt."""
        params: dict[str, str] = {}
        if year is not None:
            params["year"] = str(year)
        if not include_excel:
            params["include_excel"] = "false"
        data = self._request(
            "GET",
            "/api/v1/analytics/monthly-expenses-history",
            params=params or None,
        )
        return _EXPENSE_HISTORY_LIST_ADAPTER.validate_python(data)

    def get_rates(self, *, refresh: bool = False) -> RatesSnapshot:
        """Fetch current exchange rates (cached 5 min unless ``refresh=True``)."""
        params = {"refresh": "true"} if refresh else None
        data = self._request("GET", "/api/v1/rates", params=params)
        return RatesSnapshot.model_validate(data)

    def get_reference_rate(self) -> ReferenceDollarType:
        """Fetch the user's configured USD reference quote variant."""
        data = self._request("GET", "/api/v1/settings/reference-rate")
        return ReferenceRateSetting.model_validate(data).reference_type

    def update_reference_rate(self, reference_type: ReferenceDollarType) -> ReferenceDollarType:
        """Persist the user's chosen USD reference quote variant."""
        data = self._request(
            "PUT",
            "/api/v1/settings/reference-rate",
            json_body={"reference_type": reference_type.value},
        )
        return ReferenceRateSetting.model_validate(data).reference_type

    def get_trips(self) -> list[TripRead]:
        """Fetch all trip plans ordered by start date descending."""
        data = self._request("GET", "/api/v1/trips")
        return _TRIP_LIST_ADAPTER.validate_python(data)

    def create_trip(
        self,
        *,
        name: str,
        destination: str,
        start_date: date,
        end_date: date | None = None,
        notes: str | None = None,
    ) -> TripRead:
        """Create a new trip plan."""
        payload: dict[str, Any] = {
            "name": name,
            "destination": destination,
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat() if end_date is not None else None,
            "notes": notes,
        }
        data = self._request("POST", "/api/v1/trips", json_body=payload)
        return TripRead.model_validate(data)

    def get_trip_summary(self, trip_id: int) -> TripSummary:
        """Fetch full cost breakdown and monthly savings plan for ``trip_id``."""
        data = self._request("GET", f"/api/v1/trips/{trip_id}/summary")
        return TripSummary.model_validate(data)

    def delete_trip(self, trip_id: int) -> None:
        """Delete a trip and all of its items."""
        self._request("DELETE", f"/api/v1/trips/{trip_id}")

    def add_trip_item(
        self,
        trip_id: int,
        *,
        category: TripCategory,
        concept: str,
        amount: str,
        currency: TripCurrency,
        status: TripItemStatus,
        manual_exchange_rate: str | None = None,
    ) -> TripItemRead:
        """Add a budget/expense item to ``trip_id``."""
        payload: dict[str, Any] = {
            "category": category.value,
            "concept": concept,
            "amount": amount,
            "currency": currency.value,
            "status": status.value,
            "manual_exchange_rate": manual_exchange_rate,
        }
        data = self._request("POST", f"/api/v1/trips/{trip_id}/items", json_body=payload)
        return TripItemRead.model_validate(data)

    def update_trip_item_status(
        self,
        trip_id: int,
        item_id: int,
        status: TripItemStatus,
    ) -> TripItemRead:
        """Update an item's lifecycle status (estimado / reservado / pagado)."""
        data = self._request(
            "PATCH",
            f"/api/v1/trips/{trip_id}/items/{item_id}/status",
            json_body={"status": status.value},
        )
        return TripItemRead.model_validate(data)

    def delete_trip_item(self, trip_id: int, item_id: int) -> None:
        """Delete one item from ``trip_id``."""
        self._request("DELETE", f"/api/v1/trips/{trip_id}/items/{item_id}")
