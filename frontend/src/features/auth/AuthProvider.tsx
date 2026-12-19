import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import { useQueryClient } from "@tanstack/react-query";

import {
  fetchOwnerProfile,
  loginOwner,
  logoutOwner,
  refreshOwnerSession,
  type LoginCredentials,
  type OwnerProfile,
} from "@/features/auth/api";
import { AuthContext, type AuthStatus } from "@/features/auth/auth-context";
import {
  clearAccessToken,
  getAccessToken,
  setAccessToken,
} from "@/features/auth/auth-store";
import { DEMO_HINT_QUERY_KEY } from "@/features/auth/useDemoHint";
import { configureApiAuthHandlers } from "@/shared/api/client";

interface AuthProviderProps {
  children: ReactNode;
}

export function AuthProvider({ children }: AuthProviderProps) {
  const queryClient = useQueryClient();
  const [status, setStatus] = useState<AuthStatus>("loading");
  const [user, setUser] = useState<OwnerProfile | null>(null);

  const clearLocalSession = useCallback(() => {
    clearAccessToken();
    // Wipe all private financial caches on logout while preserving immutable public instance mode.
    const cachedDemoHint = queryClient.getQueryData(DEMO_HINT_QUERY_KEY);
    queryClient.clear();
    if (cachedDemoHint !== undefined) {
      queryClient.setQueryData(DEMO_HINT_QUERY_KEY, cachedDemoHint);
    }
    setUser(null);
    setStatus("unauthenticated");
  }, [queryClient]);

  useEffect(() => {
    // Wire shared API client auth hooks before any protected child route can mount.
    configureApiAuthHandlers({
      getAccessToken,
      refreshAccessToken: refreshOwnerSession,
      onUnauthorized: clearLocalSession,
    });
  }, [clearLocalSession]);

  useEffect(() => {
    let isCancelled = false;

    async function bootstrapSession(): Promise<void> {
      try {
        // Reuse an already-populated in-memory token (e.g. React StrictMode double mount)
        // before requesting a refresh cookie rotation.
        let token = getAccessToken();
        if (!token) {
          token = await refreshOwnerSession();
        }

        if (isCancelled) {
          return;
        }

        if (!token) {
          setUser(null);
          setStatus("unauthenticated");
          return;
        }

        const profile = await fetchOwnerProfile();
        if (!isCancelled) {
          setUser(profile);
          setStatus("authenticated");
        }
      } catch {
        clearAccessToken();
        if (!isCancelled) {
          setUser(null);
          setStatus("unauthenticated");
        }
      }
    }

    void bootstrapSession();

    return () => {
      isCancelled = true;
    };
  }, []);

  const login = useCallback(async (credentials: LoginCredentials) => {
    const tokenPayload = await loginOwner(credentials);
    setAccessToken(tokenPayload.access_token);

    try {
      const profile = await fetchOwnerProfile();
      setUser(profile);
      setStatus("authenticated");
    } catch (error) {
      clearAccessToken();
      throw error;
    }
  }, []);

  const logout = useCallback(async () => {
    try {
      await logoutOwner();
    } catch {
      // Always wipe local session state even if the network/API logout call fails.
    } finally {
      clearLocalSession();
    }
  }, [clearLocalSession]);

  const value = useMemo(
    () => ({
      status,
      user,
      login,
      logout,
    }),
    [status, user, login, logout],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
