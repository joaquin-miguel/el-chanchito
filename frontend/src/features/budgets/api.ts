import { apiClient } from "@/shared/api/client";
import { buildApiError } from "@/shared/api/errors";
import type { components } from "@/shared/api/schema";

export type BudgetUpsert = components["schemas"]["BudgetUpsertRequest"];
export type BudgetConfig = components["schemas"]["BudgetConfigResponse"];
export type CategoryBudgetConfig = components["schemas"]["CategoryBudgetConfigResponse"];
export type BudgetConfigList = components["schemas"]["BudgetConfigListResponse"];
export type GlobalBudgetStatus = components["schemas"]["GlobalBudgetStatusResponse"];
export type CategoryBudgetStatus = components["schemas"]["CategoryBudgetStatusResponse"];
export type MonthlyBudgetStatus = components["schemas"]["MonthlyBudgetStatusResponse"];
export type BudgetAlertStatus = GlobalBudgetStatus["estado"];

export interface BudgetStatusParams {
  year?: number;
  month?: number;
}

export async function fetchBudgets(): Promise<BudgetConfigList> {
  const { data, error, response } = await apiClient.GET("/api/v1/budgets");
  if (error || !data) {
    throw buildApiError(error, response);
  }
  return data;
}

export async function upsertGlobalBudget(payload: BudgetUpsert): Promise<BudgetConfig> {
  const { data, error, response } = await apiClient.PUT("/api/v1/budgets/global", {
    body: payload,
  });
  if (error || !data) {
    throw buildApiError(error, response);
  }
  return data;
}

export async function deleteGlobalBudget(): Promise<void> {
  const { error, response } = await apiClient.DELETE("/api/v1/budgets/global");
  if (error || !response.ok) {
    throw buildApiError(error, response);
  }
}

export async function upsertCategoryBudget(
  categoriaId: number,
  payload: BudgetUpsert,
): Promise<CategoryBudgetConfig> {
  const { data, error, response } = await apiClient.PUT("/api/v1/budgets/categories/{categoria_id}", {
    params: { path: { categoria_id: categoriaId } },
    body: payload,
  });
  if (error || !data) {
    throw buildApiError(error, response);
  }
  return data;
}

export async function deleteCategoryBudget(categoriaId: number): Promise<void> {
  const { error, response } = await apiClient.DELETE("/api/v1/budgets/categories/{categoria_id}", {
    params: { path: { categoria_id: categoriaId } },
  });
  if (error || !response.ok) {
    throw buildApiError(error, response);
  }
}

export async function fetchBudgetStatus(
  params: BudgetStatusParams = {},
): Promise<MonthlyBudgetStatus> {
  const { data, error, response } = await apiClient.GET("/api/v1/budgets/status", {
    params: {
      query: {
        ...(params.year !== undefined ? { year: params.year } : {}),
        ...(params.month !== undefined ? { month: params.month } : {}),
      },
    },
  });
  if (error || !data) {
    throw buildApiError(error, response);
  }
  return data;
}
