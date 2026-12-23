import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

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
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: categoryKeys.all });
      toast.success("Categoría creada");
    },
  });
}

export function useUpdateCategoryMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: CategoryUpdate }) =>
      updateCategory(id, payload),
    onSuccess: async (_updated, variables) => {
      // Refresh analytics charts and budget labels so renamed/deactivated categories reflect immediately.
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: categoryKeys.all }),
        queryClient.invalidateQueries({ queryKey: analyticsKeys.all }),
        queryClient.invalidateQueries({ queryKey: budgetKeys.all }),
      ]);
      if (variables.payload.activa === false) {
        toast.success("Categoría desactivada");
      } else if (variables.payload.activa === true) {
        toast.success("Categoría reactivada");
      } else {
        toast.success("Categoría actualizada");
      }
    },
  });
}
