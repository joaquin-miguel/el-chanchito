import { toConsolidatedArsCents, type MonthlySummary } from "@/features/analytics";
import {
  formatCents,
  formatMoney,
  parseAmountToCents,
  type CurrencyCode,
} from "@/shared/lib/money";

export const MASKED_AMOUNT: Record<CurrencyCode, string> = {
  ARS: "$ •••••",
  USD: "US$ •••••",
};

export function formatMaskedCents(
  cents: bigint,
  currency: CurrencyCode,
  masked: boolean,
): string {
  return masked ? MASKED_AMOUNT[currency] : formatCents(cents, currency);
}

export function formatMaskedMoney(
  amount: string,
  currency: CurrencyCode,
  masked: boolean,
): string {
  return masked ? MASKED_AMOUNT[currency] : formatMoney(amount, currency);
}

export interface SharePercentBoundary {
  limitPct: number;
  kind: "exceeded" | "below_goal";
}

export interface DashboardThresholdStatus {
  fixedBadge: string | null;
  fixedTitle: string | null;
  variableBadge: string | null;
  variableTitle: string | null;
  savingsBadge: string | null;
  savingsTitle: string | null;
  fixedExceeded: boolean;
  variableExceeded: boolean;
  savingsMetGoal: boolean;
  savingsNegative: boolean;
}

/**
 * Format `part / total * 100` to 1 decimal strictly in `bigint`, guarding both
 * threshold boundaries (`>40%`, `<20%`, `>100%`) and non-zero values near `0%`.
 */
export function formatSharePercent(
  partCents: bigint,
  totalCents: bigint,
  boundary?: SharePercentBoundary,
): string {
  const isNegative = partCents < 0n;
  const absPart = isNegative ? -partCents : partCents;
  const tenths = (absPart * 1000n + totalCents / 2n) / totalCents;

  if (tenths === 0n && absPart > 0n) {
    return isNegative ? "<0%" : "<0,1%";
  }

  // Prevent visual paradoxes like `40.04%` rounding to `"40%"` on a red card (`> 40%`)
  // or `19.96%` rounding to `"20%"` on a neutral savings card (`< 20%`).
  if (!isNegative && boundary !== undefined && tenths === BigInt(boundary.limitPct) * 10n) {
    return boundary.kind === "exceeded" ? `>${boundary.limitPct}%` : `<${boundary.limitPct}%`;
  }

  const whole = tenths / 10n;
  const frac = tenths % 10n;
  const sign = isNegative && tenths > 0n ? "-" : "";
  return frac === 0n ? `${sign}${whole}%` : `${sign}${whole},${frac}%`;
}

export type ResolvedDashboardFlow =
  | {
      mode: "consolidated_ars" | "native_ars" | "native_usd";
      currency: CurrencyCode;
      incomeCents: bigint;
      fixedCommittedCents: bigint;
      fixedPartCents: bigint;
      installmentsPartCents: bigint;
      variableCents: bigint;
      surplusCents: bigint;
    }
  | {
      mode: "unvalued_mixed";
      surplusCents: bigint;
    };

/**
 * Derive exact `bigint` cent totals for Inicio KPIs and comparison bars once from `MonthlySummary`
 * so both views agree to the exact cent and never drop unvalued USD flows silently.
 */
export function resolveDashboardFlow(summary: MonthlySummary): ResolvedDashboardFlow {
  const incomeArsCents = parseAmountToCents(summary.ingresos_ars);
  const incomeUsdCents = parseAmountToCents(summary.ingresos_usd);
  const fixedArsCents = parseAmountToCents(summary.gastos_fijos_ars);
  const fixedUsdCents = parseAmountToCents(summary.gastos_fijos_usd);
  const installmentsArsCents = parseAmountToCents(summary.cuotas_ars);
  const installmentsUsdCents = parseAmountToCents(summary.cuotas_usd);
  const variableArsCents = parseAmountToCents(summary.gastos_variables_ars);

  const hasUsdFlows =
    incomeUsdCents !== 0n || fixedUsdCents !== 0n || installmentsUsdCents !== 0n;
  const hasArsFlows =
    incomeArsCents !== 0n ||
    fixedArsCents !== 0n ||
    installmentsArsCents !== 0n ||
    variableArsCents !== 0n;

  if (
    summary.cotizacion_usd !== null &&
    summary.total_ingresos_ars_eq !== null &&
    summary.total_egresos_ars_eq !== null &&
    summary.sobrante_ars_eq !== null
  ) {
    const incomeCents = parseAmountToCents(summary.total_ingresos_ars_eq);
    const variableCents = variableArsCents;
    const rawCommitted = parseAmountToCents(summary.total_egresos_ars_eq) - variableCents;
    const fixedCommittedCents = rawCommitted > 0n ? rawCommitted : 0n;

    // Backend rounds `(gastos_fijos_usd + cuotas_usd) * rate` once; derive installments by difference
    // so `Fijos + Cuotas` always reconciles to `fixedCommittedCents` without a ±0,01 rounding gap.
    const hasFixed = fixedArsCents !== 0n || fixedUsdCents !== 0n;
    const hasInstallments = installmentsArsCents !== 0n || installmentsUsdCents !== 0n;
    let fixedPartCents: bigint;
    let installmentsPartCents: bigint;

    if (!hasFixed) {
      fixedPartCents = 0n;
      installmentsPartCents = fixedCommittedCents;
    } else if (!hasInstallments) {
      fixedPartCents = fixedCommittedCents;
      installmentsPartCents = 0n;
    } else {
      const convertedFixed = toConsolidatedArsCents(
        summary.gastos_fijos_ars,
        summary.gastos_fijos_usd,
        summary.cotizacion_usd,
      );
      fixedPartCents =
        convertedFixed > fixedCommittedCents ? fixedCommittedCents : convertedFixed;
      installmentsPartCents = fixedCommittedCents - fixedPartCents;
    }

    return {
      mode: "consolidated_ars",
      currency: "ARS",
      incomeCents,
      fixedCommittedCents,
      fixedPartCents,
      installmentsPartCents,
      variableCents,
      surplusCents: parseAmountToCents(summary.sobrante_ars_eq),
    };
  }

  if (!hasUsdFlows) {
    return {
      mode: "native_ars",
      currency: "ARS",
      incomeCents: incomeArsCents,
      fixedCommittedCents: fixedArsCents + installmentsArsCents,
      fixedPartCents: fixedArsCents,
      installmentsPartCents: installmentsArsCents,
      variableCents: variableArsCents,
      surplusCents: parseAmountToCents(summary.sobrante_ars),
    };
  }

  if (!hasArsFlows) {
    return {
      mode: "native_usd",
      currency: "USD",
      incomeCents: incomeUsdCents,
      fixedCommittedCents: fixedUsdCents + installmentsUsdCents,
      fixedPartCents: fixedUsdCents,
      installmentsPartCents: installmentsUsdCents,
      variableCents: 0n,
      surplusCents: parseAmountToCents(summary.sobrante_usd),
    };
  }

  return {
    mode: "unvalued_mixed",
    surplusCents: parseAmountToCents(summary.sobrante_ars_eq ?? summary.sobrante_ars),
  };
}
