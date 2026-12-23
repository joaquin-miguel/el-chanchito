import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import {
  createPaymentMethod,
  fetchPaymentMethods,
  fetchPaymentMethodsProjection,
  fetchPaymentMethodsSummary,
  updatePaymentMethod,
  type PaymentMethodCreate,
  type PaymentMethodsProjectionParams,
  type PaymentMethodsSummaryParams,
  type PaymentMethodUpdate,
} from "@/features/payment-methods/api";

const PAYMENT_METHODS_STALE_TIME_MS = 5 * 60_000;

export const paymentMethodKeys = {
  all: ["payment-methods"] as const,
  list: () => [...paymentMethodKeys.all, "list"] as const,
  summary: (params: PaymentMethodsSummaryParams) =>
    [...paymentMethodKeys.all, "summary", params] as const,
  projection: (params: PaymentMethodsProjectionParams) =>
    [...paymentMethodKeys.all, "projection", params] as const,
};

export function usePaymentMethodsQuery(options: { enabled?: boolean } = {}) {
  return useQuery({
    queryKey: paymentMethodKeys.list(),
    queryFn: fetchPaymentMethods,
    staleTime: PAYMENT_METHODS_STALE_TIME_MS,
    enabled: options.enabled ?? true,
  });
}

export function usePaymentMethodsSummaryQuery(params: PaymentMethodsSummaryParams) {
  return useQuery({
    queryKey: paymentMethodKeys.summary(params),
    queryFn: () => fetchPaymentMethodsSummary(params),
  });
}

export function usePaymentMethodsProjectionQuery(params: PaymentMethodsProjectionParams) {
  return useQuery({
    queryKey: paymentMethodKeys.projection(params),
    queryFn: () => fetchPaymentMethodsProjection(params),
  });
}

export function useCreatePaymentMethodMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: PaymentMethodCreate) => createPaymentMethod(payload),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: paymentMethodKeys.all });
      toast.success("Medio de pago creado");
    },
  });
}

export function useUpdatePaymentMethodMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: PaymentMethodUpdate }) =>
      updatePaymentMethod(id, payload),
    onSuccess: async (_updated, variables) => {
      await queryClient.invalidateQueries({ queryKey: paymentMethodKeys.all });
      if (variables.payload.activo === false) {
        toast.success("Medio de pago desactivado");
      } else if (variables.payload.activo === true) {
        toast.success("Medio de pago reactivado");
      } else {
        toast.success("Medio de pago actualizado");
      }
    },
  });
}
