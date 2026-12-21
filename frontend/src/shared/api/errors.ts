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

const DOMAIN_ERROR_MESSAGES_ES: Readonly<Record<string, string>> = {
  invalid_amount: "El monto ingresado no es válido. Debe ser mayor a cero.",
  amount_exceeds_limit: "El monto supera el máximo permitido.",
  invalid_date: "La fecha ingresada no es válida (usá formato AAAA-MM-DD).",
  invalid_date_range: "La fecha está fuera del rango permitido (1900–2100).",
  invalid_concept: "El concepto no puede quedar vacío.",
  invalid_concept_length: "El concepto supera la longitud máxima permitida.",
  invalid_currency: "La moneda elegida no es válida (usá ARS o USD).",
  invalid_income_type: "El tipo de ingreso no es válido.",
  invalid_patch_field: "Uno de los campos obligatorios no puede quedar vacío.",
  category_not_found: "La categoría seleccionada no existe.",
  category_inactive: "Esa categoría está desactivada. Elegí una categoría activa.",
  category_already_exists: "Ya existe una categoría con ese nombre.",
  last_active_category: "Debe quedar al menos una categoría activa.",
  invalid_category_name: "Ingresá un nombre válido para la categoría.",
  invalid_category_name_length: "El nombre de la categoría supera el máximo de 60 caracteres.",
  empty_category_update: "No hay cambios para guardar.",
  variable_expense_not_found: "El gasto variable ya no existe o fue eliminado.",
  income_not_found: "El ingreso ya no existe o fue eliminado.",
  fixed_expense_not_found: "El gasto fijo ya no existe o fue eliminado.",
  fixed_expense_overlap:
    "Ya existe una vigencia de este concepto que se solapa con las fechas elegidas.",
  invalid_version_start_date:
    "La nueva fecha de vigencia debe ser posterior a la fecha de inicio actual. Para corregir el mismo día, usá Editar.",
  fixed_expense_already_closed:
    "Solo podés actualizar el monto de un gasto fijo vigente (sin fecha de fin).",
  unchanged_fixed_expense_version:
    "Cambiá el monto, la moneda, la categoría o el medio de pago para abrir una nueva vigencia.",
  invalid_vigencia_range:
    "La fecha «Vigente hasta» no puede ser anterior a «Vigente desde».",
  global_budget_not_found: "No hay un tope global mensual configurado para eliminar.",
  category_budget_not_found: "Esa categoría no tiene un presupuesto configurado.",
  budget_constraint_error: "No se pudo guardar el presupuesto. Revisá los datos ingresados.",
  payment_method_not_found: "El medio de pago seleccionado no existe.",
  payment_method_inactive: "Ese medio de pago está desactivado. Elegí uno activo o dejalo sin asignar.",
  payment_method_already_exists: "Ya existe un medio de pago con ese nombre.",
  invalid_payment_method_name: "Ingresá un nombre válido para el medio de pago.",
  invalid_payment_method_name_length: "El nombre del medio de pago supera el máximo de 60 caracteres.",
  invalid_payment_method_type: "El tipo de medio de pago elegido no es válido.",
  invalid_last_digits: "Los últimos dígitos deben ser exactamente 4 números.",
  invalid_card_metadata: "Los últimos 4 dígitos solo aplican a tarjetas de crédito o débito.",
  invalid_credit_card_metadata:
    "Los días de cierre y vencimiento solo aplican a tarjetas de crédito.",
  invalid_billing_day: "El día de cierre o vencimiento debe estar entre 1 y 31.",
  empty_payment_method_update: "No hay cambios para guardar.",
  conflicting_payment_method_filter:
    "No se puede combinar un medio de pago específico con «Sin medio asignado».",
  payment_method_constraint_error:
    "No se pudo guardar el medio de pago. Revisá los datos ingresados.",
};

/** Translate known backend domain error codes into clear Spanish UI copy. */
export function getApiErrorMessage(error: unknown, fallback: string): string {
  if (error instanceof ApiError) {
    if (error.code && error.code in DOMAIN_ERROR_MESSAGES_ES) {
      return DOMAIN_ERROR_MESSAGES_ES[error.code];
    }
    return error.detail;
  }
  return fallback;
}
