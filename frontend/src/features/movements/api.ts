import { apiClient } from "@/shared/api/client";
import { buildApiError } from "@/shared/api/errors";
import type { components } from "@/shared/api/schema";

export type VariableExpense = components["schemas"]["VariableExpenseResponse"];
export type VariableExpenseCreate = components["schemas"]["VariableExpenseCreateRequest"];
export type VariableExpenseUpdate = components["schemas"]["VariableExpenseUpdateRequest"];

export type Income = components["schemas"]["IncomeResponse"];
export type IncomeCreate = components["schemas"]["IncomeCreateRequest"];
export type IncomeUpdate = components["schemas"]["IncomeUpdateRequest"];
export type IncomeType = Income["tipo"];
export type MovementCurrency = Income["moneda"];

export const INCOME_TYPE_LABELS: Record<IncomeType, string> = {
  sueldo: "Sueldo",
  bono: "Bono",
  otro: "Otro",
};

export interface ExpenseListParams {
  year: number;
  month: number;
  categoriaId?: number;
  medioPagoId?: number;
  sinMedioPago?: boolean;
}

export interface IncomeListParams {
  year: number;
  month: number;
}

export async function fetchExpenses({
  year,
  month,
  categoriaId,
  medioPagoId,
  sinMedioPago,
}: ExpenseListParams): Promise<VariableExpense[]> {
  const { data, error, response } = await apiClient.GET("/api/v1/movements/expenses", {
    params: {
      query: {
        year,
        month,
        ...(categoriaId !== undefined ? { categoria_id: categoriaId } : {}),
        ...(medioPagoId !== undefined ? { medio_pago_id: medioPagoId } : {}),
        ...(sinMedioPago ? { sin_medio_pago: true } : {}),
      },
    },
  });
  if (error || !data) {
    throw buildApiError(error, response);
  }
  return data;
}

export async function createExpense(payload: VariableExpenseCreate): Promise<VariableExpense> {
  const { data, error, response } = await apiClient.POST("/api/v1/movements/expenses", {
    body: payload,
  });
  if (error || !data) {
    throw buildApiError(error, response);
  }
  return data;
}

export async function updateExpense(
  expenseId: number,
  payload: VariableExpenseUpdate,
): Promise<VariableExpense> {
  const { data, error, response } = await apiClient.PATCH(
    "/api/v1/movements/expenses/{id_gasto_variable}",
    {
      params: { path: { id_gasto_variable: expenseId } },
      body: payload,
    },
  );
  if (error || !data) {
    throw buildApiError(error, response);
  }
  return data;
}

export async function deleteExpense(expenseId: number): Promise<void> {
  const { error, response } = await apiClient.DELETE(
    "/api/v1/movements/expenses/{id_gasto_variable}",
    {
      params: { path: { id_gasto_variable: expenseId } },
    },
  );
  if (error) {
    throw buildApiError(error, response);
  }
}

export async function fetchIncomes({ year, month }: IncomeListParams): Promise<Income[]> {
  const { data, error, response } = await apiClient.GET("/api/v1/movements/incomes", {
    params: { query: { year, month } },
  });
  if (error || !data) {
    throw buildApiError(error, response);
  }
  return data;
}

export async function createIncome(payload: IncomeCreate): Promise<Income> {
  const { data, error, response } = await apiClient.POST("/api/v1/movements/incomes", {
    body: payload,
  });
  if (error || !data) {
    throw buildApiError(error, response);
  }
  return data;
}

export async function updateIncome(incomeId: number, payload: IncomeUpdate): Promise<Income> {
  const { data, error, response } = await apiClient.PATCH(
    "/api/v1/movements/incomes/{id_ingreso}",
    {
      params: { path: { id_ingreso: incomeId } },
      body: payload,
    },
  );
  if (error || !data) {
    throw buildApiError(error, response);
  }
  return data;
}

export async function deleteIncome(incomeId: number): Promise<void> {
  const { error, response } = await apiClient.DELETE("/api/v1/movements/incomes/{id_ingreso}", {
    params: { path: { id_ingreso: incomeId } },
  });
  if (error) {
    throw buildApiError(error, response);
  }
}
