import { apiClient } from "@/shared/api/client";
import { buildApiError } from "@/shared/api/errors";
import type { components } from "@/shared/api/schema";

export type UserSettings = components["schemas"]["SettingsResponse"];
export type UserSettingsUpdate = components["schemas"]["SettingsUpdateRequest"];
export type ReferenceDollar = UserSettings["dolar_referencia"];

export async function fetchSettings(): Promise<UserSettings> {
  const { data, error, response } = await apiClient.GET("/api/v1/settings");
  if (error || !data) {
    throw buildApiError(error, response);
  }
  return data;
}

export async function updateSettings(payload: UserSettingsUpdate): Promise<UserSettings> {
  const { data, error, response } = await apiClient.PATCH("/api/v1/settings", {
    body: payload,
  });
  if (error || !data) {
    throw buildApiError(error, response);
  }
  return data;
}
