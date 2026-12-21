import { apiClient } from "@/shared/api/client";
import { buildApiError, getApiErrorMessage } from "@/shared/api/errors";
import type { components } from "@/shared/api/schema";

export type FixedExpense = components["schemas"]["FixedExpenseResponse"];
export type FixedExpenseCreate = components["schemas"]["FixedExpenseCreateRequest"];
export type FixedExpenseUpdate = components["schemas"]["FixedExpenseUpdateRequest"];
export type FixedExpenseVersionCreate = components["schemas"]["FixedExpenseVersionCreateRequest"];
export type FixedExpenseVersionResult = components["schemas"]["FixedExpenseVersionResultResponse"];
export type FixedExpenseCurrency = FixedExpense["moneda"];
export type VigenciaStatus = "scheduled" | "active" | "ended";

export function getVigenciaStatus(item: FixedExpense, todayIso: string): VigenciaStatus {
  if (item.vigente_desde > todayIso) {
    return "scheduled";
  }
  if (item.vigente_hasta !== null && item.vigente_hasta < todayIso) {
    return "ended";
  }
  return "active";
}

export interface MonthlyFixedExpensesParams {
  year: number;
  month: number;
  categoriaId?: number;
  medioPagoId?: number;
  sinMedioPago?: boolean;
}

export interface FixedExpensesHistoryParams {
  categoriaId?: number;
  medioPagoId?: number;
  sinMedioPago?: boolean;
}

export function getFixedExpenseErrorMessage(error: unknown, fallback: string): string {
  return getApiErrorMessage(error, fallback);
}

export async function fetchMonthlyFixedExpenses({
  year,
  month,
  categoriaId,
  medioPagoId,
  sinMedioPago,
}: MonthlyFixedExpensesParams): Promise<FixedExpense[]> {
  const { data, error, response } = await apiClient.GET("/api/v1/fixed-expenses", {
    params: {
      query: {
        year,
        month,
        include_history: false,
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

export async function fetchFixedExpensesHistory({
  categoriaId,
  medioPagoId,
  sinMedioPago,
}: FixedExpensesHistoryParams = {}): Promise<FixedExpense[]> {
  const { data, error, response } = await apiClient.GET("/api/v1/fixed-expenses", {
    params: {
      query: {
        include_history: true,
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

export async function createFixedExpense(payload: FixedExpenseCreate): Promise<FixedExpense> {
  const { data, error, response } = await apiClient.POST("/api/v1/fixed-expenses", {
    body: payload,
  });
  if (error || !data) {
    throw buildApiError(error, response);
  }
  return data;
}

export async function createFixedExpenseVersion(
  fixedExpenseId: number,
  payload: FixedExpenseVersionCreate,
): Promise<FixedExpenseVersionResult> {
  const { data, error, response } = await apiClient.POST(
    "/api/v1/fixed-expenses/{id_gasto_fijo}/versions",
    {
      params: { path: { id_gasto_fijo: fixedExpenseId } },
      body: payload,
    },
  );
  if (error || !data) {
    throw buildApiError(error, response);
  }
  return data;
}

export async function updateFixedExpense(
  fixedExpenseId: number,
  payload: FixedExpenseUpdate,
): Promise<FixedExpense> {
  const { data, error, response } = await apiClient.PATCH(
    "/api/v1/fixed-expenses/{id_gasto_fijo}",
    {
      params: { path: { id_gasto_fijo: fixedExpenseId } },
      body: payload,
    },
  );
  if (error || !data) {
    throw buildApiError(error, response);
  }
  return data;
}

export async function deleteFixedExpense(fixedExpenseId: number): Promise<void> {
  const { error, response } = await apiClient.DELETE("/api/v1/fixed-expenses/{id_gasto_fijo}", {
    params: { path: { id_gasto_fijo: fixedExpenseId } },
  });
  if (error) {
    throw buildApiError(error, response);
  }
}
