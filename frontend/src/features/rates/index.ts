// Intentionally omits `RatesOverviewCard` (used only inside lazy `SettingsPage`) so
// eager routes do not pull the rates management UI into the initial chunk.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { analyticsKeys } from "@/features/analytics";
import { budgetKeys } from "@/features/budgets/queries";
import { paymentMethodKeys } from "@/features/payment-methods";
import { apiClient } from "@/shared/api/client";
import { buildApiError } from "@/shared/api/errors";
import type { components } from "@/shared/api/schema";

export type RateQuote = components["schemas"]["RateQuoteResponse"];
export type RatesOverview = components["schemas"]["RatesOverviewResponse"];
export type DollarRateType = RateQuote["tipo"];

export const DOLLAR_RATE_LABELS: Record<DollarRateType, string> = {
  mep: "Dólar MEP",
  oficial: "Dólar Oficial",
};

export const RATE_SOURCE_LABELS: Record<RateQuote["source"], string> = {
  dolarapi: "En vivo (DolarAPI)",
  cache: "Caché (5 min)",
  db_fallback: "Último snapshot guardado",
};

export const rateKeys = {
  all: ["rates"] as const,
  overview: () => [...rateKeys.all, "overview"] as const,
  current: (tipo?: DollarRateType) => [...rateKeys.all, "current", tipo ?? "reference"] as const,
};

async function fetchRatesOverview(refresh = false): Promise<RatesOverview> {
  const { data, error, response } = await apiClient.GET("/api/v1/rates", {
    params: { query: { refresh } },
  });
  if (error || !data) throw buildApiError(error, response);
  return data;
}

async function fetchCurrentRate(tipo?: DollarRateType): Promise<RateQuote> {
  const { data, error, response } = await apiClient.GET("/api/v1/rates/current", {
    params: { query: { ...(tipo !== undefined ? { tipo } : {}) } },
  });
  if (error || !data) throw buildApiError(error, response);
  return data;
}

export function useRatesOverviewQuery() {
  return useQuery({ queryKey: rateKeys.overview(), queryFn: () => fetchRatesOverview(false), retry: false });
}

export function useCurrentRateQuery(tipo?: DollarRateType) {
  return useQuery({ queryKey: rateKeys.current(tipo), queryFn: () => fetchCurrentRate(tipo), retry: false });
}

export function useRefreshRatesMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => fetchRatesOverview(true),
    onSuccess: async (overview) => {
      queryClient.setQueryData(rateKeys.overview(), overview);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: [...rateKeys.all, "current"] }),
        queryClient.invalidateQueries({ queryKey: analyticsKeys.all }),
        queryClient.invalidateQueries({ queryKey: budgetKeys.all }),
        queryClient.invalidateQueries({ queryKey: paymentMethodKeys.all }),
      ]);
      toast.success("Cotizaciones actualizadas");
    },
  });
}
