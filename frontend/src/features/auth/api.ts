import { apiClient } from "@/shared/api/client";
import { buildApiError } from "@/shared/api/errors";
import type { components } from "@/shared/api/schema";
import { runSingleFlightRefresh } from "@/features/auth/auth-store";

export type LoginCredentials = components["schemas"]["LoginRequest"];
export type AccessTokenPayload = components["schemas"]["AccessTokenResponse"];
export type OwnerProfile = components["schemas"]["OwnerProfileResponse"];
export type DemoLoginHint = components["schemas"]["DemoLoginHintResponse"];

export async function fetchDemoLoginHint(): Promise<DemoLoginHint> {
  try {
    const { data, error } = await apiClient.GET("/api/v1/auth/demo-hint");
    if (error || !data) {
      return { enabled: false };
    }
    return data;
  } catch {
    return { enabled: false };
  }
}

export async function loginOwner(credentials: LoginCredentials): Promise<AccessTokenPayload> {
  const { data, error, response } = await apiClient.POST("/api/v1/auth/login", {
    body: credentials,
  });

  if (error || !data) {
    throw buildApiError(error, response);
  }

  return data;
}

/**
 * Rotate the HttpOnly refresh cookie and return a fresh in-memory Access JWT,
 * or `null` when no valid refresh session exists.
 */
export function refreshOwnerSession(): Promise<string | null> {
  return runSingleFlightRefresh(async () => {
    const { data, error } = await apiClient.POST("/api/v1/auth/refresh");
    if (error || !data) {
      return null;
    }
    return data.access_token;
  });
}

export async function logoutOwner(): Promise<void> {
  const { error, response } = await apiClient.POST("/api/v1/auth/logout");
  if (error) {
    throw buildApiError(error, response);
  }
}

export async function fetchOwnerProfile(): Promise<OwnerProfile> {
  const { data, error, response } = await apiClient.GET("/api/v1/auth/me");
  if (error || !data) {
    throw buildApiError(error, response);
  }
  return data;
}
