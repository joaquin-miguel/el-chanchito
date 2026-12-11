import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  createInvestment,
  deleteInvestment,
  fetchInvestments,
  updateInvestment,
  type InvestmentCreate,
  type InvestmentsListParams,
  type InvestmentUpdate,
} from "@/features/investments/api";

export const investmentKeys = {
  all: ["investments"] as const,
  list: (params: InvestmentsListParams) => [...investmentKeys.all, "list", params] as const,
};

export function useInvestmentsQuery(params: InvestmentsListParams) {
  return useQuery({
    queryKey: investmentKeys.list(params),
    queryFn: () => fetchInvestments(params),
  });
}

export function useCreateInvestmentMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: InvestmentCreate) => createInvestment(payload),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: investmentKeys.all }),
  });
}

export function useUpdateInvestmentMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, payload }: { id: number; payload: InvestmentUpdate }) =>
      updateInvestment(id, payload),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: investmentKeys.all }),
  });
}

export function useDeleteInvestmentMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => deleteInvestment(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: investmentKeys.all }),
  });
}
