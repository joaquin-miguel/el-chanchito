import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { analyticsKeys } from "@/features/analytics";
import { budgetKeys } from "@/features/budgets/queries";
import { paymentMethodKeys } from "@/features/payment-methods";
import {
  createFixedExpense,
  createFixedExpenseVersion,
  deleteFixedExpense,
  fetchFixedExpensesHistory,
  fetchMonthlyFixedExpenses,
  updateFixedExpense,
  type FixedExpenseCreate,
  type FixedExpensesHistoryParams,
  type FixedExpenseUpdate,
  type FixedExpenseVersionCreate,
  type MonthlyFixedExpensesParams,
} from "@/features/fixed-expenses/api";

export const fixedExpenseKeys = {
  all: ["fixed-expenses"] as const,
  monthly: (params: MonthlyFixedExpensesParams) =>
    [...fixedExpenseKeys.all, "monthly", params] as const,
  history: (params: FixedExpensesHistoryParams) =>
    [...fixedExpenseKeys.all, "history", params] as const,
};

export function useMonthlyFixedExpensesQuery(params: MonthlyFixedExpensesParams) {
  return useQuery({
    queryKey: fixedExpenseKeys.monthly(params),
    queryFn: () => fetchMonthlyFixedExpenses(params),
  });
}

export function useFixedExpensesHistoryQuery(
  params: FixedExpensesHistoryParams = {},
  options: { enabled?: boolean } = {},
) {
  return useQuery({
    queryKey: fixedExpenseKeys.history(params),
    queryFn: () => fetchFixedExpensesHistory(params),
    enabled: options.enabled ?? true,
  });
}

export function useCreateFixedExpenseMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: FixedExpenseCreate) => createFixedExpense(payload),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: fixedExpenseKeys.all }),
        queryClient.invalidateQueries({ queryKey: analyticsKeys.all }),
        queryClient.invalidateQueries({ queryKey: budgetKeys.all }),
        queryClient.invalidateQueries({ queryKey: paymentMethodKeys.all }),
      ]);
      toast.success("Gasto fijo guardado");
    },
  });
}

export function useCreateFixedExpenseVersionMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: FixedExpenseVersionCreate }) =>
      createFixedExpenseVersion(id, payload),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: fixedExpenseKeys.all }),
        queryClient.invalidateQueries({ queryKey: analyticsKeys.all }),
        queryClient.invalidateQueries({ queryKey: budgetKeys.all }),
        queryClient.invalidateQueries({ queryKey: paymentMethodKeys.all }),
      ]);
      toast.success("Monto actualizado con nueva vigencia");
    },
  });
}

export function useUpdateFixedExpenseMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: FixedExpenseUpdate }) =>
      updateFixedExpense(id, payload),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: fixedExpenseKeys.all }),
        queryClient.invalidateQueries({ queryKey: analyticsKeys.all }),
        queryClient.invalidateQueries({ queryKey: budgetKeys.all }),
        queryClient.invalidateQueries({ queryKey: paymentMethodKeys.all }),
      ]);
      toast.success("Gasto fijo actualizado");
    },
  });
}

export function useDeleteFixedExpenseMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => deleteFixedExpense(id),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: fixedExpenseKeys.all }),
        queryClient.invalidateQueries({ queryKey: analyticsKeys.all }),
        queryClient.invalidateQueries({ queryKey: budgetKeys.all }),
        queryClient.invalidateQueries({ queryKey: paymentMethodKeys.all }),
      ]);
      toast.success("Versión de gasto fijo eliminada");
    },
  });
}
