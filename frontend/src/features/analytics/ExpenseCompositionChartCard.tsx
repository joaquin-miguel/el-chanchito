import { useMemo, useState } from "react";
import { Layers } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import type { MonthlyEvolution, MonthlyEvolutionPoint } from "@/features/analytics/api";
import { ChartCard, ChartTooltipBox, type TooltipRow } from "@/features/analytics/ChartCard";
import {
  centsToChartNumber,
  convertArsCentsToUsdCents,
  divRoundHalfUp,
  formatCompactAxisTick,
  formatTenthsPercent,
  REFERENCE_DOLLAR_LABELS,
  resolveChartClickIndex,
  toConsolidatedArsCents,
} from "@/features/analytics/chart-format";
import { SegmentedToggle } from "@/shared/components/SegmentedToggle";
import {
  formatIsoMonthLabel,
  formatShortIsoMonthLabel,
  parseIsoYearMonth,
  type YearMonth,
} from "@/shared/lib/dates";
import {
  convertUsdCentsToArsCents,
  formatCents,
  formatMoney,
  formatRate,
  parseAmountToCents,
  type CurrencyCode,
} from "@/shared/lib/money";

type CompositionMode = "amounts" | "percent";

const MODE_OPTIONS = [
  { value: "amounts" as const, label: "Montos" },
  { value: "percent" as const, label: "%" },
];

const SHARE_SCALE = 1_000n; // Tenths of a percent (`1000n === 100.0%`).

interface ExpenseCompositionChartCardProps {
  evolution: MonthlyEvolution | undefined;
  currency: CurrencyCode;
  months: number;
  selectedMonthIso: string;
  isLoading: boolean;
  isError: boolean;
  onSelectMonth: (month: YearMonth) => void;
}

interface CompositionDatum {
  mes: string;
  shortLabel: string;
  hasExpense: boolean;
  isUnvalued: boolean;
  isPureUsdUnvalued: boolean;
  displayCurrency: CurrencyCode;
  fixedCents: bigint | null;
  installmentsCents: bigint | null;
  variableCents: bigint | null;
  totalCents: bigint | null;
  fixedShareTenths: bigint | null;
  installmentsShareTenths: bigint | null;
  variableShareTenths: bigint | null;
  fixedPlot: number | null;
  installmentsPlot: number | null;
  variablePlot: number | null;
  raw: MonthlyEvolutionPoint;
}

/**
 * Split `[fixed, installments, variable]` into tenths of a percent (`0..1000`) whose sum equals
 * exact `1000n` (`100%`), assigning any 0.1% rounding residual to the largest active bucket.
 */
function computeExactShares(
  fixed: bigint,
  installments: bigint,
  variable: bigint,
): [bigint, bigint, bigint] {
  const total = fixed + installments + variable;
  if (total <= 0n) {
    return [0n, 0n, 0n];
  }
  const shares: [bigint, bigint, bigint] = [
    divRoundHalfUp(fixed * SHARE_SCALE, total),
    divRoundHalfUp(installments * SHARE_SCALE, total),
    divRoundHalfUp(variable * SHARE_SCALE, total),
  ];
  const residual = SHARE_SCALE - (shares[0] + shares[1] + shares[2]);
  if (residual !== 0n) {
    const parts = [fixed, installments, variable];
    let largestIdx = 0;
    if (parts[1] > parts[largestIdx]) largestIdx = 1;
    if (parts[2] > parts[largestIdx]) largestIdx = 2;
    shares[largestIdx] += residual;
  }
  return shares;
}

/**
 * Reconcile consolidated ARS cents across fixed, installments, and variables so their sum matches
 * exact `toConsolidatedArsCents(egresos_ars, egresos_usd, rate)` with zero 1-cent FX rounding drift.
 */
function splitConsolidatedArs(
  point: MonthlyEvolutionPoint,
): { fixed: bigint; installments: bigint; variable: bigint; total: bigint } {
  const fixedArs = parseAmountToCents(point.gastos_fijos_ars);
  const fixedUsd = parseAmountToCents(point.gastos_fijos_usd);
  const variableArs = parseAmountToCents(point.gastos_variables_ars);
  const instArs = parseAmountToCents(point.cuotas_ars);
  const instUsd = parseAmountToCents(point.cuotas_usd);
  const totalArsEq = toConsolidatedArsCents(
    point.egresos_ars,
    point.egresos_usd,
    point.cotizacion_usd,
  );

  const hasFixed = fixedArs > 0n || fixedUsd > 0n;
  const hasInst = instArs > 0n || instUsd > 0n;
  const committedTotal = totalArsEq > variableArs ? totalArsEq - variableArs : 0n;

  let fixedEq = 0n;
  let instEq = 0n;
  if (!hasFixed && !hasInst) {
    fixedEq = 0n;
    instEq = 0n;
  } else if (!hasFixed) {
    instEq = committedTotal;
  } else if (!hasInst) {
    fixedEq = committedTotal;
  } else {
    const fixedUsdEq = convertUsdCentsToArsCents(fixedUsd, point.cotizacion_usd) ?? 0n;
    const rawFixedEq = fixedArs + fixedUsdEq;
    fixedEq = rawFixedEq > committedTotal ? committedTotal : rawFixedEq;
    instEq = committedTotal - fixedEq;
  }

  return { fixed: fixedEq, installments: instEq, variable: variableArs, total: totalArsEq };
}

/** Convert consolidated ARS buckets to USD cents while preserving exact bucket sum parity. */
function splitConvertedUsd(
  ars: { fixed: bigint; installments: bigint; variable: bigint; total: bigint },
  rate: string,
): { fixed: bigint; installments: bigint; variable: bigint; total: bigint } | null {
  const totalUsd = convertArsCentsToUsdCents(ars.total, rate);
  if (totalUsd === null) return null;

  const buckets: [bigint, bigint, bigint] = [
    ars.fixed > 0n ? (convertArsCentsToUsdCents(ars.fixed, rate) ?? 0n) : 0n,
    ars.installments > 0n ? (convertArsCentsToUsdCents(ars.installments, rate) ?? 0n) : 0n,
    ars.variable > 0n ? (convertArsCentsToUsdCents(ars.variable, rate) ?? 0n) : 0n,
  ];
  const residual = totalUsd - (buckets[0] + buckets[1] + buckets[2]);
  if (residual !== 0n) {
    const arsParts = [ars.fixed, ars.installments, ars.variable];
    let largestIdx = 0;
    if (arsParts[1] > arsParts[largestIdx]) largestIdx = 1;
    if (arsParts[2] > arsParts[largestIdx]) largestIdx = 2;
    buckets[largestIdx] += residual;
  }

  return { fixed: buckets[0], installments: buckets[1], variable: buckets[2], total: totalUsd };
}

function buildCompositionDatum(
  point: MonthlyEvolutionPoint,
  currency: CurrencyCode,
  mode: CompositionMode,
): CompositionDatum {
  const totalArsNative = parseAmountToCents(point.egresos_ars);
  const totalUsdNative = parseAmountToCents(point.egresos_usd);
  const hasExpense = totalArsNative > 0n || totalUsdNative > 0n;
  const hasUnvaluedUsd = totalUsdNative > 0n && point.cotizacion_usd === null;
  const isPureUsdUnvalued = totalArsNative === 0n && hasUnvaluedUsd;

  if (!hasExpense) {
    return {
      mes: point.mes,
      shortLabel: formatShortIsoMonthLabel(point.mes),
      hasExpense: false,
      isUnvalued: false,
      isPureUsdUnvalued: false,
      displayCurrency: currency,
      fixedCents: 0n,
      installmentsCents: 0n,
      variableCents: 0n,
      totalCents: 0n,
      fixedShareTenths: null,
      installmentsShareTenths: null,
      variableShareTenths: null,
      fixedPlot: mode === "amounts" ? 0 : null,
      installmentsPlot: mode === "amounts" ? 0 : null,
      variablePlot: mode === "amounts" ? 0 : null,
      raw: point,
    };
  }

  // Pure USD months without FX can still compute exact ratios (%) and exact native USD amounts.
  if (isPureUsdUnvalued) {
    const fixedUsd = parseAmountToCents(point.gastos_fijos_usd);
    const instUsd = parseAmountToCents(point.cuotas_usd);
    const [fixedShare, instShare, varShare] = computeExactShares(fixedUsd, instUsd, 0n);

    if (mode === "percent") {
      return {
        mes: point.mes,
        shortLabel: formatShortIsoMonthLabel(point.mes),
        hasExpense: true,
        isUnvalued: false,
        isPureUsdUnvalued: true,
        displayCurrency: "USD",
        fixedCents: fixedUsd,
        installmentsCents: instUsd,
        variableCents: 0n,
        totalCents: totalUsdNative,
        fixedShareTenths: fixedShare,
        installmentsShareTenths: instShare,
        variableShareTenths: varShare,
        fixedPlot: Number(fixedShare) / 10,
        installmentsPlot: Number(instShare) / 10,
        variablePlot: Number(varShare) / 10,
        raw: point,
      };
    }

    if (currency === "USD") {
      return {
        mes: point.mes,
        shortLabel: formatShortIsoMonthLabel(point.mes),
        hasExpense: true,
        isUnvalued: false,
        isPureUsdUnvalued: true,
        displayCurrency: "USD",
        fixedCents: fixedUsd,
        installmentsCents: instUsd,
        variableCents: 0n,
        totalCents: totalUsdNative,
        fixedShareTenths: fixedShare,
        installmentsShareTenths: instShare,
        variableShareTenths: varShare,
        fixedPlot: centsToChartNumber(fixedUsd),
        installmentsPlot: centsToChartNumber(instUsd),
        variablePlot: 0,
        raw: point,
      };
    }
  }

  // Missing FX prevents valuing mixed ARS+USD (in either mode) or ARS expenses in USD mode.
  const cannotValue = hasUnvaluedUsd || (currency === "USD" && point.cotizacion_usd === null);
  if (cannotValue) {
    return {
      mes: point.mes,
      shortLabel: formatShortIsoMonthLabel(point.mes),
      hasExpense: true,
      isUnvalued: true,
      isPureUsdUnvalued,
      displayCurrency: currency,
      fixedCents: null,
      installmentsCents: null,
      variableCents: null,
      totalCents: null,
      fixedShareTenths: null,
      installmentsShareTenths: null,
      variableShareTenths: null,
      fixedPlot: null,
      installmentsPlot: null,
      variablePlot: null,
      raw: point,
    };
  }

  const ars = splitConsolidatedArs(point);
  const [fixedShare, instShare, varShare] = computeExactShares(
    ars.fixed,
    ars.installments,
    ars.variable,
  );
  const converted =
    currency === "USD" && point.cotizacion_usd !== null
      ? splitConvertedUsd(ars, point.cotizacion_usd)
      : null;
  const activeAmounts = converted ?? ars;
  const displayCurrency: CurrencyCode = converted ? "USD" : "ARS";

  return {
    mes: point.mes,
    shortLabel: formatShortIsoMonthLabel(point.mes),
    hasExpense: true,
    isUnvalued: false,
    isPureUsdUnvalued: false,
    displayCurrency,
    fixedCents: activeAmounts.fixed,
    installmentsCents: activeAmounts.installments,
    variableCents: activeAmounts.variable,
    totalCents: activeAmounts.total,
    fixedShareTenths: fixedShare,
    installmentsShareTenths: instShare,
    variableShareTenths: varShare,
    fixedPlot:
      mode === "percent" ? Number(fixedShare) / 10 : centsToChartNumber(activeAmounts.fixed),
    installmentsPlot:
      mode === "percent" ? Number(instShare) / 10 : centsToChartNumber(activeAmounts.installments),
    variablePlot:
      mode === "percent" ? Number(varShare) / 10 : centsToChartNumber(activeAmounts.variable),
    raw: point,
  };
}

function buildCompositionTooltipRows(datum: CompositionDatum): TooltipRow[] {
  const { raw } = datum;
  if (!datum.hasExpense) {
    return [{ label: "Egresos del mes", value: formatCents(0n, datum.displayCurrency), tone: "muted" }];
  }

  if (datum.isUnvalued || datum.totalCents === null) {
    const rows: TooltipRow[] = [
      { label: "Valuación", value: "Sin cotización", tone: "strong" },
      { label: "Egresos ARS nativos", value: formatMoney(raw.egresos_ars, "ARS") },
    ];
    if (parseAmountToCents(raw.egresos_usd) > 0n) {
      rows.push({
        label: "Egresos USD nativos",
        value: formatMoney(raw.egresos_usd, "USD"),
        tone: "muted",
      });
    }
    return rows;
  }

  const formatBucket = (cents: bigint | null, share: bigint | null): string => {
    const amount = formatCents(cents ?? 0n, datum.displayCurrency);
    return share !== null ? `${amount} (${formatTenthsPercent(share)})` : amount;
  };

  return [
    { label: "Gastos fijos", value: formatBucket(datum.fixedCents, datum.fixedShareTenths) },
    { label: "Cuotas", value: formatBucket(datum.installmentsCents, datum.installmentsShareTenths) },
    { label: "Variables", value: formatBucket(datum.variableCents, datum.variableShareTenths) },
    {
      label:
        datum.displayCurrency === "USD"
          ? datum.isPureUsdUnvalued
            ? "Total USD nativo"
            : "Total valuado USD"
          : raw.cotizacion_usd !== null && parseAmountToCents(raw.egresos_usd) > 0n
            ? "Total consolidado"
            : "Total egresos",
      value: formatCents(datum.totalCents, datum.displayCurrency),
      tone: "strong",
      divider: true,
    },
  ];
}

function hasBreakdownFields(point: MonthlyEvolutionPoint): boolean {
  const raw = point as Partial<Record<keyof MonthlyEvolutionPoint, unknown>>;
  return (
    typeof raw.gastos_fijos_ars === "string" &&
    typeof raw.gastos_fijos_usd === "string" &&
    typeof raw.gastos_variables_ars === "string" &&
    typeof raw.cuotas_ars === "string" &&
    typeof raw.cuotas_usd === "string"
  );
}

export function ExpenseCompositionChartCard({
  evolution,
  currency,
  months,
  selectedMonthIso,
  isLoading,
  isError,
  onSelectMonth,
}: ExpenseCompositionChartCardProps) {
  const [mode, setMode] = useState<CompositionMode>("amounts");
  const rateLabel = evolution ? REFERENCE_DOLLAR_LABELS[evolution.dolar_referencia] : "MEP";

  const { chartData, unvaluedMonthsCount, hasAnyExpense, hasPlottedData, missingBreakdown } =
    useMemo(() => {
      const items = evolution?.items ?? [];
      if (items.length > 0 && !items.every(hasBreakdownFields)) {
        return {
          chartData: [] as CompositionDatum[],
          unvaluedMonthsCount: 0,
          hasAnyExpense: false,
          hasPlottedData: false,
          missingBreakdown: true,
        };
      }
      const data = items.map((point) => buildCompositionDatum(point, currency, mode));
      return {
        chartData: data,
        unvaluedMonthsCount: data.filter((datum) => datum.isUnvalued).length,
        hasAnyExpense: data.some((datum) => datum.hasExpense),
        hasPlottedData: data.some(
          (datum) => datum.hasExpense && !datum.isUnvalued && datum.fixedPlot !== null,
        ),
        missingBreakdown: false,
      };
    }, [evolution, currency, mode]);

  function handleChartClick(index: number | string | null | undefined): void {
    const resolvedIndex = resolveChartClickIndex(index);
    const clicked = resolvedIndex !== null ? chartData[resolvedIndex] : undefined;
    const parsed = clicked ? parseIsoYearMonth(clicked.mes) : null;
    if (parsed) {
      onSelectMonth(parsed);
    }
  }

  const title =
    mode === "percent"
      ? "Composición de egresos (%)"
      : currency === "ARS"
        ? "Composición de egresos (ARS)"
        : `Composición de egresos (USD ${rateLabel})`;

  return (
    <ChartCard
      title={title}
      description="Fijos, cuotas y variables · Clic en un mes para verlo."
      headerControl={
        <SegmentedToggle
          value={mode}
          options={MODE_OPTIONS}
          ariaLabel="Modo de composición de egresos"
          onChange={setMode}
        />
      }
      isLoading={isLoading}
      loadingLabel="Calculando composición mensual…"
      isError={isError || missingBreakdown}
      errorMessage={
        missingBreakdown
          ? "La API todavía no devuelve el desglose mensual de egresos. Reiniciá o actualizá el backend."
          : "No se pudo cargar la composición mensual de egresos."
      }
      isEmpty={!hasPlottedData}
      emptyIcon={Layers}
      emptyMessage={
        hasAnyExpense && unvaluedMonthsCount > 0
          ? `Sin snapshots de cotización USD en este período (${months}m) para mostrar la composición en ${currency}.`
          : `Sin egresos registrados en este período (${months}m).`
      }
    >
      <div className="flex flex-1 flex-col justify-between gap-3">
        <div className="h-72 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={chartData}
              margin={{ top: 8, right: 12, left: 4, bottom: 0 }}
              className="cursor-pointer"
              onClick={(state) => {
                if (!state.isTooltipActive) return;
                handleChartClick(state.activeTooltipIndex);
              }}
            >
              <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false} />
              <XAxis
                dataKey="shortLabel"
                tick={{ fontSize: 11, fill: "var(--muted-foreground)" }}
                axisLine={false}
                tickLine={false}
              />
              <YAxis
                width={mode === "percent" ? 44 : 64}
                domain={mode === "percent" ? [0, 100] : [0, "auto"]}
                tick={{ fontSize: 11, fill: "var(--muted-foreground)" }}
                axisLine={false}
                tickLine={false}
                tickFormatter={(value: number) =>
                  mode === "percent" ? `${Math.round(value)}%` : formatCompactAxisTick(value, currency)
                }
              />
              <Tooltip
                cursor={{ fill: "var(--secondary)", fillOpacity: 0.5 }}
                content={({ active, payload }) => {
                  const datum = payload?.[0]?.payload as CompositionDatum | undefined;
                  if (!active || !datum) return null;
                  return (
                    <ChartTooltipBox
                      title={formatIsoMonthLabel(datum.raw.mes)}
                      rows={buildCompositionTooltipRows(datum)}
                      footer={
                        datum.raw.cotizacion_usd !== null
                          ? `${rateLabel}: ${formatRate(datum.raw.cotizacion_usd)}`
                          : "Sin snapshot de cotización en ese mes"
                      }
                    />
                  );
                }}
              />
              <Bar dataKey="fixedPlot" stackId="expenses" maxBarSize={32}>
                {chartData.map((entry) => (
                  <Cell
                    key={`fixed-${entry.mes}`}
                    fill="var(--chart-1)"
                    fillOpacity={entry.mes === selectedMonthIso ? 1 : 0.58}
                  />
                ))}
              </Bar>
              <Bar dataKey="installmentsPlot" stackId="expenses" maxBarSize={32}>
                {chartData.map((entry) => (
                  <Cell
                    key={`inst-${entry.mes}`}
                    fill="var(--ring)"
                    fillOpacity={entry.mes === selectedMonthIso ? 1 : 0.62}
                  />
                ))}
              </Bar>
              <Bar dataKey="variablePlot" stackId="expenses" radius={[4, 4, 0, 0]} maxBarSize={32}>
                {chartData.map((entry) => (
                  <Cell
                    key={`var-${entry.mes}`}
                    fill="var(--chart-5)"
                    fillOpacity={entry.mes === selectedMonthIso ? 1 : 0.65}
                  />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
          <div className="flex flex-wrap items-center gap-4">
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-xs bg-[var(--chart-1)]" />
              Fijos
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-xs bg-ring" />
              Cuotas
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-xs bg-[var(--chart-5)]" />
              Variables
            </span>
          </div>
          {unvaluedMonthsCount > 0 && (
            <span>
              {unvaluedMonthsCount === 1
                ? "1 mes pasado sin snapshot de cotización."
                : `${unvaluedMonthsCount} meses pasados sin snapshot de cotización.`}
            </span>
          )}
        </div>
      </div>
    </ChartCard>
  );
}
