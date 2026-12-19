import type { MonthlyEvolution, MonthlyEvolutionPoint, MonthlySummary } from "@/features/analytics/api";
import {
  convertArsCentsToUsdCents,
  convertArsToUsdCents,
  divRoundHalfUp,
  toConsolidatedArsCents,
} from "@/features/analytics/chart-format";
import { formatCents, parseAmountToCents, type CurrencyCode } from "@/shared/lib/money";

export type KpiTone = "positive" | "negative" | "neutral" | "muted";

export interface AnalyticsKpiValue {
  value: string;
  hint: string;
  tone: KpiTone;
}

export interface AnalyticsKpis {
  accumulatedPrimary: AnalyticsKpiValue | null;
  committedRatio: AnalyticsKpiValue | null;
  expensesVsAverage: AnalyticsKpiValue | null;
  averageLivingCost: AnalyticsKpiValue | null;
  averageExpenseCents: bigint | null;
}

const HIGH_COMMITMENT_THRESHOLD_PCT = 70n;

function absBigInt(value: bigint): bigint {
  return value < 0n ? -value : value;
}

function roundPercentage(part: bigint, total: bigint): bigint {
  return divRoundHalfUp(part * 100n, total);
}

function hasPointActivity(point: MonthlyEvolutionPoint): boolean {
  return (
    parseAmountToCents(point.ingresos_ars) !== 0n ||
    parseAmountToCents(point.egresos_ars) !== 0n ||
    parseAmountToCents(point.ingresos_usd) !== 0n ||
    parseAmountToCents(point.egresos_usd) !== 0n
  );
}

function hasPointExpenses(point: MonthlyEvolutionPoint): boolean {
  return (
    parseAmountToCents(point.egresos_ars) !== 0n || parseAmountToCents(point.egresos_usd) !== 0n
  );
}

function getPointSavingsCents(
  point: MonthlyEvolutionPoint,
  currency: CurrencyCode,
): bigint | null {
  if (currency === "USD") {
    return point.ahorro_usd_eq !== null ? parseAmountToCents(point.ahorro_usd_eq) : null;
  }
  if (point.ahorro_ars_eq !== null) {
    return parseAmountToCents(point.ahorro_ars_eq);
  }
  // Never drop unvalued USD flows silently into an ARS-only total when FX snapshot is missing.
  const hasUsdFlow =
    parseAmountToCents(point.ingresos_usd) !== 0n || parseAmountToCents(point.egresos_usd) !== 0n;
  return hasUsdFlow ? null : parseAmountToCents(point.ahorro_ars);
}

function getPointExpenseCents(
  point: MonthlyEvolutionPoint,
  currency: CurrencyCode,
): bigint | null {
  const hasUsdExpense = parseAmountToCents(point.egresos_usd) !== 0n;
  if (currency === "ARS") {
    if (hasUsdExpense && point.cotizacion_usd === null) {
      return null;
    }
    return toConsolidatedArsCents(point.egresos_ars, point.egresos_usd, point.cotizacion_usd);
  }
  if (!hasPointExpenses(point)) {
    return 0n;
  }
  const arsCents = toConsolidatedArsCents(
    point.egresos_ars,
    point.egresos_usd,
    point.cotizacion_usd,
  );
  return convertArsCentsToUsdCents(arsCents, point.cotizacion_usd);
}

function getSummaryExpenseCents(
  summary: MonthlySummary,
  currency: CurrencyCode,
): bigint | null {
  const hasUsdExpense = parseAmountToCents(summary.total_egresos_usd) !== 0n;
  if (currency === "ARS") {
    if (summary.total_egresos_ars_eq !== null) {
      return parseAmountToCents(summary.total_egresos_ars_eq);
    }
    return hasUsdExpense ? null : parseAmountToCents(summary.total_egresos_ars);
  }
  if (parseAmountToCents(summary.total_egresos_ars) === 0n && !hasUsdExpense) {
    return 0n;
  }
  return convertArsToUsdCents(summary.total_egresos_ars_eq, summary.cotizacion_usd);
}

function buildAccumulatedSavingsKpi(
  evolution: MonthlyEvolution,
  currency: CurrencyCode,
  months: number,
): AnalyticsKpiValue {
  const activePoints = evolution.items.filter(hasPointActivity);
  if (activePoints.length === 0) {
    return {
      value: formatCents(0n, currency),
      hint: `Sin movimientos en ${months}m`,
      tone: "muted",
    };
  }

  const valuedSavings = activePoints
    .map((point) => getPointSavingsCents(point, currency))
    .filter((value): value is bigint => value !== null);

  if (valuedSavings.length === 0) {
    return {
      value: "Sin cotización",
      hint: `Sin snapshots USD en ${months}m`,
      tone: "muted",
    };
  }

  let totalCents = 0n;
  let positiveMonths = 0;
  for (const amount of valuedSavings) {
    totalCents += amount;
    if (amount > 0n) {
      positiveMonths += 1;
    }
  }
  const avgCents = divRoundHalfUp(totalCents, BigInt(valuedSavings.length));
  const coverageSuffix =
    valuedSavings.length < activePoints.length
      ? `${valuedSavings.length}/${activePoints.length}m val.`
      : `${positiveMonths}/${valuedSavings.length} pos.`;

  return {
    value: formatCents(totalCents, currency),
    hint: `Prom. ${formatCents(avgCents, currency)}/mes · ${coverageSuffix}`,
    tone: totalCents >= 0n ? "positive" : "negative",
  };
}

function buildAccumulatedCategorySpendKpi(
  evolution: MonthlyEvolution,
  stats: ExpenseWindowStats,
  currency: CurrencyCode,
  months: number,
): AnalyticsKpiValue {
  if (stats.rawExpenseCount === 0) {
    return {
      value: formatCents(0n, currency),
      hint: `Sin gastos en ${months}m`,
      tone: "muted",
    };
  }
  if (stats.totalCents === null) {
    return {
      value: "Sin cotización",
      hint: `Sin snapshots USD en ${months}m`,
      tone: "muted",
    };
  }
  const totalWindowMonths = evolution.items.length || months;
  const coverageHint =
    stats.valuedCount < stats.rawExpenseCount
      ? `${stats.valuedCount}/${stats.rawExpenseCount}m val. de ${totalWindowMonths}m`
      : `Con gasto en ${stats.rawExpenseCount} de ${totalWindowMonths}m`;
  return {
    value: formatCents(stats.totalCents, currency),
    hint: coverageHint,
    tone: "neutral",
  };
}

function buildCommittedRatioKpi(
  summary: MonthlySummary,
  isCategoryFiltered: boolean,
): AnalyticsKpiValue {
  const hasUnvaluedUsd =
    summary.cotizacion_usd === null &&
    (parseAmountToCents(summary.ingresos_usd) > 0n ||
      parseAmountToCents(summary.gastos_fijos_usd) > 0n ||
      parseAmountToCents(summary.cuotas_usd) > 0n);

  if (hasUnvaluedUsd) {
    return {
      value: "Sin cotización",
      hint: "Falta cotización USD en este mes",
      tone: "muted",
    };
  }

  const fixedCents = toConsolidatedArsCents(
    summary.gastos_fijos_ars,
    summary.gastos_fijos_usd,
    summary.cotizacion_usd,
  );
  const installmentsCents = toConsolidatedArsCents(
    summary.cuotas_ars,
    summary.cuotas_usd,
    summary.cotizacion_usd,
  );
  const variableCents = parseAmountToCents(summary.gastos_variables_ars);
  const committedCents = fixedCents + installmentsCents;

  const incomeCents = parseAmountToCents(summary.total_ingresos_ars_eq ?? summary.ingresos_ars);
  const expenseCents = parseAmountToCents(summary.total_egresos_ars_eq ?? summary.total_egresos_ars);

  if (isCategoryFiltered) {
    if (expenseCents === 0n) {
      return {
        value: "—",
        hint: "Sin gastos del rubro en este mes",
        tone: "muted",
      };
    }
    const totalPct = roundPercentage(committedCents, expenseCents);
    const fixedPct = roundPercentage(fixedCents, expenseCents);
    const installmentsPct = roundPercentage(installmentsCents, expenseCents);
    const variablePct = roundPercentage(variableCents, expenseCents);
    return {
      value: `${totalPct}%`,
      hint: `Fijos ${fixedPct}% · Cuotas ${installmentsPct}% · Var. ${variablePct}%`,
      tone: "neutral",
    };
  }

  if (incomeCents === 0n && expenseCents === 0n) {
    return {
      value: "0%",
      hint: "Sin ingresos ni egresos en el mes",
      tone: "muted",
    };
  }

  const baseCents = incomeCents > 0n ? incomeCents : expenseCents;
  const baseLabel = incomeCents > 0n ? "De ingresos" : "De egresos";
  const totalPct = roundPercentage(committedCents, baseCents);
  const fixedPct = roundPercentage(fixedCents, baseCents);
  const installmentsPct = roundPercentage(installmentsCents, baseCents);

  return {
    value: `${totalPct}%`,
    hint: `${baseLabel} · Fijos ${fixedPct}% · Cuotas ${installmentsPct}%`,
    tone:
      incomeCents > 0n && totalPct >= HIGH_COMMITMENT_THRESHOLD_PCT ? "negative" : "neutral",
  };
}

interface ExpenseWindowStats {
  totalCents: bigint | null;
  avgCents: bigint | null;
  peakCents: bigint | null;
  valuedCount: number;
  rawExpenseCount: number;
}

function computeAverageExpensesStats(
  evolution: MonthlyEvolution,
  currency: CurrencyCode,
): ExpenseWindowStats {
  let rawExpenseCount = 0;
  let totalCents = 0n;
  let peakCents = 0n;
  let valuedCount = 0;

  for (const point of evolution.items) {
    if (!hasPointExpenses(point)) {
      continue;
    }
    rawExpenseCount += 1;
    const expenseCents = getPointExpenseCents(point, currency);
    if (expenseCents === null || expenseCents <= 0n) {
      continue;
    }
    totalCents += expenseCents;
    if (expenseCents > peakCents) {
      peakCents = expenseCents;
    }
    valuedCount += 1;
  }

  if (valuedCount === 0) {
    return { totalCents: null, avgCents: null, peakCents: null, valuedCount: 0, rawExpenseCount };
  }

  return {
    totalCents,
    avgCents: divRoundHalfUp(totalCents, BigInt(valuedCount)),
    peakCents,
    valuedCount,
    rawExpenseCount,
  };
}

function buildAverageLivingCostKpi(
  stats: ExpenseWindowStats,
  currency: CurrencyCode,
  months: number,
): AnalyticsKpiValue {
  if (stats.rawExpenseCount === 0) {
    return {
      value: formatCents(0n, currency),
      hint: `Sin egresos en ${months}m`,
      tone: "muted",
    };
  }
  if (stats.avgCents === null || stats.peakCents === null) {
    return {
      value: "Sin cotización",
      hint: `Sin snapshots USD en ${months}m`,
      tone: "muted",
    };
  }
  const baseLabel =
    stats.valuedCount < stats.rawExpenseCount
      ? `Base ${stats.valuedCount}/${stats.rawExpenseCount}m val.`
      : `Base ${stats.valuedCount}m`;
  return {
    value: formatCents(stats.avgCents, currency),
    hint: `${baseLabel} · Pico ${formatCents(stats.peakCents, currency)}`,
    tone: "neutral",
  };
}

function buildExpensesVsAverageKpi(
  summary: MonthlySummary,
  stats: ExpenseWindowStats,
  currency: CurrencyCode,
  isCategoryFiltered: boolean,
): AnalyticsKpiValue {
  const currentExpenseCents = getSummaryExpenseCents(summary, currency);
  if (currentExpenseCents === null) {
    return {
      value: "Sin cotización",
      hint: "Sin cotización en este mes",
      tone: "muted",
    };
  }
  if (stats.avgCents === null) {
    return {
      value: "—",
      hint:
        stats.rawExpenseCount > 0
          ? "Sin snapshots USD en el período"
          : "Sin historial para comparar",
      tone: "muted",
    };
  }
  if (currentExpenseCents === 0n) {
    return {
      value: "—",
      hint: isCategoryFiltered ? "Sin gastos del rubro en este mes" : "Sin egresos en este mes",
      tone: "muted",
    };
  }
  if (stats.valuedCount < 2) {
    return {
      value: "—",
      hint: "Requiere al menos 2m con gastos",
      tone: "muted",
    };
  }

  const diffCents = currentExpenseCents - stats.avgCents;
  const deltaPct = roundPercentage(diffCents, stats.avgCents);
  const pctSign = deltaPct > 0n ? "+" : "";
  const diffPrefix = diffCents > 0n ? "+" : diffCents < 0n ? "-" : "";

  return {
    value: `${pctSign}${deltaPct}%`,
    hint:
      diffCents === 0n
        ? `En línea con el prom. (${stats.valuedCount}m)`
        : `${diffPrefix}${formatCents(absBigInt(diffCents), currency)} vs prom. (${stats.valuedCount}m)`,
    tone: diffCents <= 0n ? "positive" : "negative",
  };
}

/** Build the 4 strategic Analytics KPIs strictly in `bigint` cents without duplicating Home KPIs. */
export function buildAnalyticsKpis(
  summary: MonthlySummary | undefined,
  evolution: MonthlyEvolution | undefined,
  currency: CurrencyCode,
  months: number,
  isCategoryFiltered = false,
): AnalyticsKpis {
  const expenseStats = evolution ? computeAverageExpensesStats(evolution, currency) : null;

  return {
    accumulatedPrimary:
      evolution && expenseStats
        ? isCategoryFiltered
          ? buildAccumulatedCategorySpendKpi(evolution, expenseStats, currency, months)
          : buildAccumulatedSavingsKpi(evolution, currency, months)
        : null,
    committedRatio: summary ? buildCommittedRatioKpi(summary, isCategoryFiltered) : null,
    expensesVsAverage:
      summary && expenseStats
        ? buildExpensesVsAverageKpi(summary, expenseStats, currency, isCategoryFiltered)
        : null,
    averageLivingCost: expenseStats
      ? buildAverageLivingCostKpi(expenseStats, currency, months)
      : null,
    averageExpenseCents: expenseStats?.avgCents ?? null,
  };
}
