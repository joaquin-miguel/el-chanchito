import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  createPaymentMethod,
  fetchPaymentMethods,
  updatePaymentMethod,
  type PaymentMethodCreate,
  type PaymentMethodUpdate,
} from "@/features/payment-methods/api";

const PAYMENT_METHODS_STALE_TIME_MS = 5 * 60_000;

export const paymentMethodKeys = {
  all: ["payment-methods"] as const,
  list: () => [...paymentMethodKeys.all, "list"] as const,
};

export function usePaymentMethodsQuery() {
  return useQuery({
    queryKey: paymentMethodKeys.list(),
    queryFn: fetchPaymentMethods,
    staleTime: PAYMENT_METHODS_STALE_TIME_MS,
  });
}

export function useCreatePaymentMethodMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: PaymentMethodCreate) => createPaymentMethod(payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: paymentMethodKeys.all });
    },
  });
}

export function useUpdatePaymentMethodMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: PaymentMethodUpdate }) =>
      updatePaymentMethod(id, payload),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: paymentMethodKeys.all });
    },
  });
}
