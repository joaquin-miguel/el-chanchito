import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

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
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: budgetKeys.all });
      toast.success("Tope mensual guardado");
    },
  });
}

export function useDeleteGlobalBudgetMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => deleteGlobalBudget(),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: budgetKeys.all });
      toast.success("Tope mensual eliminado");
    },
  });
}

export function useUpsertCategoryBudgetMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ categoriaId, payload }: { categoriaId: number; payload: BudgetUpsert }) =>
      upsertCategoryBudget(categoriaId, payload),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: budgetKeys.all });
      toast.success("Presupuesto de categoría guardado");
    },
  });
}

export function useDeleteCategoryBudgetMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (categoriaId: number) => deleteCategoryBudget(categoriaId),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: budgetKeys.all });
      toast.success("Presupuesto de categoría eliminado");
    },
  });
}
