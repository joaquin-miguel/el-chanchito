import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { analyticsKeys } from "@/features/analytics";
import { rateKeys } from "@/features/rates";
import { apiClient } from "@/shared/api/client";
import { buildApiError } from "@/shared/api/errors";
import type { components } from "@/shared/api/schema";

export type UserSettings = components["schemas"]["SettingsResponse"];
export type ReferenceDollar = UserSettings["dolar_referencia"];

const SETTINGS_KEY = ["settings"] as const;

async function fetchSettings(): Promise<UserSettings> {
  const { data, error, response } = await apiClient.GET("/api/v1/settings");
  if (error || !data) throw buildApiError(error, response);
  return data;
}

async function updateSettings(dolar_referencia: ReferenceDollar): Promise<UserSettings> {
  const { data, error, response } = await apiClient.PATCH("/api/v1/settings", {
    body: { dolar_referencia },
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
    onSuccess: (updated) => {
      queryClient.setQueryData(SETTINGS_KEY, updated);
      return Promise.all([
        queryClient.invalidateQueries({ queryKey: rateKeys.all }),
        queryClient.invalidateQueries({ queryKey: analyticsKeys.all }),
      ]);
    },
  });
}
