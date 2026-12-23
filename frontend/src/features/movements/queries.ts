import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { analyticsKeys } from "@/features/analytics";
import { budgetKeys } from "@/features/budgets/queries";
import { paymentMethodKeys } from "@/features/payment-methods";
import {
  createExpense,
  createIncome,
  deleteExpense,
  deleteIncome,
  fetchExpenses,
  fetchIncomes,
  updateExpense,
  updateIncome,
  type ExpenseListParams,
  type IncomeCreate,
  type IncomeListParams,
  type IncomeUpdate,
  type VariableExpenseCreate,
  type VariableExpenseUpdate,
} from "@/features/movements/api";

export const movementKeys = {
  all: ["movements"] as const,
  expenses: () => [...movementKeys.all, "expenses"] as const,
  expenseList: (params: ExpenseListParams) => [...movementKeys.expenses(), params] as const,
  incomes: () => [...movementKeys.all, "incomes"] as const,
  incomeList: (params: IncomeListParams) => [...movementKeys.incomes(), params] as const,
};

export function useExpensesQuery(params: ExpenseListParams) {
  return useQuery({
    queryKey: movementKeys.expenseList(params),
    queryFn: () => fetchExpenses(params),
  });
}

export function useCreateExpenseMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: VariableExpenseCreate) => createExpense(payload),
    onSuccess: async () => {
      // Invalidate all monthly expense views, live analytics, and budget progress immediately.
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: movementKeys.expenses() }),
        queryClient.invalidateQueries({ queryKey: analyticsKeys.all }),
        queryClient.invalidateQueries({ queryKey: budgetKeys.all }),
        queryClient.invalidateQueries({ queryKey: paymentMethodKeys.all }),
      ]);
      toast.success("Gasto guardado");
    },
  });
}

export function useUpdateExpenseMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: VariableExpenseUpdate }) =>
      updateExpense(id, payload),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: movementKeys.expenses() }),
        queryClient.invalidateQueries({ queryKey: analyticsKeys.all }),
        queryClient.invalidateQueries({ queryKey: budgetKeys.all }),
        queryClient.invalidateQueries({ queryKey: paymentMethodKeys.all }),
      ]);
      toast.success("Gasto actualizado");
    },
  });
}

export function useDeleteExpenseMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => deleteExpense(id),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: movementKeys.expenses() }),
        queryClient.invalidateQueries({ queryKey: analyticsKeys.all }),
        queryClient.invalidateQueries({ queryKey: budgetKeys.all }),
        queryClient.invalidateQueries({ queryKey: paymentMethodKeys.all }),
      ]);
      toast.success("Gasto eliminado");
    },
  });
}

export function useIncomesQuery(params: IncomeListParams) {
  return useQuery({
    queryKey: movementKeys.incomeList(params),
    queryFn: () => fetchIncomes(params),
  });
}

export function useCreateIncomeMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: IncomeCreate) => createIncome(payload),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: movementKeys.incomes() }),
        queryClient.invalidateQueries({ queryKey: analyticsKeys.all }),
      ]);
      toast.success("Ingreso guardado");
    },
  });
}

export function useUpdateIncomeMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: IncomeUpdate }) =>
      updateIncome(id, payload),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: movementKeys.incomes() }),
        queryClient.invalidateQueries({ queryKey: analyticsKeys.all }),
      ]);
      toast.success("Ingreso actualizado");
    },
  });
}

export function useDeleteIncomeMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => deleteIncome(id),
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: movementKeys.incomes() }),
        queryClient.invalidateQueries({ queryKey: analyticsKeys.all }),
      ]);
      toast.success("Ingreso eliminado");
    },
  });
}
