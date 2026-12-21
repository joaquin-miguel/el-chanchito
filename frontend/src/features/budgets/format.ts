import type {
  BudgetAlertStatus,
  GlobalBudgetStatus,
  MonthlyBudgetStatus,
} from "@/features/budgets/api";
import {
  formatCents,
  formatMoney,
  formatPercentageDisplay,
  parseAmountToCents,
  type CurrencyCode,
} from "@/shared/lib/money";

export interface BudgetStatusVisual {
  label: string;
  barClass: string;
  badgeClass: string;
  textClass: string;
}

export const BUDGET_STATUS_VISUALS: Readonly<Record<BudgetAlertStatus, BudgetStatusVisual>> = {
  ok: {
    label: "En rango",
    barClass: "bg-income",
    badgeClass: "bg-income/15 text-income",
    textClass: "text-income",
  },
  warning: {
    label: "Cerca del tope",
    barClass: "bg-warning",
    badgeClass: "bg-warning/15 text-warning",
    textClass: "text-warning",
  },
  exceeded: {
    label: "Excedido",
    barClass: "bg-expense",
    badgeClass: "bg-expense/15 text-expense",
    textClass: "text-expense",
  },
  unavailable: {
    label: "Sin cotización",
    barClass: "bg-muted-foreground/30",
    badgeClass: "bg-secondary text-muted-foreground",
    textClass: "text-muted-foreground",
  },
};

const WARNING_BOUNDARY_HUNDREDTHS = 8_000n;
const EXCEEDED_BOUNDARY_HUNDREDTHS = 10_000n;
const RATE_SCALE = 10_000n;
const UNSIGNED_DECIMAL_PATTERN = /^\d+(?:\.\d+)?$/;

function parseRateScaled(rate: string | null): bigint | null {
  if (!rate) return null;
  const trimmed = rate.trim();
  if (!UNSIGNED_DECIMAL_PATTERN.test(trimmed)) return null;
  const [integerPart = "0", fractionPart = ""] = trimmed.split(".");
  const scaled = BigInt(integerPart) * RATE_SCALE + BigInt(fractionPart.slice(0, 4).padEnd(4, "0"));
  return scaled > 0n ? scaled : null;
}

function divRoundHalfUp(numerator: bigint, denominator: bigint): bigint {
  const isNegative = numerator < 0n;
  const absNum = isNegative ? -numerator : numerator;
  const rounded = (absNum + denominator / 2n) / denominator;
  return isNegative ? -rounded : rounded;
}

/** Convert an ARS-equivalent decimal string to exact USD cents (`null` if rate is unavailable). */
export function convertArsToUsdCents(amountArs: string | null, rate: string | null): bigint | null {
  if (amountArs === null) return null;
  const rateScaled = parseRateScaled(rate);
  if (rateScaled === null) return null;
  return divRoundHalfUp(parseAmountToCents(amountArs) * RATE_SCALE, rateScaled);
}

/** Format an ARS-equivalent amount in either `ARS` or `USD` (`null` if USD conversion lacks FX). */
export function formatBudgetAmount(
  amountArsEq: string | null,
  currency: CurrencyCode,
  cotizacionUsd: string | null,
): string | null {
  if (amountArsEq === null) return null;
  if (currency === "ARS") {
    return formatMoney(amountArsEq, "ARS");
  }
  const usdCents = convertArsToUsdCents(amountArsEq, cotizacionUsd);
  return usdCents !== null ? formatCents(usdCents, "USD") : null;
}

/** Format a spending cap in the active display currency, preserving native currency clarity. */
export function formatBudgetCapLabel(
  item: Pick<GlobalBudgetStatus, "monto_tope" | "moneda" | "tope_ars_eq" | "tope_usd_eq">,
  displayCurrency: CurrencyCode,
): string {
  if (displayCurrency === "USD") {
    if (item.moneda === "USD") {
      return formatMoney(item.monto_tope, "USD");
    }
    const nativeArs = formatMoney(item.monto_tope, "ARS");
    return item.tope_usd_eq !== null
      ? `${formatMoney(item.tope_usd_eq, "USD")} (${nativeArs})`
      : nativeArs;
  }

  if (item.moneda === "ARS") {
    return formatMoney(item.monto_tope, "ARS");
  }
  const nativeUsd = formatMoney(item.monto_tope, "USD");
  return item.tope_ars_eq !== null
    ? `${formatMoney(item.tope_ars_eq, "ARS")} (${nativeUsd})`
    : nativeUsd;
}

/** Format remaining/exceeded balance in the active currency without float math. */
export function formatBudgetRemaining(
  restanteArsEq: string | null,
  displayCurrency: CurrencyCode,
  cotizacionUsd: string | null,
): { text: string; exceeded: boolean } | null {
  if (restanteArsEq === null) return null;

  const arsCents = parseAmountToCents(restanteArsEq);
  const exceeded = arsCents < 0n;
  const absCents =
    displayCurrency === "ARS"
      ? exceeded
        ? -arsCents
        : arsCents
      : convertArsToUsdCents(restanteArsEq, cotizacionUsd);

  if (absCents === null) return null;
  const magnitude = absCents < 0n ? -absCents : absCents;
  const formatted = formatCents(magnitude, displayCurrency);
  return exceeded
    ? { text: `Excedido por ${formatted}`, exceeded: true }
    : { text: `Disponible: ${formatted}`, exceeded: false };
}

export interface CategorySumOverGlobalWarning {
  categorySumArs: string;
  globalCapArs: string;
}

/** Detect when the sum of configured category caps exceeds the global monthly cap in ARS eq. */
export function getCategorySumExceedsGlobal(
  status: MonthlyBudgetStatus | undefined,
): CategorySumOverGlobalWarning | null {
  const globalCapArs = status?.global_status?.tope_ars_eq ?? null;
  const categorySumArs = status?.suma_presupuestos_categorias_ars_eq ?? null;
  if (globalCapArs === null || categorySumArs === null) {
    return null;
  }
  if (parseAmountToCents(categorySumArs) <= parseAmountToCents(globalCapArs)) {
    return null;
  }
  return { categorySumArs, globalCapArs };
}

/**
 * Format usage percentage without contradicting the exact cross-multiplied alert status
 * (e.g. `79.999%` rounded to `"80.00"` while `estado === "ok"` renders `"<80%"`).
 */
export function formatBudgetPercentBadge(
  porcentajeUsado: string | null,
  estado: BudgetAlertStatus,
): string {
  if (porcentajeUsado === null || estado === "unavailable") {
    return "—";
  }

  const hundredths = parseAmountToCents(porcentajeUsado);
  if (estado === "ok" && hundredths >= WARNING_BOUNDARY_HUNDREDTHS) {
    return "<80%";
  }
  if (estado === "exceeded" && hundredths <= EXCEEDED_BOUNDARY_HUNDREDTHS) {
    return ">100%";
  }
  return formatPercentageDisplay(porcentajeUsado);
}

/**
 * Format projected month-end percentage without contradicting `proyeccion_excede_tope`
 * (without forcing the 80% warning threshold onto projections).
 */
export function formatProjectionPercentBadge(
  proyeccionPorcentaje: string | null,
  proyeccionExcedeTope: boolean | null,
): string {
  if (proyeccionPorcentaje === null) {
    return "—";
  }
  const hundredths = parseAmountToCents(proyeccionPorcentaje);
  if (proyeccionExcedeTope === true && hundredths <= EXCEEDED_BOUNDARY_HUNDREDTHS) {
    return ">100%";
  }
  return formatPercentageDisplay(proyeccionPorcentaje);
}

/** Clamp a canonical percentage string into `[0, 100]` for progress bar widths (zero NaN). */
export function clampPercentageToBarWidth(porcentaje: string | null): number {
  if (porcentaje === null) {
    return 0;
  }
  const hundredths = parseAmountToCents(porcentaje);
  if (hundredths <= 0n) {
    return 0;
  }
  if (hundredths >= EXCEEDED_BOUNDARY_HUNDREDTHS) {
    return 100;
  }
  return Number(hundredths) / 100;
}
