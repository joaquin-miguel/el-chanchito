import type { MonthlyEvolution, MonthlyEvolutionPoint } from "@/features/analytics/api";
import {
  absBigInt,
  centsToChartNumber,
  convertArsCentsToUsdCents,
  divRoundHalfUp,
  toConsolidatedArsCents,
} from "@/features/analytics/chart-format";
import {
  formatShortIsoMonthLabel,
  formatYearMonthStartIso,
  shiftYearMonth,
  type YearMonth,
} from "@/shared/lib/dates";
import {
  convertUsdCentsToArsCents,
  formatCents,
  parseAmountToCents,
  type CurrencyCode,
} from "@/shared/lib/money";

export const FORECAST_HORIZON_MONTHS = 6;
export const FORECAST_HISTORY_MONTHS = 3;

export interface ForecastInstallmentItem {
  id_cuota: number;
  concepto: string;
  moneda: CurrencyCode;
  cant_cuotas: number;
  mes_primera_cuota: string;
  mes_ultima_cuota: string;
  cuota_actual: number | null;
  monto_cuota_actual: string | null;
}

export interface ForecastMonthDatum {
  mes: string;
  shortLabel: string;
  isNextMonth: boolean;
  fixedCents: bigint;
  installmentsCents: bigint;
  variablesAvgCents: bigint;
  committedCents: bigint;
  totalEstimatedCents: bigint;
  projectedSurplusCents: bigint | null;
  fixedPlot: number;
  installmentsPlot: number;
  variablesPlot: number;
  raw: MonthlyEvolutionPoint;
}

export interface ForecastInstallmentChangeEntry {
  id: number;
  concepto: string;
  moneda: CurrencyCode;
  cantCuotas: number;
  nativeCents: bigint;
  displayCents: bigint | null;
  badgeLabel: string;
}

export interface ForecastInstallmentChangeGroup {
  items: ForecastInstallmentChangeEntry[];
  arsCents: bigint;
  usdCents: bigint;
  displayTotalCents: bigint | null;
}

export interface NextMonthChangesSummary {
  starting: ForecastInstallmentChangeGroup;
  ending: ForecastInstallmentChangeGroup;
  netDisplayCents: bigint | null;
  netArsCents: bigint;
  netUsdCents: bigint;
  fixedDeltaDisplayCents: bigint | null;
}

export interface ForecastKpi {
  label: string;
  value: string;
  hint: string;
  toneClass?: string;
}

export interface ForecastAnalysis {
  displayCurrency: CurrencyCode;
  usdFallbackToArs: boolean;
  hasUnvaluedMixed: boolean;
  liveRate: string | null;
  variablesAvgCents: bigint;
  variablesActiveMonths: number;
  variablesLegendLabel: string;
  incomeAvgCents: bigint | null;
  incomePlot: number | null;
  incomeSource: "closed_avg" | "current_fallback" | "none";
  incomeBaseMonths: number;
  incomeRawMonths: number;
  incomeLegendLabel: string | null;
  unvaluedPastIncomeMonths: number;
  chartData: ForecastMonthDatum[];
  hasAnyForecastActivity: boolean;
  kpis: {
    nextCommitted: ForecastKpi;
    nextEstimatedSpend: ForecastKpi;
    nextProjectedSurplus: ForecastKpi;
  };
  changes: NextMonthChangesSummary;
}

interface ForecastCurrencyContext {
  displayCurrency: CurrencyCode;
  isPureUsdUnvalued: boolean;
  hasUnvaluedMixed: boolean;
  usdFallbackToArs: boolean;
  liveRate: string | null;
}

interface TrailingBaselines {
  variablesAvgArs: bigint;
  variablesAvgDisplay: bigint;
  variablesActiveMonths: number;
  variablesLegendLabel: string;
  incomeAvgDisplay: bigint | null;
  incomeSource: "closed_avg" | "current_fallback" | "none";
  incomeBaseMonths: number;
  incomeRawMonths: number;
  incomeLegendLabel: string | null;
  unvaluedPastIncomeMonths: number;
}

function formatSignedCents(cents: bigint, currency: CurrencyCode): string {
  if (cents === 0n) {
    return formatCents(0n, currency);
  }
  const sign = cents > 0n ? "+" : "-";
  return `${sign}${formatCents(absBigInt(cents), currency)}`;
}

/**
 * Split consolidated ARS commitments into `[fixed, installments]` reconciling to the exact
 * single-rounding total `(fijos_ars + cuotas_ars) + round((fijos_usd + cuotas_usd) * rate)`.
 */
function splitCommittedArs(
  point: MonthlyEvolutionPoint,
  rate: string | null,
): { fixed: bigint; installments: bigint; total: bigint } {
  const fixedArs = parseAmountToCents(point.gastos_fijos_ars);
  const fixedUsd = parseAmountToCents(point.gastos_fijos_usd);
  const instArs = parseAmountToCents(point.cuotas_ars);
  const instUsd = parseAmountToCents(point.cuotas_usd);

  const totalCommittedArsNative = fixedArs + instArs;
  const totalCommittedUsdNative = fixedUsd + instUsd;
  const totalCommittedArs =
    totalCommittedUsdNative > 0n && rate !== null
      ? totalCommittedArsNative + (convertUsdCentsToArsCents(totalCommittedUsdNative, rate) ?? 0n)
      : totalCommittedArsNative;

  const hasFixed = fixedArs > 0n || fixedUsd > 0n;
  const hasInst = instArs > 0n || instUsd > 0n;

  if (!hasFixed && !hasInst) {
    return { fixed: 0n, installments: 0n, total: 0n };
  }
  if (!hasFixed) {
    return { fixed: 0n, installments: totalCommittedArs, total: totalCommittedArs };
  }
  if (!hasInst) {
    return { fixed: totalCommittedArs, installments: 0n, total: totalCommittedArs };
  }

  const rawFixed =
    fixedArs +
    (fixedUsd > 0n && rate !== null ? (convertUsdCentsToArsCents(fixedUsd, rate) ?? 0n) : 0n);
  const fixed = rawFixed > totalCommittedArs ? totalCommittedArs : rawFixed;
  return { fixed, installments: totalCommittedArs - fixed, total: totalCommittedArs };
}

/** Convert `[fixed, installments, variables]` ARS buckets to USD keeping exact sum parity. */
function splitThreeBucketsToUsd(
  fixedArs: bigint,
  installmentsArs: bigint,
  variablesArs: bigint,
  rate: string,
): { fixed: bigint; installments: bigint; variables: bigint; total: bigint } {
  const totalArs = fixedArs + installmentsArs + variablesArs;
  const totalUsd = convertArsCentsToUsdCents(totalArs, rate) ?? 0n;
  const buckets: [bigint, bigint, bigint] = [
    fixedArs > 0n ? (convertArsCentsToUsdCents(fixedArs, rate) ?? 0n) : 0n,
    installmentsArs > 0n ? (convertArsCentsToUsdCents(installmentsArs, rate) ?? 0n) : 0n,
    variablesArs > 0n ? (convertArsCentsToUsdCents(variablesArs, rate) ?? 0n) : 0n,
  ];
  const residual = totalUsd - (buckets[0] + buckets[1] + buckets[2]);
  if (residual !== 0n) {
    const arsParts = [fixedArs, installmentsArs, variablesArs];
    let largestIdx = 0;
    if (arsParts[1] > arsParts[largestIdx]) largestIdx = 1;
    if (arsParts[2] > arsParts[largestIdx]) largestIdx = 2;
    buckets[largestIdx] += residual;
  }
  return {
    fixed: buckets[0],
    installments: buckets[1],
    variables: buckets[2],
    total: totalUsd,
  };
}

/** Resolve display currency strictly from the forward 6-month horizon + historical ARS variables. */
function resolveCurrencyContext(
  futurePoints: readonly MonthlyEvolutionPoint[],
  closedHistory: readonly MonthlyEvolutionPoint[],
  liveRate: string | null,
  requestedCurrency: CurrencyCode,
): ForecastCurrencyContext {
  let hasFutureArs = false;
  let hasFutureUsd = false;

  for (const point of futurePoints) {
    if (
      parseAmountToCents(point.gastos_fijos_ars) > 0n ||
      parseAmountToCents(point.cuotas_ars) > 0n
    ) {
      hasFutureArs = true;
    }
    if (
      parseAmountToCents(point.gastos_fijos_usd) > 0n ||
      parseAmountToCents(point.cuotas_usd) > 0n
    ) {
      hasFutureUsd = true;
    }
  }
  for (const point of closedHistory) {
    if (parseAmountToCents(point.gastos_variables_ars) > 0n) {
      hasFutureArs = true;
    }
  }

  const isPureUsdUnvalued = liveRate === null && hasFutureUsd && !hasFutureArs;
  const hasUnvaluedMixed = liveRate === null && hasFutureUsd && hasFutureArs;
  const canDisplayInUsd = (requestedCurrency === "USD" && liveRate !== null) || isPureUsdUnvalued;
  const displayCurrency: CurrencyCode = canDisplayInUsd ? "USD" : "ARS";
  const usdFallbackToArs = requestedCurrency === "USD" && !canDisplayInUsd && !hasUnvaluedMixed;

  return {
    displayCurrency,
    isPureUsdUnvalued,
    hasUnvaluedMixed,
    usdFallbackToArs,
    liveRate,
  };
}

/** Value one month's income directly in `displayCurrency` using its own closing FX rate. */
function resolvePointIncomeInCurrency(
  point: MonthlyEvolutionPoint,
  displayCurrency: CurrencyCode,
): { status: "empty" } | { status: "unvalued" } | { status: "valued"; cents: bigint } {
  const inArs = parseAmountToCents(point.ingresos_ars);
  const inUsd = parseAmountToCents(point.ingresos_usd);
  if (inArs === 0n && inUsd === 0n) {
    return { status: "empty" };
  }

  if (displayCurrency === "USD") {
    if (inArs === 0n) {
      return { status: "valued", cents: inUsd };
    }
    const arsAsUsd = convertArsCentsToUsdCents(inArs, point.cotizacion_usd);
    if (arsAsUsd === null) {
      return { status: "unvalued" };
    }
    return { status: "valued", cents: inUsd + arsAsUsd };
  }

  if (inUsd > 0n && point.cotizacion_usd === null) {
    return { status: "unvalued" };
  }
  return {
    status: "valued",
    cents: toConsolidatedArsCents(point.ingresos_ars, point.ingresos_usd, point.cotizacion_usd),
  };
}

function computeTrailingBaselines(
  closedHistory: readonly MonthlyEvolutionPoint[],
  currentPoint: MonthlyEvolutionPoint | null,
  currentMonthShort: string,
  ctx: ForecastCurrencyContext,
): TrailingBaselines {
  let varSumArs = 0n;
  let varActiveMonths = 0;
  for (const point of closedHistory) {
    const vars = parseAmountToCents(point.gastos_variables_ars);
    if (vars > 0n) {
      varSumArs += vars;
      varActiveMonths += 1;
    }
  }
  const variablesAvgArs =
    varActiveMonths > 0 ? divRoundHalfUp(varSumArs, BigInt(varActiveMonths)) : 0n;
  const variablesAvgDisplay = ctx.isPureUsdUnvalued
    ? 0n
    : ctx.displayCurrency === "USD" && ctx.liveRate !== null
      ? (convertArsCentsToUsdCents(variablesAvgArs, ctx.liveRate) ?? 0n)
      : variablesAvgArs;
  const variablesLegendLabel =
    varActiveMonths > 0 ? `Variables prom. (${varActiveMonths}m)` : "Variables prom. (sin historial)";

  let incomeSum = 0n;
  let incomeValuedMonths = 0;
  let incomeRawMonths = 0;
  let unvaluedPastIncomeMonths = 0;

  for (const point of closedHistory) {
    const resolved = resolvePointIncomeInCurrency(point, ctx.displayCurrency);
    if (resolved.status === "empty") continue;
    incomeRawMonths += 1;
    if (resolved.status === "unvalued") {
      unvaluedPastIncomeMonths += 1;
      continue;
    }
    incomeSum += resolved.cents;
    incomeValuedMonths += 1;
  }

  let incomeSource: "closed_avg" | "current_fallback" | "none" = "none";
  let incomeAvgDisplay: bigint | null = null;
  let incomeBaseMonths = 0;

  if (!ctx.hasUnvaluedMixed) {
    if (incomeValuedMonths > 0) {
      incomeSource = "closed_avg";
      incomeAvgDisplay = divRoundHalfUp(incomeSum, BigInt(incomeValuedMonths));
      incomeBaseMonths = incomeValuedMonths;
    } else if (currentPoint !== null) {
      const currentResolved = resolvePointIncomeInCurrency(currentPoint, ctx.displayCurrency);
      if (currentResolved.status === "valued") {
        incomeSource = "current_fallback";
        incomeAvgDisplay = currentResolved.cents;
        incomeBaseMonths = 1;
      }
    }
  }

  const incomeLegendLabel =
    incomeAvgDisplay === null
      ? null
      : incomeSource === "current_fallback"
        ? `Ingreso ${currentMonthShort}: ${formatCents(incomeAvgDisplay, ctx.displayCurrency)}`
        : incomeValuedMonths < incomeRawMonths
          ? `Ingreso prom. (${incomeValuedMonths}/${incomeRawMonths}m val.): ${formatCents(incomeAvgDisplay, ctx.displayCurrency)}`
          : `Ingreso prom. (${incomeBaseMonths}m): ${formatCents(incomeAvgDisplay, ctx.displayCurrency)}`;

  return {
    variablesAvgArs,
    variablesAvgDisplay,
    variablesActiveMonths: varActiveMonths,
    variablesLegendLabel,
    incomeAvgDisplay,
    incomeSource,
    incomeBaseMonths,
    incomeRawMonths,
    incomeLegendLabel,
    unvaluedPastIncomeMonths,
  };
}

function resolveCurrentMonthCommitments(
  currentPoint: MonthlyEvolutionPoint | null,
  ctx: ForecastCurrencyContext,
): { fixedCents: bigint; committedCents: bigint } | null {
  if (currentPoint === null || ctx.hasUnvaluedMixed) {
    return null;
  }

  const fixedArs = parseAmountToCents(currentPoint.gastos_fijos_ars);
  const fixedUsd = parseAmountToCents(currentPoint.gastos_fijos_usd);
  const instArs = parseAmountToCents(currentPoint.cuotas_ars);
  const instUsd = parseAmountToCents(currentPoint.cuotas_usd);
  const hasUsd = fixedUsd > 0n || instUsd > 0n;
  const hasArs = fixedArs > 0n || instArs > 0n;

  if (ctx.isPureUsdUnvalued) {
    if (hasArs) return null;
    return { fixedCents: fixedUsd, committedCents: fixedUsd + instUsd };
  }

  if (hasUsd && ctx.liveRate === null) {
    return null;
  }

  const ars = splitCommittedArs(currentPoint, ctx.liveRate);
  if (ctx.displayCurrency === "USD" && ctx.liveRate !== null) {
    const usd = splitThreeBucketsToUsd(ars.fixed, ars.installments, 0n, ctx.liveRate);
    return { fixedCents: usd.fixed, committedCents: usd.fixed + usd.installments };
  }
  return { fixedCents: ars.fixed, committedCents: ars.total };
}

function buildForecastSeries(
  futurePoints: readonly MonthlyEvolutionPoint[],
  nextMonthIso: string,
  baselines: TrailingBaselines,
  ctx: ForecastCurrencyContext,
): ForecastMonthDatum[] {
  if (ctx.hasUnvaluedMixed) {
    return [];
  }

  return futurePoints.map((point) => {
    let fixedDisplay: bigint;
    let instDisplay: bigint;
    let varDisplay: bigint;
    let totalDisplay: bigint;

    if (ctx.isPureUsdUnvalued) {
      fixedDisplay = parseAmountToCents(point.gastos_fijos_usd);
      instDisplay = parseAmountToCents(point.cuotas_usd);
      varDisplay = 0n;
      totalDisplay = fixedDisplay + instDisplay;
    } else {
      const committedArs = splitCommittedArs(point, ctx.liveRate);
      if (ctx.displayCurrency === "USD" && ctx.liveRate !== null) {
        const usd = splitThreeBucketsToUsd(
          committedArs.fixed,
          committedArs.installments,
          baselines.variablesAvgArs,
          ctx.liveRate,
        );
        fixedDisplay = usd.fixed;
        instDisplay = usd.installments;
        varDisplay = usd.variables;
        totalDisplay = usd.total;
      } else {
        fixedDisplay = committedArs.fixed;
        instDisplay = committedArs.installments;
        varDisplay = baselines.variablesAvgArs;
        totalDisplay = committedArs.total + baselines.variablesAvgArs;
      }
    }

    const committedDisplay = fixedDisplay + instDisplay;
    const projectedSurplus =
      baselines.incomeAvgDisplay !== null ? baselines.incomeAvgDisplay - totalDisplay : null;

    return {
      mes: point.mes,
      shortLabel: formatShortIsoMonthLabel(point.mes),
      isNextMonth: point.mes === nextMonthIso,
      fixedCents: fixedDisplay,
      installmentsCents: instDisplay,
      variablesAvgCents: varDisplay,
      committedCents: committedDisplay,
      totalEstimatedCents: totalDisplay,
      projectedSurplusCents: projectedSurplus,
      fixedPlot: centsToChartNumber(fixedDisplay) ?? 0,
      installmentsPlot: centsToChartNumber(instDisplay) ?? 0,
      variablesPlot: centsToChartNumber(varDisplay) ?? 0,
      raw: point,
    };
  });
}

function buildForecastKpis(
  nextDatum: ForecastMonthDatum | null,
  currentCommittedDisplay: bigint | null,
  baselines: TrailingBaselines,
  ctx: ForecastCurrencyContext,
  currentMonthShort: string,
  nextMonthShort: string,
): ForecastAnalysis["kpis"] {
  const cur = ctx.displayCurrency;
  const committedLabel = `Comprometido (${nextMonthShort})`;
  const spendLabel = `Gasto estimado (${nextMonthShort})`;
  const surplusLabel = `Sobrante proyectado (${nextMonthShort})`;

  if (ctx.hasUnvaluedMixed) {
    const unvalued = (label: string): ForecastKpi => ({
      label,
      value: "Sin cotización",
      hint: "Falta TC USD para consolidar",
      toneClass: "text-muted-foreground",
    });
    return {
      nextCommitted: unvalued(committedLabel),
      nextEstimatedSpend: unvalued(spendLabel),
      nextProjectedSurplus: unvalued(surplusLabel),
    };
  }

  if (!nextDatum) {
    const empty = (label: string): ForecastKpi => ({
      label,
      value: "—",
      hint: "Sin datos",
      toneClass: "text-muted-foreground",
    });
    return {
      nextCommitted: empty(committedLabel),
      nextEstimatedSpend: empty(spendLabel),
      nextProjectedSurplus: empty(surplusLabel),
    };
  }

  const delta =
    currentCommittedDisplay !== null ? nextDatum.committedCents - currentCommittedDisplay : null;
  const nextCommitted: ForecastKpi = {
    label: committedLabel,
    value: formatCents(nextDatum.committedCents, cur),
    hint:
      delta === null
        ? `Fijos ${formatCents(nextDatum.fixedCents, cur)} · Cuotas ${formatCents(nextDatum.installmentsCents, cur)}`
        : delta === 0n
          ? `Igual que ${currentMonthShort}`
          : `${formatSignedCents(delta, cur)} vs. ${currentMonthShort}`,
  };

  const nextEstimatedSpend: ForecastKpi = {
    label: spendLabel,
    value: formatCents(nextDatum.totalEstimatedCents, cur),
    hint:
      baselines.variablesActiveMonths > 0
        ? `Incluye var. prom. (${baselines.variablesActiveMonths}m): ${formatCents(nextDatum.variablesAvgCents, cur)}`
        : "Solo fijos + cuotas (sin historial de variables)",
  };

  let nextProjectedSurplus: ForecastKpi;
  if (nextDatum.projectedSurplusCents === null || baselines.incomeAvgDisplay === null) {
    nextProjectedSurplus = {
      label: surplusLabel,
      value: "—",
      hint:
        baselines.unvaluedPastIncomeMonths > 0
          ? "Sin cotización para valuar ingresos"
          : "Sin ingresos de referencia",
      toneClass: "text-muted-foreground",
    };
  } else {
    const incomeBaseText =
      baselines.incomeSource === "current_fallback"
        ? `Base ingreso ${currentMonthShort}`
        : `Base ingreso prom. (${baselines.incomeBaseMonths}m)`;
    nextProjectedSurplus = {
      label: surplusLabel,
      value: formatCents(nextDatum.projectedSurplusCents, cur),
      hint: `${incomeBaseText}: ${formatCents(baselines.incomeAvgDisplay, cur)}`,
      toneClass: nextDatum.projectedSurplusCents >= 0n ? "text-income" : "text-expense",
    };
  }

  return { nextCommitted, nextEstimatedSpend, nextProjectedSurplus };
}

function toDisplayAmountFromNative(
  nativeCents: bigint,
  nativeCurrency: CurrencyCode,
  displayCurrency: CurrencyCode,
  rate: string | null,
): bigint | null {
  if (nativeCurrency === displayCurrency) {
    return nativeCents;
  }
  if (rate === null) {
    return null;
  }
  if (nativeCurrency === "USD" && displayCurrency === "ARS") {
    return convertUsdCentsToArsCents(nativeCents, rate);
  }
  return convertArsCentsToUsdCents(nativeCents, rate);
}

function buildInstallmentChangeGroup(
  items: readonly ForecastInstallmentItem[],
  kind: "starting" | "ending",
  displayCurrency: CurrencyCode,
  liveRate: string | null,
): ForecastInstallmentChangeGroup {
  let arsCents = 0n;
  let usdCents = 0n;

  const entries: ForecastInstallmentChangeEntry[] = [];
  for (const item of items) {
    if (item.monto_cuota_actual === null) continue;
    const nativeCents = parseAmountToCents(item.monto_cuota_actual);
    if (item.moneda === "USD") {
      usdCents += nativeCents;
    } else {
      arsCents += nativeCents;
    }
    const badgeLabel =
      item.cant_cuotas === 1
        ? "Cuota única"
        : kind === "starting"
          ? `Cuota 1/${item.cant_cuotas}`
          : `Última (${item.cant_cuotas}/${item.cant_cuotas})`;

    entries.push({
      id: item.id_cuota,
      concepto: item.concepto,
      moneda: item.moneda,
      cantCuotas: item.cant_cuotas,
      nativeCents,
      displayCents: toDisplayAmountFromNative(nativeCents, item.moneda, displayCurrency, liveRate),
      badgeLabel,
    });
  }

  entries.sort((a, b) => {
    if (a.displayCents !== null && b.displayCents !== null && a.displayCents !== b.displayCents) {
      return b.displayCents > a.displayCents ? 1 : -1;
    }
    if (a.moneda === b.moneda && a.nativeCents !== b.nativeCents) {
      return b.nativeCents > a.nativeCents ? 1 : -1;
    }
    return a.concepto.localeCompare(b.concepto, "es");
  });

  let displayTotalCents: bigint | null = null;
  if (displayCurrency === "ARS") {
    if (usdCents === 0n) {
      displayTotalCents = arsCents;
    } else if (liveRate !== null) {
      displayTotalCents = arsCents + (convertUsdCentsToArsCents(usdCents, liveRate) ?? 0n);
    }
  } else if (arsCents === 0n) {
    displayTotalCents = usdCents;
  } else if (liveRate !== null) {
    const totalArs = arsCents + (convertUsdCentsToArsCents(usdCents, liveRate) ?? 0n);
    displayTotalCents = convertArsCentsToUsdCents(totalArs, liveRate);
  }

  return {
    items: entries,
    arsCents,
    usdCents,
    displayTotalCents,
  };
}

function buildNextMonthChanges(
  currentMonthInstallments: readonly ForecastInstallmentItem[],
  nextMonthInstallments: readonly ForecastInstallmentItem[],
  currentMonthIso: string,
  nextMonthIso: string,
  nextFixedDisplay: bigint | null,
  currentFixedDisplay: bigint | null,
  ctx: ForecastCurrencyContext,
): NextMonthChangesSummary {
  const startingRaw = nextMonthInstallments.filter(
    (item) => item.mes_primera_cuota === nextMonthIso && item.monto_cuota_actual !== null,
  );
  const endingRaw = currentMonthInstallments.filter(
    (item) => item.mes_ultima_cuota === currentMonthIso && item.monto_cuota_actual !== null,
  );

  const starting = buildInstallmentChangeGroup(
    startingRaw,
    "starting",
    ctx.displayCurrency,
    ctx.liveRate,
  );
  const ending = buildInstallmentChangeGroup(
    endingRaw,
    "ending",
    ctx.displayCurrency,
    ctx.liveRate,
  );

  const netDisplayCents =
    starting.displayTotalCents !== null && ending.displayTotalCents !== null
      ? starting.displayTotalCents - ending.displayTotalCents
      : null;

  const fixedDeltaDisplayCents =
    nextFixedDisplay !== null && currentFixedDisplay !== null
      ? nextFixedDisplay - currentFixedDisplay
      : null;

  return {
    starting,
    ending,
    netDisplayCents,
    netArsCents: starting.arsCents - ending.arsCents,
    netUsdCents: starting.usdCents - ending.usdCents,
    fixedDeltaDisplayCents,
  };
}

/**
 * Compute the 6-month cashflow forecast (`M+1..M+6`), 3-month closed trailing averages
 * (`M-3..M-1`), next-month KPIs, and installment delta strictly in `bigint` cents.
 */
export function buildForecastAnalysis(
  evolution: MonthlyEvolution | undefined,
  currentMonth: YearMonth,
  currentMonthInstallments: readonly ForecastInstallmentItem[],
  nextMonthInstallments: readonly ForecastInstallmentItem[],
  currency: CurrencyCode,
): ForecastAnalysis {
  const currentMonthIso = formatYearMonthStartIso(currentMonth);
  const nextMonthIso = formatYearMonthStartIso(shiftYearMonth(currentMonth, 1));
  const currentMonthShort = formatShortIsoMonthLabel(currentMonthIso);
  const nextMonthShort = formatShortIsoMonthLabel(nextMonthIso);

  const allPoints = evolution?.items ?? [];
  const closedHistory = allPoints
    .filter((point) => point.mes < currentMonthIso)
    .slice(-FORECAST_HISTORY_MONTHS);
  const currentPoint = allPoints.find((point) => point.mes === currentMonthIso) ?? null;
  const futurePoints = allPoints
    .filter((point) => point.mes > currentMonthIso)
    .slice(0, FORECAST_HORIZON_MONTHS);

  const liveRate = futurePoints[0]?.cotizacion_usd ?? currentPoint?.cotizacion_usd ?? null;
  const ctx = resolveCurrencyContext(futurePoints, closedHistory, liveRate, currency);
  const baselines = computeTrailingBaselines(closedHistory, currentPoint, currentMonthShort, ctx);
  const chartData = buildForecastSeries(futurePoints, nextMonthIso, baselines, ctx);
  const currentCommitments = resolveCurrentMonthCommitments(currentPoint, ctx);
  const nextDatum = chartData[0] ?? null;

  return {
    displayCurrency: ctx.displayCurrency,
    usdFallbackToArs: ctx.usdFallbackToArs,
    hasUnvaluedMixed: ctx.hasUnvaluedMixed,
    liveRate: ctx.liveRate,
    variablesAvgCents: baselines.variablesAvgDisplay,
    variablesActiveMonths: baselines.variablesActiveMonths,
    variablesLegendLabel: baselines.variablesLegendLabel,
    incomeAvgCents: baselines.incomeAvgDisplay,
    incomePlot: centsToChartNumber(baselines.incomeAvgDisplay),
    incomeSource: baselines.incomeSource,
    incomeBaseMonths: baselines.incomeBaseMonths,
    incomeRawMonths: baselines.incomeRawMonths,
    incomeLegendLabel: baselines.incomeLegendLabel,
    unvaluedPastIncomeMonths: baselines.unvaluedPastIncomeMonths,
    chartData,
    hasAnyForecastActivity:
      chartData.some((datum) => datum.totalEstimatedCents > 0n) ||
      baselines.incomeAvgDisplay !== null,
    kpis: buildForecastKpis(
      nextDatum,
      currentCommitments?.committedCents ?? null,
      baselines,
      ctx,
      currentMonthShort,
      nextMonthShort,
    ),
    changes: buildNextMonthChanges(
      currentMonthInstallments,
      nextMonthInstallments,
      currentMonthIso,
      nextMonthIso,
      nextDatum?.fixedCents ?? null,
      currentCommitments?.fixedCents ?? null,
      ctx,
    ),
  };
}
