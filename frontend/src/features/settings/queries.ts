import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { rateKeys } from "@/features/rates";
import {
  fetchSettings,
  updateSettings,
  type UserSettingsUpdate,
} from "@/features/settings/api";

export const settingsKeys = {
  all: ["settings"] as const,
};

export function useSettingsQuery() {
  return useQuery({
    queryKey: settingsKeys.all,
    queryFn: fetchSettings,
  });
}

export function useUpdateSettingsMutation() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: UserSettingsUpdate) => updateSettings(payload),
    onSuccess: (updated) => {
      queryClient.setQueryData(settingsKeys.all, updated);
      return queryClient.invalidateQueries({ queryKey: rateKeys.all });
    },
  });
}
