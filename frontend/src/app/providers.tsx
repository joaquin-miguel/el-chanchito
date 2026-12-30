import { useState, type ReactNode } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

import { AuthProvider } from "@/features/auth";
import { ApiError } from "@/shared/api/errors";
import { Toaster } from "@/shared/components/Toaster";
import { ThemeProvider } from "@/shared/context/ThemeProvider";

const QUERY_STALE_TIME_MS = 30_000;
const MAX_TRANSIENT_RETRIES = 1;
const NON_RETRYABLE_STATUS_CODES: ReadonlySet<number> = new Set([400, 401, 403, 404, 409, 422, 429]);

function shouldRetryQuery(failureCount: number, error: unknown): boolean {
  if (failureCount >= MAX_TRANSIENT_RETRIES) {
    return false;
  }
  if (error instanceof ApiError && NON_RETRYABLE_STATUS_CODES.has(error.status)) {
    return false;
  }
  return true;
}

interface AppProvidersProps {
  children: ReactNode;
}

export function AppProviders({ children }: AppProvidersProps) {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            staleTime: QUERY_STALE_TIME_MS,
            refetchOnWindowFocus: false,
            retry: shouldRetryQuery,
          },
        },
      }),
  );

  return (
    <ThemeProvider>
      <QueryClientProvider client={queryClient}>
        <AuthProvider>{children}</AuthProvider>
        <Toaster />
      </QueryClientProvider>
    </ThemeProvider>
  );
}
