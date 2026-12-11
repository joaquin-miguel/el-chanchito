/** Typed HTTP error wrapping FastAPI `DomainError` (`{ detail, code }`) and validation responses. */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string | null;
  readonly detail: string;
  readonly retryAfterSeconds: number | null;

  constructor(params: {
    status: number;
    detail: string;
    code?: string | null;
    retryAfterSeconds?: number | null;
  }) {
    super(params.detail);
    this.name = "ApiError";
    this.status = params.status;
    this.detail = params.detail;
    this.code = params.code ?? null;
    this.retryAfterSeconds = params.retryAfterSeconds ?? null;
  }
}

interface ValidationErrorItem {
  msg?: unknown;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function extractDetail(payload: unknown): string | null {
  if (!isRecord(payload)) {
    return null;
  }

  const { detail } = payload;
  if (typeof detail === "string" && detail.trim().length > 0) {
    return detail.trim();
  }

  if (Array.isArray(detail)) {
    const messages = detail
      .map((item: ValidationErrorItem) => (typeof item?.msg === "string" ? item.msg : null))
      .filter((msg): msg is string => msg !== null && msg.length > 0);
    if (messages.length > 0) {
      return messages.join(". ");
    }
  }

  return null;
}

function extractCode(payload: unknown): string | null {
  if (!isRecord(payload)) {
    return null;
  }
  return typeof payload.code === "string" && payload.code.length > 0 ? payload.code : null;
}

function parseRetryAfterSeconds(response: Response): number | null {
  const raw = response.headers.get("Retry-After");
  if (!raw) {
    return null;
  }
  const parsed = Number.parseInt(raw, 10);
  return Number.isFinite(parsed) && parsed > 0 ? parsed : null;
}

export function buildApiError(errorPayload: unknown, response: Response): ApiError {
  const detail =
    extractDetail(errorPayload) ??
    `Error inesperado del servidor (HTTP ${response.status}).`;

  return new ApiError({
    status: response.status,
    detail,
    code: extractCode(errorPayload),
    retryAfterSeconds: parseRetryAfterSeconds(response),
  });
}
