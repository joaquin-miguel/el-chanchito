import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  deleteCategoryBudget,
  deleteGlobalBudget,
  fetchBudgets,
  fetchBudgetStatus,
  upsertCategoryBudget,
  upsertGlobalBudget,
  type BudgetStatusParams,
  type BudgetUpsert,
} from "@/features/budgets/api";

export const budgetKeys = {
  all: ["budgets"] as const,
  config: () => [...budgetKeys.all, "config"] as const,
  status: (params: BudgetStatusParams = {}) => [...budgetKeys.all, "status", params] as const,
};

export function useBudgetsQuery() {
  return useQuery({
    queryKey: budgetKeys.config(),
    queryFn: fetchBudgets,
  });
}

export function useBudgetStatusQuery(
  params: BudgetStatusParams = {},
  options: { enabled?: boolean } = {},
) {
  return useQuery({
    queryKey: budgetKeys.status(params),
    queryFn: () => fetchBudgetStatus(params),
    enabled: options.enabled ?? true,
  });
}

export function useUpsertGlobalBudgetMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: BudgetUpsert) => upsertGlobalBudget(payload),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: budgetKeys.all }),
  });
}

export function useDeleteGlobalBudgetMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => deleteGlobalBudget(),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: budgetKeys.all }),
  });
}

export function useUpsertCategoryBudgetMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ categoriaId, payload }: { categoriaId: number; payload: BudgetUpsert }) =>
      upsertCategoryBudget(categoriaId, payload),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: budgetKeys.all }),
  });
}

export function useDeleteCategoryBudgetMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (categoriaId: number) => deleteCategoryBudget(categoriaId),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: budgetKeys.all }),
  });
}
