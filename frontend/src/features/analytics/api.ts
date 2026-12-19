import { apiClient } from "@/shared/api/client";
import { buildApiError } from "@/shared/api/errors";
import type { components } from "@/shared/api/schema";

export type MonthlySummary = components["schemas"]["MonthlySummaryResponse"];
export type MonthlyEvolution = components["schemas"]["MonthlyEvolutionResponse"];
export type MonthlyEvolutionPoint = components["schemas"]["MonthlyEvolutionPointResponse"];
export type CategoryBreakdown = components["schemas"]["CategoryBreakdownResponse"];
export type CategoryExpenseItem = components["schemas"]["CategoryExpenseItemResponse"];

export interface MonthFilterParams {
  year?: number;
  month?: number;
}

export interface SummaryParams extends MonthFilterParams {
  categoriaId?: number;
}

export interface EvolutionParams extends MonthFilterParams {
  months: number;
  categoriaId?: number;
}

export interface CategoryBreakdownParams {
  year?: number;
  month?: number;
}

export async function fetchAnalyticsSummary(
  params: SummaryParams = {},
): Promise<MonthlySummary> {
  const { data, error, response } = await apiClient.GET("/api/v1/analytics/summary", {
    params: {
      query: {
        ...(params.year !== undefined ? { year: params.year } : {}),
        ...(params.month !== undefined ? { month: params.month } : {}),
        ...(params.categoriaId !== undefined ? { categoria_id: params.categoriaId } : {}),
      },
    },
  });

  if (error || !data) {
    throw buildApiError(error, response);
  }
  return data;
}

export async function fetchAnalyticsEvolution(params: EvolutionParams): Promise<MonthlyEvolution> {
  const { data, error, response } = await apiClient.GET("/api/v1/analytics/evolution", {
    params: {
      query: {
        months: params.months,
        ...(params.year !== undefined ? { year: params.year } : {}),
        ...(params.month !== undefined ? { month: params.month } : {}),
        ...(params.categoriaId !== undefined ? { categoria_id: params.categoriaId } : {}),
      },
    },
  });

  if (error || !data) {
    throw buildApiError(error, response);
  }
  return data;
}

export async function fetchAnalyticsCategories(
  params: CategoryBreakdownParams = {},
): Promise<CategoryBreakdown> {
  const { data, error, response } = await apiClient.GET("/api/v1/analytics/categories", {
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
