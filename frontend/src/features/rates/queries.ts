import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  fetchCurrentRate,
  fetchRatesOverview,
  type DollarRateType,
} from "@/features/rates/api";

export const rateKeys = {
  all: ["rates"] as const,
  overview: () => [...rateKeys.all, "overview"] as const,
  current: (tipo?: DollarRateType) => [...rateKeys.all, "current", tipo ?? "reference"] as const,
};

export function useRatesOverviewQuery() {
  return useQuery({
    queryKey: rateKeys.overview(),
    queryFn: () => fetchRatesOverview(false),
    retry: false,
  });
}

export function useCurrentRateQuery(
  tipo?: DollarRateType,
  options: { enabled?: boolean } = {},
) {
  return useQuery({
    queryKey: rateKeys.current(tipo),
    queryFn: () => fetchCurrentRate(tipo, false),
    enabled: options.enabled ?? true,
    retry: false,
  });
}

export function useRefreshRatesMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () => fetchRatesOverview(true),
    onSuccess: (overview) => {
      queryClient.setQueryData(rateKeys.overview(), overview);
      return queryClient.invalidateQueries({ queryKey: [...rateKeys.all, "current"] });
    },
  });
}
