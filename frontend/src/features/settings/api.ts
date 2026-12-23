import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { analyticsKeys } from "@/features/analytics";
import { budgetKeys } from "@/features/budgets/queries";
import { paymentMethodKeys } from "@/features/payment-methods";
import { rateKeys } from "@/features/rates";
import { apiClient } from "@/shared/api/client";
import { buildApiError } from "@/shared/api/errors";
import type { components } from "@/shared/api/schema";

export type UserSettings = components["schemas"]["SettingsResponse"];
export type ReferenceDollar = UserSettings["dolar_referencia"];

export interface BudgetRules {
  regla_ahorro_pct: number;
  regla_fijos_pct: number;
  regla_variables_pct: number;
}

export interface SettingsUpdatePayload {
  dolar_referencia?: ReferenceDollar;
  regla_ahorro_pct?: number;
  regla_fijos_pct?: number;
  regla_variables_pct?: number;
}

export const DEFAULT_BUDGET_RULES: Readonly<BudgetRules> = {
  regla_ahorro_pct: 20,
  regla_fijos_pct: 40,
  regla_variables_pct: 40,
};

const SETTINGS_KEY = ["settings"] as const;

async function fetchSettings(): Promise<UserSettings> {
  const { data, error, response } = await apiClient.GET("/api/v1/settings");
  if (error || !data) throw buildApiError(error, response);
  return data;
}

async function updateSettings(payload: SettingsUpdatePayload): Promise<UserSettings> {
  const { data, error, response } = await apiClient.PATCH("/api/v1/settings", {
    body: payload,
  });
  if (error || !data) throw buildApiError(error, response);
  return data;
}

export function useSettingsQuery() {
  return useQuery({ queryKey: SETTINGS_KEY, queryFn: fetchSettings });
}

export function useUpdateSettingsMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: updateSettings,
    onSuccess: async (updated, variables) => {
      queryClient.setQueryData(SETTINGS_KEY, updated);
      const hasDollar = variables.dolar_referencia !== undefined;
      const hasRules =
        variables.regla_ahorro_pct !== undefined ||
        variables.regla_fijos_pct !== undefined ||
        variables.regla_variables_pct !== undefined;

      if (hasDollar) {
        await Promise.all([
          queryClient.invalidateQueries({ queryKey: rateKeys.all }),
          queryClient.invalidateQueries({ queryKey: analyticsKeys.all }),
          queryClient.invalidateQueries({ queryKey: budgetKeys.all }),
          queryClient.invalidateQueries({ queryKey: paymentMethodKeys.all }),
        ]);
      }

      if (hasDollar && !hasRules) {
        toast.success("Dólar de referencia actualizado");
      } else if (hasRules && !hasDollar) {
        toast.success("Reglas de alerta guardadas");
      } else {
        toast.success("Preferencias guardadas");
      }
    },
  });
}
