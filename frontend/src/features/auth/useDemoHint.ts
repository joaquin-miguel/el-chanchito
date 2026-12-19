import { useQuery } from "@tanstack/react-query";

import { fetchDemoLoginHint } from "@/features/auth/api";

export const DEMO_HINT_QUERY_KEY = ["auth", "demo-hint"] as const;

interface UseDemoHintOptions {
  enabled?: boolean;
}

/**
 * Query whether this backend instance runs in public Demo mode (`DEMO_LOGIN_BANNER_ENABLED`).
 * Cached indefinitely in TanStack Query because instance mode never changes at runtime.
 */
export function useDemoHint(options: UseDemoHintOptions = {}) {
  return useQuery({
    queryKey: DEMO_HINT_QUERY_KEY,
    queryFn: fetchDemoLoginHint,
    enabled: options.enabled ?? true,
    staleTime: Number.POSITIVE_INFINITY,
    gcTime: Number.POSITIVE_INFINITY,
    retry: 2,
  });
}
