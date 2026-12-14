import { useQuery } from "@tanstack/react-query";

import {
  fetchAnalyticsCategories,
  fetchAnalyticsCommittedInstallments,
  fetchAnalyticsEvolution,
  fetchAnalyticsSummary,
  type CategoryBreakdownParams,
  type CommittedInstallmentsParams,
  type EvolutionParams,
  type MonthFilterParams,
} from "@/features/analytics/api";

export const analyticsKeys = {
  all: ["analytics"] as const,
  summary: (params: MonthFilterParams) => [...analyticsKeys.all, "summary", params] as const,
  evolution: (params: EvolutionParams) => [...analyticsKeys.all, "evolution", params] as const,
  categories: (params: CategoryBreakdownParams) =>
    [...analyticsKeys.all, "categories", params] as const,
  committedInstallments: (params: CommittedInstallmentsParams) =>
    [...analyticsKeys.all, "committed-installments", params] as const,
};

export function useAnalyticsSummaryQuery(params: MonthFilterParams) {
  return useQuery({
    queryKey: analyticsKeys.summary(params),
    queryFn: () => fetchAnalyticsSummary(params),
  });
}

export function useAnalyticsEvolutionQuery(params: EvolutionParams) {
  return useQuery({
    queryKey: analyticsKeys.evolution(params),
    queryFn: () => fetchAnalyticsEvolution(params),
  });
}

export function useAnalyticsCategoriesQuery(params: CategoryBreakdownParams) {
  return useQuery({
    queryKey: analyticsKeys.categories(params),
    queryFn: () => fetchAnalyticsCategories(params),
  });
}

export function useAnalyticsCommittedInstallmentsQuery(params: CommittedInstallmentsParams) {
  return useQuery({
    queryKey: analyticsKeys.committedInstallments(params),
    queryFn: () => fetchAnalyticsCommittedInstallments(params),
  });
}
