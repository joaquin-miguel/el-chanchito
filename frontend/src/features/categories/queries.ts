import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { analyticsKeys } from "@/features/analytics";
import { budgetKeys } from "@/features/budgets/queries";
import {
  createCategory,
  fetchCategories,
  updateCategory,
  type CategoryCreate,
  type CategoryUpdate,
} from "@/features/categories/api";

const CATEGORIES_STALE_TIME_MS = 5 * 60_000;

export const categoryKeys = {
  all: ["categories"] as const,
};

export function useCategoriesQuery() {
  return useQuery({
    queryKey: categoryKeys.all,
    queryFn: fetchCategories,
    staleTime: CATEGORIES_STALE_TIME_MS,
  });
}

export function useCreateCategoryMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: CategoryCreate) => createCategory(payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: categoryKeys.all });
    },
  });
}

export function useUpdateCategoryMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: CategoryUpdate }) =>
      updateCategory(id, payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: categoryKeys.all });
      // Refresh analytics charts and budget labels so renamed/deactivated categories reflect immediately.
      void queryClient.invalidateQueries({ queryKey: analyticsKeys.all });
      void queryClient.invalidateQueries({ queryKey: budgetKeys.all });
    },
  });
}
