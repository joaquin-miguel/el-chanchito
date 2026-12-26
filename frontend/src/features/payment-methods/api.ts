import { apiClient } from "@/shared/api/client";
import { buildApiError } from "@/shared/api/errors";
import type { components } from "@/shared/api/schema";
import { formatCents, parseAmountToCents } from "@/shared/lib/money";

export type PaymentMethod = components["schemas"]["PaymentMethodResponse"];
export type PaymentMethodCreate = components["schemas"]["PaymentMethodCreateRequest"];
export type PaymentMethodUpdate = components["schemas"]["PaymentMethodUpdateRequest"];
export type PaymentMethodType = PaymentMethod["tipo"];
export type PaymentMethodSummaryItem = components["schemas"]["PaymentMethodSummaryItemResponse"];
export type UnassignedPaymentSummary = components["schemas"]["UnassignedPaymentSummaryResponse"];
export type PaymentMethodsSummary = components["schemas"]["PaymentMethodsSummaryResponse"];
export type PaymentMethodProjectionBreakdown =
  components["schemas"]["PaymentMethodProjectionBreakdownResponse"];
export type PaymentMethodProjectionMonth =
  components["schemas"]["PaymentMethodProjectionMonthResponse"];
export type PaymentMethodsProjection = components["schemas"]["PaymentMethodsProjectionResponse"];

export interface PaymentMethodsSummaryParams {
  year: number;
  month: number;
}

export interface PaymentMethodsProjectionParams {
  year: number;
  month: number;
  months: number;
  medioPagoId?: number;
  sinMedioPago?: boolean;
}

export const PAYMENT_METHOD_NAME_MAX_LENGTH = 60;
export const UNASSIGNED_PAYMENT_METHOD_FILTER = "unassigned";

export interface StatementDisplayAmount {
  primary: string;
  secondary: string | null;
  isUsdOnly: boolean;
}

/** Format exact ARS/USD/consolidated cents with honest fallback when USD lacks an FX rate. */
export function formatStatementCents(
  arsCents: bigint,
  usdCents: bigint,
  arsEqCents: bigint | null,
): StatementDisplayAmount {
  const hasArs = arsCents > 0n;
  const hasUsd = usdCents > 0n;

  if (!hasUsd) {
    return { primary: formatCents(arsCents, "ARS"), secondary: null, isUsdOnly: false };
  }
  if (arsEqCents !== null) {
    return {
      primary: formatCents(arsEqCents, "ARS"),
      secondary: hasArs
        ? `${formatCents(arsCents, "ARS")} + ${formatCents(usdCents, "USD")}`
        : `${formatCents(usdCents, "USD")} (valuado en ARS)`,
      isUsdOnly: false,
    };
  }
  if (!hasArs) {
    return {
      primary: formatCents(usdCents, "USD"),
      secondary: "Sin cotización USD del mes",
      isUsdOnly: true,
    };
  }
  return {
    primary: formatCents(arsCents, "ARS"),
    secondary: `+ ${formatCents(usdCents, "USD")} (sin cotización)`,
    isUsdOnly: false,
  };
}

/** Format API decimal totals handling pure ARS, consolidated ARS eq., pure USD, and unvalued mixed USD. */
export function formatStatementAmount(
  totalArs: string,
  totalUsd: string,
  totalArsEq: string | null,
): StatementDisplayAmount {
  return formatStatementCents(
    parseAmountToCents(totalArs),
    parseAmountToCents(totalUsd),
    totalArsEq !== null ? parseAmountToCents(totalArsEq) : null,
  );
}

export const PAYMENT_METHOD_TYPE_LABELS: Record<PaymentMethodType, string> = {
  credito: "Crédito",
  debito: "Débito",
  efectivo: "Efectivo",
};

export const PAYMENT_METHOD_TYPE_OPTIONS: readonly { value: PaymentMethodType; label: string }[] = [
  { value: "credito", label: "Tarjeta de crédito" },
  { value: "debito", label: "Tarjeta de débito" },
  { value: "efectivo", label: "Efectivo" },
];

export function isCardPaymentMethodType(tipo: PaymentMethodType): boolean {
  return tipo === "credito" || tipo === "debito";
}

export function isCreditPaymentMethodType(tipo: PaymentMethodType): boolean {
  return tipo === "credito";
}

export type PaymentMethodPreferredGroup = "credit" | "non-credit";

export function partitionPaymentMethodsByCredit<T extends Pick<PaymentMethod, "tipo">>(
  methods: readonly T[],
): { credit: T[]; other: T[] } {
  const credit: T[] = [];
  const other: T[] = [];
  for (const method of methods) {
    if (isCreditPaymentMethodType(method.tipo)) {
      credit.push(method);
    } else {
      other.push(method);
    }
  }
  return { credit, other };
}

function centsToDecimalString(cents: bigint): string {
  const isNegative = cents < 0n;
  const abs = isNegative ? -cents : cents;
  const whole = (abs / 100n).toString();
  const frac = (abs % 100n).toString().padStart(2, "0");
  return `${isNegative ? "-" : ""}${whole}.${frac}`;
}

/**
 * Compute an exact 2-decimal percentage string (`"34.50"`) matching backend `round_half_up`,
 * returning `null` when totals are zero or mixed ARS+USD lacks an exchange rate.
 */
export function computeExactSharePercentage(
  partArsEqCents: bigint | null,
  partUsdCents: bigint,
  grandArsCents: bigint,
  grandUsdCents: bigint,
  grandArsEqCents: bigint | null,
): string | null {
  if (grandArsCents === 0n && grandUsdCents === 0n) {
    return null;
  }

  let part: bigint;
  let total: bigint;
  if (grandArsEqCents !== null && grandArsEqCents > 0n && partArsEqCents !== null) {
    part = partArsEqCents;
    total = grandArsEqCents;
  } else if (grandArsCents === 0n && grandUsdCents > 0n) {
    part = partUsdCents;
    total = grandUsdCents;
  } else {
    return null;
  }

  if (part < 0n) {
    return null;
  }

  const hundredths = (part * 10_000n + total / 2n) / total;
  const whole = (hundredths / 100n).toString();
  const frac = (hundredths % 100n).toString().padStart(2, "0");
  return `${whole}.${frac}`;
}

export function hasProjectionCommitments(
  projection: PaymentMethodsProjection | undefined,
): boolean {
  if (!projection) {
    return false;
  }
  return projection.items.some(
    (month) => parseAmountToCents(month.total_ars) > 0n || parseAmountToCents(month.total_usd) > 0n,
  );
}

/**
 * Derive a credit-card-only projection strictly in exact `bigint` cents from `por_medio`,
 * matching backend `_build_projection_month` without an extra network round-trip.
 */
export function filterProjectionToCreditCards(
  projection: PaymentMethodsProjection,
): PaymentMethodsProjection {
  return {
    ...projection,
    items: projection.items.map((month) => {
      const creditEntries = month.por_medio.filter((entry) => entry.tipo === "credito");
      let fixedArsCents = 0n;
      let fixedUsdCents = 0n;
      let instArsCents = 0n;
      let instUsdCents = 0n;
      let totalArsEqCents = 0n;
      let allValued = true;
      let fixedCount = 0;
      let instCount = 0;

      for (const entry of creditEntries) {
        fixedArsCents += parseAmountToCents(entry.gastos_fijos_ars);
        fixedUsdCents += parseAmountToCents(entry.gastos_fijos_usd);
        instArsCents += parseAmountToCents(entry.cuotas_ars);
        instUsdCents += parseAmountToCents(entry.cuotas_usd);
        fixedCount += entry.cantidad_fijos;
        instCount += entry.cantidad_cuotas;
        if (entry.total_ars_eq === null) {
          allValued = false;
        } else {
          totalArsEqCents += parseAmountToCents(entry.total_ars_eq);
        }
      }

      return {
        ...month,
        gastos_fijos_ars: centsToDecimalString(fixedArsCents),
        gastos_fijos_usd: centsToDecimalString(fixedUsdCents),
        cuotas_ars: centsToDecimalString(instArsCents),
        cuotas_usd: centsToDecimalString(instUsdCents),
        total_ars: centsToDecimalString(fixedArsCents + instArsCents),
        total_usd: centsToDecimalString(fixedUsdCents + instUsdCents),
        total_ars_eq: allValued ? centsToDecimalString(totalArsEqCents) : null,
        cantidad_fijos: fixedCount,
        cantidad_cuotas: instCount,
        por_medio: creditEntries,
      };
    }),
  };
}

/**
 * Return active payment methods for forms, plus an inactive `currentPaymentMethodId` when editing
 * historical records so users can save edits without being forced to reassign the card.
 */
export function selectSelectablePaymentMethods(
  methods: readonly PaymentMethod[],
  currentPaymentMethodId?: number | null,
): PaymentMethod[] {
  return methods.filter(
    (method) =>
      method.activo ||
      (currentPaymentMethodId != null && method.id_medio_pago === currentPaymentMethodId),
  );
}

export function formatPaymentMethodLabel(method: PaymentMethod): string {
  return method.ultimos_digitos ? `${method.nombre} ·••${method.ultimos_digitos}` : method.nombre;
}

export function buildPaymentMethodLabelMap(
  methods: readonly PaymentMethod[],
): Map<number, string> {
  return new Map(methods.map((method) => [method.id_medio_pago, formatPaymentMethodLabel(method)]));
}

export function formatPaymentMethodOptionLabel(method: PaymentMethod): string {
  const base = formatPaymentMethodLabel(method);
  return method.activo ? base : `${base} (inactivo)`;
}

export function formatPaymentMethodMeta(method: PaymentMethod): string {
  const parts: string[] = [PAYMENT_METHOD_TYPE_LABELS[method.tipo]];
  if (method.ultimos_digitos) {
    parts.push(`•••• ${method.ultimos_digitos}`);
  }
  if (method.dia_cierre !== null) {
    parts.push(`Cierre ${method.dia_cierre}`);
  }
  if (method.dia_vencimiento !== null) {
    parts.push(`Vto. ${method.dia_vencimiento}`);
  }
  return parts.join(" · ");
}

export interface ParsedPaymentMethodFilter {
  medioPagoId?: number;
  sinMedioPago?: boolean;
}

export function parsePaymentMethodFilter(rawValue: string): ParsedPaymentMethodFilter {
  if (!rawValue) {
    return {};
  }
  if (rawValue === UNASSIGNED_PAYMENT_METHOD_FILTER) {
    return { sinMedioPago: true };
  }
  const parsed = Number.parseInt(rawValue, 10);
  return Number.isFinite(parsed) && parsed > 0 ? { medioPagoId: parsed } : {};
}

export function parseOptionalPaymentMethodId(rawValue: string): number | null {
  if (!rawValue) {
    return null;
  }
  const parsed = Number.parseInt(rawValue, 10);
  return Number.isFinite(parsed) && parsed > 0 ? parsed : null;
}

export async function fetchPaymentMethods(): Promise<PaymentMethod[]> {
  const { data, error, response } = await apiClient.GET("/api/v1/payment-methods");
  if (error || !data) {
    throw buildApiError(error, response);
  }
  return data;
}

export async function createPaymentMethod(payload: PaymentMethodCreate): Promise<PaymentMethod> {
  const { data, error, response } = await apiClient.POST("/api/v1/payment-methods", {
    body: payload,
  });
  if (error || !data) {
    throw buildApiError(error, response);
  }
  return data;
}

export async function updatePaymentMethod(
  paymentMethodId: number,
  payload: PaymentMethodUpdate,
): Promise<PaymentMethod> {
  const { data, error, response } = await apiClient.PATCH(
    "/api/v1/payment-methods/{payment_method_id}",
    {
      params: { path: { payment_method_id: paymentMethodId } },
      body: payload,
    },
  );
  if (error || !data) {
    throw buildApiError(error, response);
  }
  return data;
}

export async function fetchPaymentMethodsSummary(
  params: PaymentMethodsSummaryParams,
): Promise<PaymentMethodsSummary> {
  const { data, error, response } = await apiClient.GET("/api/v1/payment-methods/summary", {
    params: {
      query: {
        year: params.year,
        month: params.month,
      },
    },
  });
  if (error || !data) {
    throw buildApiError(error, response);
  }
  return data;
}

export async function fetchPaymentMethodsProjection(
  params: PaymentMethodsProjectionParams,
): Promise<PaymentMethodsProjection> {
  const { data, error, response } = await apiClient.GET("/api/v1/payment-methods/projection", {
    params: {
      query: {
        year: params.year,
        month: params.month,
        months: params.months,
        ...(params.sinMedioPago
          ? { sin_medio_pago: true }
          : params.medioPagoId !== undefined
            ? { medio_pago_id: params.medioPagoId }
            : {}),
      },
    },
  });
  if (error || !data) {
    throw buildApiError(error, response);
  }
  return data;
}
