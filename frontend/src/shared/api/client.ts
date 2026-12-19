import createClient, { type Middleware } from "openapi-fetch";

import type { paths } from "@/shared/api/schema";

const HTTP_UNAUTHORIZED = 401;

// Public auth routes must never trigger Bearer injection or automatic 401 refresh retries.
const PUBLIC_AUTH_PATHS: ReadonlySet<string> = new Set([
  "/api/v1/auth/login",
  "/api/v1/auth/refresh",
  "/api/v1/auth/logout",
  "/api/v1/auth/demo-hint",
]);

export interface ApiAuthHandlers {
  getAccessToken: () => string | null;
  refreshAccessToken: () => Promise<string | null>;
  onUnauthorized: () => void;
}

let authHandlers: ApiAuthHandlers = {
  getAccessToken: () => null,
  refreshAccessToken: async () => null,
  onUnauthorized: () => undefined,
};

/**
 * Inject auth callbacks from `features/auth` without creating a dependency from `shared/` to `features/`.
 */
export function configureApiAuthHandlers(handlers: ApiAuthHandlers): void {
  authHandlers = handlers;
}

function resolveApiBaseUrl(): string {
  const configured = import.meta.env.VITE_API_BASE_URL;
  return typeof configured === "string" ? configured.trim().replace(/\/+$/, "") : "";
}

const retryClones = new Map<string, Request>();

const authMiddleware: Middleware = {
  onRequest({ request, schemaPath, id }) {
    if (PUBLIC_AUTH_PATHS.has(schemaPath)) {
      return request;
    }

    const token = authHandlers.getAccessToken();
    if (token) {
      request.headers.set("Authorization", `Bearer ${token}`);
    }

    // Clone before fetch consumes the request body so a 401 response can be retried safely once.
    retryClones.set(id, request.clone());
    return request;
  },

  onError({ id }) {
    retryClones.delete(id);
  },

  async onResponse({ response, schemaPath, options, id }) {
    const retryRequest = retryClones.get(id);
    retryClones.delete(id);

    if (
      response.status !== HTTP_UNAUTHORIZED ||
      PUBLIC_AUTH_PATHS.has(schemaPath) ||
      !retryRequest
    ) {
      return undefined;
    }

    const nextToken = await authHandlers.refreshAccessToken();
    if (!nextToken) {
      authHandlers.onUnauthorized();
      return undefined;
    }

    retryRequest.headers.set("Authorization", `Bearer ${nextToken}`);
    // Call `options.fetch` directly so this retry bypasses middleware and can never loop infinitely.
    const retryResponse = await options.fetch(retryRequest);

    if (retryResponse.status === HTTP_UNAUTHORIZED) {
      authHandlers.onUnauthorized();
    }

    return retryResponse;
  },
};

export const apiClient = createClient<paths>({
  baseUrl: resolveApiBaseUrl(),
  credentials: "include",
});

apiClient.use(authMiddleware);
