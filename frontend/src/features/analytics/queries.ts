import { useQuery } from "@tanstack/react-query";

import {
  fetchAnalyticsCategories,
  fetchAnalyticsEvolution,
  fetchAnalyticsSummary,
  type CategoryBreakdownParams,
  type EvolutionParams,
  type SummaryParams,
} from "@/features/analytics/api";

export const analyticsKeys = {
  all: ["analytics"] as const,
  summary: (params: SummaryParams) => [...analyticsKeys.all, "summary", params] as const,
  evolution: (params: EvolutionParams) => [...analyticsKeys.all, "evolution", params] as const,
  categories: (params: CategoryBreakdownParams) =>
    [...analyticsKeys.all, "categories", params] as const,
};

export function useAnalyticsSummaryQuery(
  params: SummaryParams,
  options: { enabled?: boolean } = {},
) {
  return useQuery({
    queryKey: analyticsKeys.summary(params),
    queryFn: () => fetchAnalyticsSummary(params),
    enabled: options.enabled ?? true,
  });
}

export function useAnalyticsEvolutionQuery(
  params: EvolutionParams,
  options: { enabled?: boolean } = {},
) {
  return useQuery({
    queryKey: analyticsKeys.evolution(params),
    queryFn: () => fetchAnalyticsEvolution(params),
    enabled: options.enabled ?? true,
  });
}

export function useAnalyticsCategoriesQuery(
  params: CategoryBreakdownParams,
  options: { enabled?: boolean } = {},
) {
  return useQuery({
    queryKey: analyticsKeys.categories(params),
    queryFn: () => fetchAnalyticsCategories(params),
    enabled: options.enabled ?? true,
  });
}
