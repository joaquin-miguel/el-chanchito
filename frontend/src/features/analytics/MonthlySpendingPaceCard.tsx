import { useId, useMemo, useState } from "react";
import { CalendarClock, Flame, Gauge, TrendingUp } from "lucide-react";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import {
  buildClosingPaceKpi,
  buildPaceAnalysis,
  buildPaceDailyHints,
  type DailyPaceDatum,
  type PaceExpensePoint,
  type PaceGlobalBudgetCap,
  type PaceScopeMode,
} from "@/features/analytics/analytics-pace";
import type { MonthlySummary } from "@/features/analytics/api";
import { ChartCard, ChartTooltipBox, type TooltipRow } from "@/features/analytics/ChartCard";
import {
  centsToChartNumber,
  formatCompactAxisTick,
  REFERENCE_DOLLAR_LABELS,
} from "@/features/analytics/chart-format";
import { KpiCard } from "@/shared/components/KpiCard";
import { SegmentedToggle } from "@/shared/components/SegmentedToggle";
import { formatMonthLabel, formatShortDisplayDate, type YearMonth } from "@/shared/lib/dates";
import { formatCents, type CurrencyCode } from "@/shared/lib/money";

const SCOPE_OPTIONS = [
  { value: "total" as const, label: "Total del mes" },
  { value: "variables" as const, label: "Solo variables" },
];

interface MonthlySpendingPaceCardProps {
  selectedMonth: YearMonth;
  currentMonth: YearMonth;
  todayIsoDate: string;
  expenses: readonly PaceExpensePoint[];
  summary: MonthlySummary | undefined;
  globalBudgetCap: PaceGlobalBudgetCap | null;
  currency: CurrencyCode;
  isLoading: boolean;
  isError: boolean;
}

function buildPaceTooltipRows(
  datum: DailyPaceDatum,
  displayCurrency: CurrencyCode,
  capDisplayCents: bigint | null,
  scopeMode: PaceScopeMode,
): TooltipRow[] {
  const rows: TooltipRow[] = [
    {
      label:
        datum.dailyCount > 0
          ? `Variables del día (${datum.dailyCount})`
          : "Variables del día",
      value: formatCents(datum.dailySpendDisplayCents, displayCurrency),
      tone: datum.dailySpendDisplayCents > 0n ? "expense" : "muted",
    },
  ];

  if (datum.actualDisplayCents !== null) {
    rows.push({
      label: scopeMode === "total" ? "Acumulado del mes" : "Variables acumulados",
      value: formatCents(datum.actualDisplayCents, displayCurrency),
      tone: "strong",
      divider: true,
    });
  } else if (datum.projectedDisplayCents !== null) {
    rows.push({
      label: "Proyección acumulada",
      value: formatCents(datum.projectedDisplayCents, displayCurrency),
      tone: "strong",
      divider: true,
    });
  }

  if (datum.idealDisplayCents !== null) {
    rows.push({
      label: "Ritmo lineal objetivo",
      value: formatCents(datum.idealDisplayCents, displayCurrency),
      tone: "muted",
    });
  }
  if (capDisplayCents !== null) {
    rows.push({
      label: scopeMode === "total" ? "Tope global" : "Margen p/ variables",
      value: formatCents(capDisplayCents, displayCurrency),
      tone: "muted",
    });
  }

  return rows;
}

export function MonthlySpendingPaceCard({
  selectedMonth,
  currentMonth,
  todayIsoDate,
  expenses,
  summary,
  globalBudgetCap,
  currency,
  isLoading,
  isError,
}: MonthlySpendingPaceCardProps) {
  const [scopeMode, setScopeMode] = useState<PaceScopeMode>("total");
  const gradientId = useId();

  const monthLabel = formatMonthLabel(selectedMonth);
  const rateLabel = summary ? REFERENCE_DOLLAR_LABELS[summary.dolar_referencia] : "MEP";

  const pace = useMemo(
    () =>
      buildPaceAnalysis(
        selectedMonth,
        currentMonth,
        todayIsoDate,
        expenses,
        summary,
        globalBudgetCap,
        currency,
        scopeMode,
      ),
    [selectedMonth, currentMonth, todayIsoDate, expenses, summary, globalBudgetCap, currency, scopeMode],
  );

  const { dailyRateHint, peakHint } = useMemo(() => buildPaceDailyHints(pace), [pace]);
  const thirdKpi = useMemo(() => buildClosingPaceKpi(pace, scopeMode), [pace, scopeMode]);

  const description =
    pace.monthRelation === "current"
      ? `Acumulado día a día (día ${pace.elapsedDays} de ${pace.daysInMonth}) y proyección lineal al cierre.`
      : pace.monthRelation === "past"
        ? `Acumulado día a día durante ${monthLabel}.`
        : "Mes futuro · Sin consumo diario registrado todavía.";

  const capPlotValue = centsToChartNumber(pace.capDisplayCents);
  const unvaluedTotalBlocked = scopeMode === "total" && pace.hasUnvaluedCommittedUsd;

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3 sm:gap-3">
        <KpiCard
          label="Ritmo diario (variables)"
          value={
            isLoading || isError || pace.dailyAvgDisplayCents === null
              ? "—"
              : formatCents(pace.dailyAvgDisplayCents, pace.displayCurrency)
          }
          hint={isError ? "Error al cargar" : isLoading ? "Cargando…" : dailyRateHint}
          icon={Gauge}
          valueClassName={
            isLoading || isError || pace.dailyAvgDisplayCents === null
              ? "text-muted-foreground"
              : undefined
          }
        />
        <KpiCard
          label="Día de mayor gasto"
          value={
            isLoading || isError || pace.peakDayIso === null
              ? "—"
              : formatCents(pace.peakDayDisplayCents, pace.displayCurrency)
          }
          hint={isError ? "Error al cargar" : isLoading ? "Cargando…" : peakHint}
          icon={Flame}
          valueClassName={
            isLoading || isError || pace.peakDayIso === null ? "text-muted-foreground" : undefined
          }
        />
        <KpiCard
          label={thirdKpi.label}
          value={isLoading || isError ? "—" : thirdKpi.value}
          hint={isError ? "Error al cargar" : isLoading ? "Cargando…" : thirdKpi.hint}
          icon={pace.monthRelation === "current" ? TrendingUp : CalendarClock}
          valueClassName={isLoading || isError ? "text-muted-foreground" : thirdKpi.toneClass}
        />
      </div>

      <ChartCard
        title={
          scopeMode === "total"
            ? `Ritmo de gasto acumulado (${pace.displayCurrency})`
            : `Ritmo de gastos variables (${pace.displayCurrency})`
        }
        description={description}
        headerControl={
          <SegmentedToggle
            value={scopeMode}
            options={SCOPE_OPTIONS}
            ariaLabel="Alcance del ritmo de gasto"
            onChange={setScopeMode}
          />
        }
        isLoading={isLoading}
        loadingLabel="Calculando curva diaria del mes…"
        isError={isError}
        errorMessage={`No se pudo cargar el ritmo de gasto de ${monthLabel}.`}
        isEmpty={!unvaluedTotalBlocked && pace.isEmpty}
        emptyIcon={Gauge}
        emptyMessage={
          pace.monthRelation === "future"
            ? `Mes futuro · Todavía sin gastos diarios registrados en ${monthLabel}.`
            : scopeMode === "variables"
              ? `Sin gastos variables registrados en ${monthLabel}.`
              : `Sin egresos registrados en ${monthLabel}.`
        }
      >
        {unvaluedTotalBlocked ? (
          <div className="flex h-64 flex-col items-center justify-center gap-2 text-center text-muted-foreground">
            <Gauge className="h-8 w-8 opacity-40" aria-hidden="true" />
            <p className="max-w-md text-sm">
              Este mes tiene gastos fijos o cuotas en USD sin cotización registrada para consolidar
              el total en ARS. Cambiá a <strong className="text-foreground">Solo variables</strong>{" "}
              para ver el ritmo diario en pesos.
            </p>
          </div>
        ) : (
          <div className="flex flex-1 flex-col justify-between gap-3">
            <div className="h-72 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <ComposedChart
                  data={pace.chartData}
                  margin={{ top: 8, right: 12, left: 4, bottom: 0 }}
                >
                  <defs>
                    <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="var(--ring)" stopOpacity={0.2} />
                      <stop offset="95%" stopColor="var(--ring)" stopOpacity={0.02} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false} />
                  <XAxis
                    dataKey="dayLabel"
                    interval="preserveStartEnd"
                    minTickGap={16}
                    tick={{ fontSize: 11, fill: "var(--muted-foreground)" }}
                    axisLine={false}
                    tickLine={false}
                  />
                  <YAxis
                    width={64}
                    tick={{ fontSize: 11, fill: "var(--muted-foreground)" }}
                    axisLine={false}
                    tickLine={false}
                    tickFormatter={(value: number) =>
                      formatCompactAxisTick(value, pace.displayCurrency)
                    }
                  />
                  <Tooltip
                    cursor={{ stroke: "var(--border)", strokeDasharray: "3 3" }}
                    content={({ active, payload }) => {
                      const datum = payload?.[0]?.payload as DailyPaceDatum | undefined;
                      if (!active || !datum) return null;
                      return (
                        <ChartTooltipBox
                          title={`Día ${datum.day} · ${formatShortDisplayDate(datum.isoDate)}`}
                          rows={buildPaceTooltipRows(
                            datum,
                            pace.displayCurrency,
                            pace.capDisplayCents,
                            scopeMode,
                          )}
                          footer={
                            scopeMode === "total" && pace.committedDisplayCents !== null
                              ? `Base fija + cuotas: ${formatCents(pace.committedDisplayCents, pace.displayCurrency)}`
                              : undefined
                          }
                        />
                      );
                    }}
                  />
                  {capPlotValue !== null && capPlotValue > 0 && (
                    <ReferenceLine
                      y={capPlotValue}
                      stroke="var(--warning)"
                      strokeWidth={1.5}
                      strokeDasharray="6 4"
                      ifOverflow="extendDomain"
                    />
                  )}
                  {pace.hasIdealLine && (
                    <Line
                      type="linear"
                      dataKey="idealPlot"
                      stroke="var(--muted-foreground)"
                      strokeWidth={1.25}
                      strokeDasharray="3 4"
                      dot={false}
                      activeDot={false}
                    />
                  )}
                  <Area
                    type="linear"
                    dataKey="actualPlot"
                    stroke="var(--ring)"
                    strokeWidth={2.25}
                    fill={`url(#${gradientId})`}
                    dot={false}
                    activeDot={{ r: 4, fill: "var(--ring)", stroke: "var(--card)", strokeWidth: 2 }}
                  />
                  {pace.hasProjectionLine && (
                    <Line
                      type="linear"
                      dataKey="projectedPlot"
                      stroke={pace.projectedExceedsCap ? "var(--expense)" : "var(--foreground)"}
                      strokeWidth={1.75}
                      strokeDasharray="5 4"
                      dot={false}
                      activeDot={{ r: 3.5 }}
                    />
                  )}
                </ComposedChart>
              </ResponsiveContainer>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
              <div className="flex flex-wrap items-center gap-4">
                <span className="inline-flex items-center gap-1.5">
                  <span className="h-0.5 w-3.5 bg-ring" />
                  Acumulado real
                </span>
                {pace.hasProjectionLine && (
                  <span
                    className={
                      pace.projectedExceedsCap
                        ? "inline-flex items-center gap-1.5 font-medium text-expense"
                        : "inline-flex items-center gap-1.5"
                    }
                  >
                    <span
                      className={
                        pace.projectedExceedsCap
                          ? "w-3.5 border-t-2 border-dashed border-expense"
                          : "w-3.5 border-t-2 border-dashed border-foreground"
                      }
                    />
                    Proyección al cierre
                  </span>
                )}
                {pace.hasIdealLine && (
                  <span className="inline-flex items-center gap-1.5">
                    <span className="w-3.5 border-t border-dashed border-muted-foreground" />
                    Ritmo lineal
                  </span>
                )}
                {pace.capLabel && (
                  <span className="inline-flex items-center gap-1.5 font-medium text-warning">
                    <span className="w-3.5 border-t-2 border-dashed border-warning" />
                    {pace.capLabel}
                  </span>
                )}
              </div>
              {pace.usdFallbackToArs && (
                <span>Sin cotización {rateLabel} en este mes · Vista en ARS.</span>
              )}
            </div>
          </div>
        )}
      </ChartCard>
    </div>
  );
}
