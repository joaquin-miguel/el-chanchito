import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { analyticsKeys } from "@/features/analytics";
import { budgetKeys } from "@/features/budgets/queries";
import { paymentMethodKeys } from "@/features/payment-methods";
import {
  createInstallment,
  deleteInstallment,
  fetchFutureCalendar,
  fetchInstallmentDetail,
  fetchInstallments,
  updateInstallment,
  type FutureCalendarParams,
  type InstallmentCreate,
  type InstallmentDetailParams,
  type InstallmentsListParams,
  type InstallmentUpdate,
} from "@/features/installments/api";

export const installmentKeys = {
  all: ["installments"] as const,
  list: (params: InstallmentsListParams) => [...installmentKeys.all, "list", params] as const,
  detail: (params: InstallmentDetailParams) => [...installmentKeys.all, "detail", params] as const,
  calendar: (params: FutureCalendarParams) => [...installmentKeys.all, "calendar", params] as const,
};

export function useInstallmentsQuery(
  params: InstallmentsListParams,
  options: { enabled?: boolean } = {},
) {
  return useQuery({
    queryKey: installmentKeys.list(params),
    queryFn: () => fetchInstallments(params),
    enabled: options.enabled ?? true,
  });
}

export function useInstallmentDetailQuery(
  params: InstallmentDetailParams | null,
  options: { enabled?: boolean } = {},
) {
  return useQuery({
    queryKey: params ? installmentKeys.detail(params) : [...installmentKeys.all, "detail", "idle"],
    queryFn: () => {
      if (!params) {
        throw new Error("Installment detail params are required.");
      }
      return fetchInstallmentDetail(params);
    },
    enabled: (options.enabled ?? true) && params !== null,
  });
}

export function useFutureCalendarQuery(
  params: FutureCalendarParams,
  options: { enabled?: boolean } = {},
) {
  return useQuery({
    queryKey: installmentKeys.calendar(params),
    queryFn: () => fetchFutureCalendar(params),
    enabled: options.enabled ?? true,
  });
}

export function useCreateInstallmentMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: InstallmentCreate) => createInstallment(payload),
    onSuccess: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: installmentKeys.all }),
        queryClient.invalidateQueries({ queryKey: analyticsKeys.all }),
        queryClient.invalidateQueries({ queryKey: budgetKeys.all }),
        queryClient.invalidateQueries({ queryKey: paymentMethodKeys.all }),
      ]),
  });
}

export function useUpdateInstallmentMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: InstallmentUpdate }) =>
      updateInstallment(id, payload),
    onSuccess: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: installmentKeys.all }),
        queryClient.invalidateQueries({ queryKey: analyticsKeys.all }),
        queryClient.invalidateQueries({ queryKey: budgetKeys.all }),
        queryClient.invalidateQueries({ queryKey: paymentMethodKeys.all }),
      ]),
  });
}

export function useDeleteInstallmentMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => deleteInstallment(id),
    onSuccess: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: installmentKeys.all }),
        queryClient.invalidateQueries({ queryKey: analyticsKeys.all }),
        queryClient.invalidateQueries({ queryKey: budgetKeys.all }),
        queryClient.invalidateQueries({ queryKey: paymentMethodKeys.all }),
      ]),
  });
}
