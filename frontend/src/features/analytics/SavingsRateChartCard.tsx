import { useMemo } from "react";
import { Percent } from "lucide-react";
import {
  Bar,
  CartesianGrid,
  Cell,
  ComposedChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import type { MonthlyEvolution, MonthlyEvolutionPoint } from "@/features/analytics/api";
import { ChartCard, ChartTooltipBox, type TooltipRow } from "@/features/analytics/ChartCard";
import {
  convertArsCentsToUsdCents,
  divRoundHalfUp,
  formatTenthsPercent,
  REFERENCE_DOLLAR_LABELS,
  resolveChartClickIndex,
  toConsolidatedArsCents,
} from "@/features/analytics/chart-format";
import {
  formatIsoMonthLabel,
  formatShortIsoMonthLabel,
  parseIsoYearMonth,
  type YearMonth,
} from "@/shared/lib/dates";
import {
  formatCents,
  formatMoney,
  formatRate,
  parseAmountToCents,
  type CurrencyCode,
} from "@/shared/lib/money";
import { cn } from "@/shared/lib/utils";

const RATE_SCALE = 1_000n; // Tenths of a percent (`200n === 20.0%`).

interface SavingsRateChartCardProps {
  evolution: MonthlyEvolution | undefined;
  currency: CurrencyCode;
  months: number;
  selectedMonthIso: string;
  savingsGoalPct: number | null;
  isLoading: boolean;
  isError: boolean;
  onSelectMonth: (month: YearMonth) => void;
}

type RatePointStatus = "ready" | "no_income" | "unvalued" | "empty";

interface SavingsRateDatum {
  mes: string;
  shortLabel: string;
  status: RatePointStatus;
  rateTenths: bigint | null;
  ratePlot: number | null;
  displayCurrency: CurrencyCode;
  incomeCents: bigint | null;
  expensesCents: bigint | null;
  savingsCents: bigint | null;
  raw: MonthlyEvolutionPoint;
}

function buildSavingsRateDatum(
  point: MonthlyEvolutionPoint,
  currency: CurrencyCode,
): SavingsRateDatum {
  const ingresosArs = parseAmountToCents(point.ingresos_ars);
  const ingresosUsd = parseAmountToCents(point.ingresos_usd);
  const egresosArs = parseAmountToCents(point.egresos_ars);
  const egresosUsd = parseAmountToCents(point.egresos_usd);

  const hasActivity =
    ingresosArs !== 0n || ingresosUsd !== 0n || egresosArs !== 0n || egresosUsd !== 0n;
  const hasUsdFlow = ingresosUsd !== 0n || egresosUsd !== 0n;
  const isPureUsd = ingresosArs === 0n && egresosArs === 0n && hasUsdFlow;
  const hasUnvaluedMixed = hasUsdFlow && point.cotizacion_usd === null && !isPureUsd;

  if (!hasActivity) {
    return {
      mes: point.mes,
      shortLabel: formatShortIsoMonthLabel(point.mes),
      status: "empty",
      rateTenths: null,
      ratePlot: null,
      displayCurrency: currency,
      incomeCents: 0n,
      expensesCents: 0n,
      savingsCents: 0n,
      raw: point,
    };
  }

  if (hasUnvaluedMixed) {
    return {
      mes: point.mes,
      shortLabel: formatShortIsoMonthLabel(point.mes),
      status: "unvalued",
      rateTenths: null,
      ratePlot: null,
      displayCurrency: currency,
      incomeCents: null,
      expensesCents: null,
      savingsCents: null,
      raw: point,
    };
  }

  // Pure USD months yield an exact currency-free savings ratio even without an FX snapshot.
  if (isPureUsd && point.cotizacion_usd === null) {
    if (ingresosUsd <= 0n) {
      return {
        mes: point.mes,
        shortLabel: formatShortIsoMonthLabel(point.mes),
        status: "no_income",
        rateTenths: null,
        ratePlot: null,
        displayCurrency: "USD",
        incomeCents: 0n,
        expensesCents: egresosUsd,
        savingsCents: parseAmountToCents(point.ahorro_usd),
        raw: point,
      };
    }
    const savingsUsd = parseAmountToCents(point.ahorro_usd);
    const rateTenths = divRoundHalfUp(savingsUsd * RATE_SCALE, ingresosUsd);
    return {
      mes: point.mes,
      shortLabel: formatShortIsoMonthLabel(point.mes),
      status: "ready",
      rateTenths,
      ratePlot: Number(rateTenths) / 10,
      displayCurrency: "USD",
      incomeCents: ingresosUsd,
      expensesCents: egresosUsd,
      savingsCents: savingsUsd,
      raw: point,
    };
  }

  const incomeArsEq = toConsolidatedArsCents(
    point.ingresos_ars,
    point.ingresos_usd,
    point.cotizacion_usd,
  );
  const expensesArsEq = toConsolidatedArsCents(
    point.egresos_ars,
    point.egresos_usd,
    point.cotizacion_usd,
  );
  const savingsArsEq =
    point.ahorro_ars_eq !== null
      ? parseAmountToCents(point.ahorro_ars_eq)
      : parseAmountToCents(point.ahorro_ars);

  const useUsdDisplay = currency === "USD" && point.cotizacion_usd !== null;
  const displayIncome = useUsdDisplay
    ? convertArsCentsToUsdCents(incomeArsEq, point.cotizacion_usd)
    : incomeArsEq;
  const displayExpenses = useUsdDisplay
    ? convertArsCentsToUsdCents(expensesArsEq, point.cotizacion_usd)
    : expensesArsEq;
  const displaySavings = useUsdDisplay
    ? point.ahorro_usd_eq !== null
      ? parseAmountToCents(point.ahorro_usd_eq)
      : convertArsCentsToUsdCents(savingsArsEq, point.cotizacion_usd)
    : savingsArsEq;
  const displayCurrency: CurrencyCode = useUsdDisplay ? "USD" : "ARS";

  if (incomeArsEq <= 0n) {
    return {
      mes: point.mes,
      shortLabel: formatShortIsoMonthLabel(point.mes),
      status: "no_income",
      rateTenths: null,
      ratePlot: null,
      displayCurrency,
      incomeCents: 0n,
      expensesCents: displayExpenses,
      savingsCents: displaySavings,
      raw: point,
    };
  }

  const rateTenths = divRoundHalfUp(savingsArsEq * RATE_SCALE, incomeArsEq);
  return {
    mes: point.mes,
    shortLabel: formatShortIsoMonthLabel(point.mes),
    status: "ready",
    rateTenths,
    ratePlot: Number(rateTenths) / 10,
    displayCurrency,
    incomeCents: displayIncome,
    expensesCents: displayExpenses,
    savingsCents: displaySavings,
    raw: point,
  };
}

function buildSavingsRateTooltipRows(
  datum: SavingsRateDatum,
  savingsGoalPct: number | null,
): TooltipRow[] {
  const { raw } = datum;
  if (datum.status === "empty") {
    return [{ label: "Estado", value: "Sin movimientos en este mes", tone: "muted" }];
  }
  if (datum.status === "unvalued") {
    const rows: TooltipRow[] = [{ label: "Tasa de ahorro", value: "Sin cotización", tone: "strong" }];
    if (parseAmountToCents(raw.ingresos_ars) > 0n) {
      rows.push({ label: "Ingresos ARS nativos", value: formatMoney(raw.ingresos_ars, "ARS") });
    }
    if (parseAmountToCents(raw.ingresos_usd) > 0n) {
      rows.push({
        label: "Ingresos USD sin cotización",
        value: formatMoney(raw.ingresos_usd, "USD"),
        tone: "muted",
      });
    }
    if (parseAmountToCents(raw.egresos_ars) > 0n) {
      rows.push({ label: "Egresos ARS nativos", value: formatMoney(raw.egresos_ars, "ARS") });
    }
    if (parseAmountToCents(raw.egresos_usd) > 0n) {
      rows.push({
        label: "Egresos USD sin cotización",
        value: formatMoney(raw.egresos_usd, "USD"),
        tone: "muted",
      });
    }
    return rows;
  }
  if (datum.status === "no_income") {
    return [
      { label: "Tasa de ahorro", value: "Sin ingresos", tone: "muted" },
      {
        label: "Egresos del mes",
        value:
          datum.expensesCents !== null
            ? formatCents(datum.expensesCents, datum.displayCurrency)
            : formatMoney(raw.egresos_ars, "ARS"),
        tone: "expense",
      },
    ];
  }

  const rows: TooltipRow[] = [
    {
      label: "Ingresos",
      value: formatCents(datum.incomeCents ?? 0n, datum.displayCurrency),
      tone: "income",
    },
    {
      label: "Egresos",
      value: formatCents(datum.expensesCents ?? 0n, datum.displayCurrency),
      tone: "expense",
    },
    {
      label: "Ahorro neto",
      value: formatCents(datum.savingsCents ?? 0n, datum.displayCurrency),
      tone: "strong",
      divider: true,
    },
  ];

  if (savingsGoalPct !== null && datum.rateTenths !== null) {
    const goalTenths = BigInt(savingsGoalPct) * 10n;
    const diffTenths = datum.rateTenths - goalTenths;
    rows.push({
      label: `Vs. objetivo (${savingsGoalPct}%)`,
      value:
        diffTenths === 0n
          ? "En objetivo"
          : `${formatTenthsPercent(diffTenths, true).replace("%", "")} pp`,
      tone: diffTenths >= 0n ? "income" : "muted",
    });
  }

  return rows;
}

export function SavingsRateChartCard({
  evolution,
  currency,
  months,
  selectedMonthIso,
  savingsGoalPct,
  isLoading,
  isError,
  onSelectMonth,
}: SavingsRateChartCardProps) {
  const rateLabel = evolution ? REFERENCE_DOLLAR_LABELS[evolution.dolar_referencia] : "MEP";

  const { chartData, averageTenths, metGoalCount, validCount, unvaluedMonthsCount } = useMemo(() => {
    const items = evolution?.items ?? [];
    const data = items.map((point) => buildSavingsRateDatum(point, currency));
    let sumTenths = 0n;
    let valid = 0;
    let metGoal = 0;
    let unvalued = 0;
    const goalTenths = savingsGoalPct !== null ? BigInt(savingsGoalPct) * 10n : null;

    for (const datum of data) {
      if (datum.status === "unvalued") {
        unvalued += 1;
      } else if (datum.rateTenths !== null) {
        sumTenths += datum.rateTenths;
        valid += 1;
        if (goalTenths !== null && datum.rateTenths >= goalTenths) {
          metGoal += 1;
        }
      }
    }

    return {
      chartData: data,
      averageTenths: valid > 0 ? divRoundHalfUp(sumTenths, BigInt(valid)) : null,
      metGoalCount: metGoal,
      validCount: valid,
      unvaluedMonthsCount: unvalued,
    };
  }, [evolution, currency, savingsGoalPct]);

  function handleChartClick(index: number | string | null | undefined): void {
    const resolvedIndex = resolveChartClickIndex(index);
    const clicked = resolvedIndex !== null ? chartData[resolvedIndex] : undefined;
    const parsed = clicked ? parseIsoYearMonth(clicked.mes) : null;
    if (parsed) {
      onSelectMonth(parsed);
    }
  }

  const goalTenths = savingsGoalPct !== null ? BigInt(savingsGoalPct) * 10n : null;
  const averagePlot = averageTenths !== null ? Number(averageTenths) / 10 : null;
  const avgToneClass =
    averageTenths === null
      ? "text-muted-foreground"
      : averageTenths < 0n
        ? "text-expense"
        : goalTenths !== null && averageTenths >= goalTenths
          ? "text-income"
          : "text-foreground";

  const emptyMessage =
    unvaluedMonthsCount > 0
      ? `Sin snapshots de cotización USD en este período (${months}m) para calcular la tasa de ahorro.`
      : `Sin meses con ingresos registrados en este período (${months}m) para calcular la tasa de ahorro.`;

  return (
    <ChartCard
      title="Tasa de ahorro mensual"
      description={
        savingsGoalPct !== null
          ? `% del ingreso ahorrado · Objetivo ${savingsGoalPct}%`
          : "% del ingreso ahorrado"
      }
      headerControl={
        averageTenths !== null ? (
          <div className="inline-flex items-center gap-1.5 rounded-md border border-border bg-secondary/45 px-2.5 py-1 text-xs tabular-nums">
            <span className="text-muted-foreground">Prom.</span>
            <strong className={cn("font-semibold", avgToneClass)}>
              {formatTenthsPercent(averageTenths)}
            </strong>
            {savingsGoalPct !== null && (
              <span className="text-muted-foreground">
                · {metGoalCount}/{validCount}
              </span>
            )}
          </div>
        ) : undefined
      }
      isLoading={isLoading}
      loadingLabel="Calculando tasa de ahorro…"
      isError={isError}
      errorMessage="No se pudo cargar la tasa de ahorro mensual."
      isEmpty={validCount === 0}
      emptyIcon={Percent}
      emptyMessage={emptyMessage}
    >
      <div className="flex flex-1 flex-col justify-between gap-3">
        <div className="h-72 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart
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
                width={48}
                tick={{ fontSize: 11, fill: "var(--muted-foreground)" }}
                axisLine={false}
                tickLine={false}
                tickFormatter={(value: number) => `${Math.round(value)}%`}
              />
              <Tooltip
                cursor={{ fill: "var(--secondary)", fillOpacity: 0.5 }}
                content={({ active, payload }) => {
                  const datum = payload?.[0]?.payload as SavingsRateDatum | undefined;
                  if (!active || !datum) return null;
                  const badge =
                    datum.rateTenths !== null
                      ? formatTenthsPercent(datum.rateTenths)
                      : datum.status === "no_income"
                        ? "Sin ingresos"
                        : undefined;
                  return (
                    <ChartTooltipBox
                      title={formatIsoMonthLabel(datum.raw.mes)}
                      badge={badge}
                      rows={buildSavingsRateTooltipRows(datum, savingsGoalPct)}
                      footer={
                        datum.raw.cotizacion_usd !== null
                          ? `${rateLabel}: ${formatRate(datum.raw.cotizacion_usd)}`
                          : "Sin snapshot de cotización en ese mes"
                      }
                    />
                  );
                }}
              />
              <ReferenceLine y={0} stroke="var(--border)" />
              {savingsGoalPct !== null && (
                <ReferenceLine
                  y={savingsGoalPct}
                  stroke="var(--income)"
                  strokeWidth={1.5}
                  strokeDasharray="6 4"
                  ifOverflow="extendDomain"
                />
              )}
              {averagePlot !== null && validCount >= 2 && (
                <ReferenceLine
                  y={averagePlot}
                  stroke="var(--muted-foreground)"
                  strokeDasharray="3 4"
                />
              )}
              <Bar dataKey="ratePlot" radius={[4, 4, 0, 0]} maxBarSize={32}>
                {chartData.map((entry) => {
                  const fill =
                    entry.rateTenths === null
                      ? "var(--muted-foreground)"
                      : entry.rateTenths < 0n
                        ? "var(--expense)"
                        : goalTenths !== null && entry.rateTenths >= goalTenths
                          ? "var(--income)"
                          : "var(--chart-3)";
                  return (
                    <Cell
                      key={`rate-${entry.mes}`}
                      fill={fill}
                      fillOpacity={entry.mes === selectedMonthIso ? 1 : 0.55}
                    />
                  );
                })}
              </Bar>
            </ComposedChart>
          </ResponsiveContainer>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
          <div className="flex flex-wrap items-center gap-4">
            {savingsGoalPct !== null && (
              <span className="inline-flex items-center gap-1.5 font-medium text-income">
                <span className="w-3.5 border-t-2 border-dashed border-income" />
                Objetivo {savingsGoalPct}%
              </span>
            )}
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-xs bg-[var(--chart-3)]" />
              Bajo objetivo
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-xs bg-expense" />
              Déficit
            </span>
            {averagePlot !== null && validCount >= 2 && (
              <span className="inline-flex items-center gap-1.5">
                <span className="w-3.5 border-t border-dashed border-muted-foreground" />
                Promedio
              </span>
            )}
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
