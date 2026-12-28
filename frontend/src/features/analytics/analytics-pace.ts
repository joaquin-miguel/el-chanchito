import type { MonthlySummary } from "@/features/analytics/api";
import {
  centsToChartNumber,
  convertArsCentsToUsdCents,
  divRoundHalfUp,
} from "@/features/analytics/chart-format";
import {
  formatShortDisplayDate,
  formatYearMonthDayIso,
  getDaysInMonth,
  parseIsoDayOfMonth,
  toMonthIndex,
  type YearMonth,
} from "@/shared/lib/dates";
import { formatCents, parseAmountToCents, type CurrencyCode } from "@/shared/lib/money";

export type PaceScopeMode = "total" | "variables";

export interface PaceExpensePoint {
  fecha: string;
  monto: string;
}

export interface PaceGlobalBudgetCap {
  moneda: CurrencyCode;
  tope_ars_eq: string | null;
  tope_usd_eq: string | null;
}

export interface DailyPaceDatum {
  day: number;
  dayLabel: string;
  isoDate: string;
  dailySpendDisplayCents: bigint;
  dailyCount: number;
  actualDisplayCents: bigint | null;
  projectedDisplayCents: bigint | null;
  idealDisplayCents: bigint | null;
  actualPlot: number | null;
  projectedPlot: number | null;
  idealPlot: number | null;
}

export interface PaceSummaryKpi {
  label: string;
  value: string;
  hint: string;
  toneClass?: string;
}

export interface PaceAnalysis {
  monthRelation: "past" | "current" | "future";
  daysInMonth: number;
  elapsedDays: number;
  displayCurrency: CurrencyCode;
  usdFallbackToArs: boolean;
  hasUnvaluedCommittedUsd: boolean;
  totalVariablesDisplayCents: bigint;
  expensesCount: number;
  dailyAvgDisplayCents: bigint | null;
  peakDayIso: string | null;
  peakDayDisplayCents: bigint;
  peakDayCount: number;
  projectedEndDisplayCents: bigint | null;
  actualEndDisplayCents: bigint | null;
  committedDisplayCents: bigint | null;
  capDisplayCents: bigint | null;
  capLabel: string | null;
  projectedExceedsCap: boolean;
  hasIdealLine: boolean;
  hasProjectionLine: boolean;
  chartData: DailyPaceDatum[];
  isEmpty: boolean;
}

/**
 * Compute daily cumulative spending, month-end linear projection (variables only, matching
 * `budgets/domain.py`), and budget cap comparisons strictly in `bigint` cents.
 */
export function buildPaceAnalysis(
  selectedMonth: YearMonth,
  currentMonth: YearMonth,
  todayIsoDate: string,
  expenses: readonly PaceExpensePoint[],
  summary: MonthlySummary | undefined,
  globalBudgetCap: PaceGlobalBudgetCap | null,
  currency: CurrencyCode,
  scopeMode: PaceScopeMode,
): PaceAnalysis {
  const daysInMonth = getDaysInMonth(selectedMonth);
  const selectedIdx = toMonthIndex(selectedMonth);
  const currentIdx = toMonthIndex(currentMonth);
  const monthRelation: "past" | "current" | "future" =
    selectedIdx === currentIdx ? "current" : selectedIdx < currentIdx ? "past" : "future";

  const parsedTodayDay = parseIsoDayOfMonth(todayIsoDate) ?? 1;
  const elapsedDays =
    monthRelation === "current"
      ? Math.min(Math.max(parsedTodayDay, 1), daysInMonth)
      : monthRelation === "past"
        ? daysInMonth
        : 0;

  const effectiveRate = summary?.cotizacion_usd ?? null;
  const canDisplayInUsd = currency === "USD" && effectiveRate !== null;
  const displayCurrency: CurrencyCode = canDisplayInUsd ? "USD" : "ARS";
  const usdFallbackToArs = currency === "USD" && !canDisplayInUsd;

  const toDisplay = (arsCents: bigint): bigint =>
    canDisplayInUsd && effectiveRate !== null
      ? (convertArsCentsToUsdCents(arsCents, effectiveRate) ?? arsCents)
      : arsCents;

  const hasUnvaluedCommittedUsd =
    summary !== undefined &&
    summary.cotizacion_usd === null &&
    (parseAmountToCents(summary.gastos_fijos_usd) > 0n ||
      parseAmountToCents(summary.cuotas_usd) > 0n);

  // Compute committed base (`fijos + cuotas`) strictly consistent with `summary.total_egresos_ars_eq`.
  const committedArsCents: bigint | null =
    summary === undefined || hasUnvaluedCommittedUsd
      ? null
      : summary.total_egresos_ars_eq !== null
        ? parseAmountToCents(summary.total_egresos_ars_eq) -
          parseAmountToCents(summary.gastos_variables_ars)
        : parseAmountToCents(summary.gastos_fijos_ars) + parseAmountToCents(summary.cuotas_ars);

  const committedDisplayCents =
    committedArsCents !== null ? toDisplay(committedArsCents) : null;

  // Aggregate variable expenses by calendar day (`1..daysInMonth`).
  const dailyArs = new Array<bigint>(daysInMonth + 1).fill(0n);
  const dailyCounts = new Array<number>(daysInMonth + 1).fill(0);
  let totalVariablesArs = 0n;
  let maxExpenseDay = 0;

  for (const expense of expenses) {
    const day = parseIsoDayOfMonth(expense.fecha);
    if (day === null || day < 1 || day > daysInMonth) continue;
    const cents = parseAmountToCents(expense.monto);
    dailyArs[day] += cents;
    dailyCounts[day] += 1;
    totalVariablesArs += cents;
    if (day > maxExpenseDay) {
      maxExpenseDay = day;
    }
  }

  let peakDay: number | null = null;
  let peakDayArs = 0n;
  let peakDayCount = 0;
  for (let day = 1; day <= daysInMonth; day += 1) {
    if (dailyArs[day] > peakDayArs) {
      peakDayArs = dailyArs[day];
      peakDay = day;
      peakDayCount = dailyCounts[day];
    }
  }

  const baseArsCents: bigint | null = scopeMode === "variables" ? 0n : committedArsCents;
  const baseDisplayCents: bigint | null = scopeMode === "variables" ? 0n : committedDisplayCents;

  // Read authoritative `tope_usd_eq` / `tope_ars_eq` directly to avoid USD -> ARS -> USD rounding drift.
  const rawGlobalCapStr =
    globalBudgetCap === null
      ? null
      : displayCurrency === "USD"
        ? globalBudgetCap.tope_usd_eq
        : globalBudgetCap.tope_ars_eq;
  const globalCapDisplayCents =
    rawGlobalCapStr !== null ? parseAmountToCents(rawGlobalCapStr) : null;

  let capDisplayCents: bigint | null = null;
  let capLabel: string | null = null;
  if (globalCapDisplayCents !== null && globalCapDisplayCents > 0n) {
    if (scopeMode === "total") {
      capDisplayCents = globalCapDisplayCents;
      capLabel = `Tope global: ${formatCents(capDisplayCents, displayCurrency)}`;
    } else if (committedDisplayCents !== null && globalCapDisplayCents > committedDisplayCents) {
      capDisplayCents = globalCapDisplayCents - committedDisplayCents;
      capLabel = `Margen variables: ${formatCents(capDisplayCents, displayCurrency)}`;
    }
  }

  const actualCutoffDay =
    monthRelation === "past"
      ? daysInMonth
      : monthRelation === "current"
        ? Math.max(elapsedDays, maxExpenseDay)
        : maxExpenseDay;

  const projectedEndVarsArs: bigint | null =
    monthRelation === "current" && elapsedDays > 0
      ? divRoundHalfUp(totalVariablesArs * BigInt(daysInMonth), BigInt(elapsedDays))
      : null;
  const projectedEndArs: bigint | null =
    projectedEndVarsArs !== null && baseArsCents !== null
      ? baseArsCents +
        (projectedEndVarsArs > totalVariablesArs ? projectedEndVarsArs : totalVariablesArs)
      : null;
  const projectedEndDisplayCents = projectedEndArs !== null ? toDisplay(projectedEndArs) : null;

  const canPlotSeries = baseArsCents !== null && baseDisplayCents !== null;
  const hasIdealLine =
    canPlotSeries && capDisplayCents !== null && capDisplayCents > baseDisplayCents;
  const hasProjectionLine =
    canPlotSeries &&
    monthRelation === "current" &&
    actualCutoffDay < daysInMonth &&
    projectedEndArs !== null &&
    totalVariablesArs > 0n;

  const chartData: DailyPaceDatum[] = [];
  let runningVarsArs = 0n;
  const targetProjVarsArs =
    projectedEndVarsArs !== null && projectedEndVarsArs > totalVariablesArs
      ? projectedEndVarsArs
      : totalVariablesArs;
  const remainingProjDays = daysInMonth - actualCutoffDay;

  for (let day = 1; day <= daysInMonth; day += 1) {
    runningVarsArs += dailyArs[day];
    const isWithinActual = canPlotSeries && actualCutoffDay > 0 && day <= actualCutoffDay;
    const actualArs =
      isWithinActual && baseArsCents !== null ? baseArsCents + runningVarsArs : null;

    let projectedArs: bigint | null = null;
    if (hasProjectionLine && baseArsCents !== null && day >= actualCutoffDay) {
      if (day === actualCutoffDay) {
        projectedArs = actualArs;
      } else if (maxExpenseDay <= elapsedDays) {
        projectedArs =
          baseArsCents + divRoundHalfUp(totalVariablesArs * BigInt(day), BigInt(elapsedDays));
      } else if (remainingProjDays > 0) {
        const step = BigInt(day - actualCutoffDay);
        projectedArs =
          baseArsCents +
          totalVariablesArs +
          divRoundHalfUp(
            (targetProjVarsArs - totalVariablesArs) * step,
            BigInt(remainingProjDays),
          );
      }
    }

    // Interpolate the ideal pace directly in `displayCurrency` so day N lands on `capDisplayCents`.
    const idealDisplay =
      hasIdealLine && capDisplayCents !== null && baseDisplayCents !== null
        ? baseDisplayCents +
          divRoundHalfUp(
            (capDisplayCents - baseDisplayCents) * BigInt(day),
            BigInt(daysInMonth),
          )
        : null;

    const actualDisplay = actualArs !== null ? toDisplay(actualArs) : null;
    const projectedDisplay = projectedArs !== null ? toDisplay(projectedArs) : null;

    chartData.push({
      day,
      dayLabel: String(day),
      isoDate: formatYearMonthDayIso(selectedMonth, day),
      dailySpendDisplayCents: toDisplay(dailyArs[day]),
      dailyCount: dailyCounts[day],
      actualDisplayCents: actualDisplay,
      projectedDisplayCents: projectedDisplay,
      idealDisplayCents: idealDisplay,
      actualPlot: centsToChartNumber(actualDisplay),
      projectedPlot: centsToChartNumber(projectedDisplay),
      idealPlot: centsToChartNumber(idealDisplay),
    });
  }

  const dailyAvgArs =
    elapsedDays > 0 ? divRoundHalfUp(totalVariablesArs, BigInt(elapsedDays)) : null;
  const actualEndArs = baseArsCents !== null ? baseArsCents + totalVariablesArs : null;
  const actualEndDisplayCents = actualEndArs !== null ? toDisplay(actualEndArs) : null;

  // Single authoritative comparison in `displayCurrency` keeps chart projection tone and KPI 3 aligned.
  const projectedExceedsCap =
    capDisplayCents !== null &&
    projectedEndDisplayCents !== null &&
    projectedEndDisplayCents > capDisplayCents;

  const isEmpty =
    actualCutoffDay === 0 ||
    (scopeMode === "variables"
      ? totalVariablesArs === 0n
      : !hasUnvaluedCommittedUsd && totalVariablesArs === 0n && (committedArsCents ?? 0n) === 0n);

  return {
    monthRelation,
    daysInMonth,
    elapsedDays,
    displayCurrency,
    usdFallbackToArs,
    hasUnvaluedCommittedUsd,
    totalVariablesDisplayCents: toDisplay(totalVariablesArs),
    expensesCount: expenses.length,
    dailyAvgDisplayCents: dailyAvgArs !== null ? toDisplay(dailyAvgArs) : null,
    peakDayIso: peakDay !== null ? formatYearMonthDayIso(selectedMonth, peakDay) : null,
    peakDayDisplayCents: toDisplay(peakDayArs),
    peakDayCount,
    projectedEndDisplayCents,
    actualEndDisplayCents,
    committedDisplayCents,
    capDisplayCents,
    capLabel,
    projectedExceedsCap,
    hasIdealLine,
    hasProjectionLine,
    chartData,
    isEmpty,
  };
}

/** Build the 3rd pace KPI (month-end projection, closed total, or future preloaded/committed total). */
export function buildClosingPaceKpi(
  pace: PaceAnalysis,
  scopeMode: PaceScopeMode,
): PaceSummaryKpi {
  const cur = pace.displayCurrency;
  if (scopeMode === "total" && pace.hasUnvaluedCommittedUsd) {
    return {
      label: pace.monthRelation === "current" ? "Cierre estimado" : "Total del mes",
      value: "Sin cotización",
      hint: "Falta TC USD para fijos/cuotas",
      toneClass: "text-muted-foreground",
    };
  }

  if (pace.monthRelation === "current") {
    const projected = pace.projectedEndDisplayCents;
    if (projected === null) {
      return {
        label: "Cierre estimado",
        value: "—",
        hint: "Cargando…",
        toneClass: "text-muted-foreground",
      };
    }

    let hint =
      scopeMode === "total" && pace.committedDisplayCents !== null
        ? `Base comprometida ${formatCents(pace.committedDisplayCents, cur)}`
        : `Proyección lineal a ${pace.daysInMonth} días`;
    let toneClass: string | undefined;

    if (pace.capDisplayCents !== null) {
      const diff = projected - pace.capDisplayCents;
      if (pace.projectedExceedsCap) {
        hint = `Superaría tope en ${formatCents(diff, cur)}`;
        toneClass = "text-expense";
      } else {
        hint = `Margen de ${formatCents(-diff, cur)} vs. tope`;
        toneClass = "text-income";
      }
    }

    return {
      label: scopeMode === "total" ? "Cierre estimado" : "Variables estimados",
      value: formatCents(projected, cur),
      hint,
      toneClass,
    };
  }

  if (pace.monthRelation === "future") {
    const hasPreloadedVars = pace.totalVariablesDisplayCents > 0n;
    if (scopeMode === "variables") {
      return {
        label: hasPreloadedVars ? "Variables precargados" : "Variables del mes",
        value: formatCents(pace.totalVariablesDisplayCents, cur),
        hint:
          pace.expensesCount > 0
            ? `${pace.expensesCount} ${pace.expensesCount === 1 ? "movimiento precargado" : "movimientos precargados"}`
            : "Mes futuro",
      };
    }

    // Reconcile KPI 3 with the burn-up curve when future variable expenses were preloaded.
    if (hasPreloadedVars && pace.actualEndDisplayCents !== null) {
      const hint =
        pace.committedDisplayCents !== null && pace.committedDisplayCents > 0n
          ? `Comprometido ${formatCents(pace.committedDisplayCents, cur)} + var. ${formatCents(pace.totalVariablesDisplayCents, cur)}`
          : `${pace.expensesCount} ${pace.expensesCount === 1 ? "gasto precargado" : "gastos precargados"}`;
      return {
        label: "Total precargado",
        value: formatCents(pace.actualEndDisplayCents, cur),
        hint,
      };
    }

    return {
      label: "Comprometido del mes",
      value:
        pace.committedDisplayCents !== null ? formatCents(pace.committedDisplayCents, cur) : "—",
      hint: "Fijos + cuotas vigentes",
    };
  }

  const total = pace.actualEndDisplayCents;
  if (total === null) {
    return {
      label: "Total del mes",
      value: "—",
      hint: "Sin datos",
      toneClass: "text-muted-foreground",
    };
  }

  let hint =
    scopeMode === "total" && pace.committedDisplayCents !== null
      ? `Comprometido ${formatCents(pace.committedDisplayCents, cur)}`
      : `${pace.expensesCount} ${pace.expensesCount === 1 ? "movimiento" : "movimientos"}`;
  let toneClass: string | undefined;

  if (pace.capDisplayCents !== null) {
    const diff = total - pace.capDisplayCents;
    if (diff > 0n) {
      hint = `Excedió tope en ${formatCents(diff, cur)}`;
      toneClass = "text-expense";
    } else {
      hint = `Cerró ${formatCents(-diff, cur)} bajo el tope`;
      toneClass = "text-income";
    }
  }

  return {
    label: scopeMode === "total" ? "Total del mes" : "Total variables",
    value: formatCents(total, cur),
    hint,
    toneClass,
  };
}

export function buildPaceDailyHints(pace: PaceAnalysis): { dailyRateHint: string; peakHint: string } {
  const countLabel = `${pace.expensesCount} ${pace.expensesCount === 1 ? "gasto" : "gastos"}`;
  const dailyRateHint =
    pace.monthRelation === "current"
      ? `Día ${pace.elapsedDays} de ${pace.daysInMonth} · ${countLabel}`
      : pace.monthRelation === "past"
        ? `Base ${pace.daysInMonth} días · ${countLabel}`
        : "Mes futuro";

  const peakHint =
    pace.peakDayIso !== null
      ? `${formatShortDisplayDate(pace.peakDayIso)} · ${pace.peakDayCount} ${pace.peakDayCount === 1 ? "gasto" : "gastos"}`
      : "Sin gastos variables";

  return { dailyRateHint, peakHint };
}
