/**
 * In-memory Access JWT store with single-flight refresh deduplication.
 *
 * Security invariants:
 * - The Access JWT lives strictly in JS memory (never in localStorage or sessionStorage).
 * - Concurrent refreshes share one in-flight Promise so rotating refresh tokens are never
 *   submitted twice in parallel (which would trigger backend reuse detection).
 */

let accessToken: string | null = null;
let inFlightRefresh: Promise<string | null> | null = null;
let sessionVersion = 0;

export function getAccessToken(): string | null {
  return accessToken;
}

export function setAccessToken(token: string): void {
  accessToken = token;
}

export function clearAccessToken(): void {
  accessToken = null;
  sessionVersion += 1;
}

export function runSingleFlightRefresh(
  fetcher: () => Promise<string | null>,
): Promise<string | null> {
  if (inFlightRefresh !== null) {
    return inFlightRefresh;
  }

  const versionAtStart = sessionVersion;
  const promise = fetcher()
    .then((nextToken) => {
      // Ignore late refresh responses if the user explicitly logged out while this was in flight.
      if (versionAtStart !== sessionVersion) {
        return null;
      }
      accessToken = nextToken;
      return nextToken;
    })
    .catch(() => {
      if (versionAtStart === sessionVersion) {
        accessToken = null;
      }
      return null;
    })
    .finally(() => {
      if (inFlightRefresh === promise) {
        inFlightRefresh = null;
      }
    });

  inFlightRefresh = promise;
  return promise;
}
