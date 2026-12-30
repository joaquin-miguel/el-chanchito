import { CalendarRange } from "lucide-react";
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

import type { ForecastAnalysis, ForecastMonthDatum } from "@/features/analytics/analytics-forecast";
import { ChartCard, ChartTooltipBox, type TooltipRow } from "@/features/analytics/ChartCard";
import { formatCompactAxisTick, REFERENCE_DOLLAR_LABELS } from "@/features/analytics/chart-format";
import { formatIsoMonthLabel } from "@/shared/lib/dates";
import { formatCents, formatRate, type CurrencyCode } from "@/shared/lib/money";

interface ForecastProjectionChartCardProps {
  analysis: ForecastAnalysis;
  rateType: "mep" | "oficial";
  isLoading: boolean;
  isError: boolean;
}

function buildForecastTooltipRows(
  datum: ForecastMonthDatum,
  currency: CurrencyCode,
  variablesLabel: string,
  incomeAvgCents: bigint | null,
  incomeSource: ForecastAnalysis["incomeSource"],
  incomeBaseMonths: number,
): TooltipRow[] {
  const rows: TooltipRow[] = [
    { label: "Fijos vigentes", value: formatCents(datum.fixedCents, currency) },
    { label: "Cuotas agendadas", value: formatCents(datum.installmentsCents, currency) },
    { label: variablesLabel, value: formatCents(datum.variablesAvgCents, currency), tone: "muted" },
    {
      label: "Total estimado",
      value: formatCents(datum.totalEstimatedCents, currency),
      tone: "strong",
      divider: true,
    },
  ];

  if (incomeAvgCents !== null && datum.projectedSurplusCents !== null) {
    rows.push({
      label:
        incomeSource === "current_fallback"
          ? "Ingreso mes actual"
          : `Ingreso prom. (${incomeBaseMonths}m)`,
      value: formatCents(incomeAvgCents, currency),
      tone: "income",
    });
    rows.push({
      label: datum.projectedSurplusCents >= 0n ? "Sobrante proyectado" : "Déficit proyectado",
      value: formatCents(datum.projectedSurplusCents, currency),
      tone: datum.projectedSurplusCents >= 0n ? "income" : "expense",
    });
  }

  return rows;
}

export function ForecastProjectionChartCard({
  analysis,
  rateType,
  isLoading,
  isError,
}: ForecastProjectionChartCardProps) {
  const rateLabel = REFERENCE_DOLLAR_LABELS[rateType];
  const cur = analysis.displayCurrency;
  const title =
    cur === "ARS"
      ? "Proyección próximos 6 meses (ARS)"
      : `Proyección próximos 6 meses (USD ${rateLabel})`;

  const description =
    analysis.variablesActiveMonths > 0
      ? `Fijos vigentes + cuotas agendadas + variables promedio (${analysis.variablesActiveMonths}m cerrados) contra ingreso de referencia.`
      : "Fijos vigentes y cuotas agendadas para los próximos 6 meses.";

  const variablesTooltipLabel =
    analysis.variablesActiveMonths > 0
      ? `Variables prom. (${analysis.variablesActiveMonths}m)`
      : "Variables prom.";

  return (
    <ChartCard
      title={title}
      description={description}
      isLoading={isLoading}
      loadingLabel="Calculando proyección de los próximos 6 meses…"
      isError={isError}
      errorMessage="No se pudo cargar la proyección de los próximos 6 meses."
      isEmpty={!analysis.hasUnvaluedMixed && !analysis.hasAnyForecastActivity}
      emptyIcon={CalendarRange}
      emptyMessage="Todavía no hay gastos fijos, cuotas ni historial reciente para proyectar los próximos 6 meses."
    >
      {analysis.hasUnvaluedMixed ? (
        <div className="flex h-64 flex-col items-center justify-center gap-2 text-center text-muted-foreground">
          <CalendarRange className="h-8 w-8 opacity-40" aria-hidden="true" />
          <p className="max-w-md text-sm">
            Tenés compromisos combinados en ARS y USD, pero no hay cotización {rateLabel} disponible
            para consolidar la proyección. Actualizá la cotización o revisá la conexión con la API.
          </p>
        </div>
      ) : (
        <div className="flex flex-1 flex-col justify-between gap-3">
          <div className="h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart
                data={analysis.chartData}
                margin={{ top: 8, right: 12, left: 4, bottom: 0 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false} />
                <XAxis
                  dataKey="shortLabel"
                  tick={{ fontSize: 11, fill: "var(--muted-foreground)" }}
                  axisLine={false}
                  tickLine={false}
                />
                <YAxis
                  width={64}
                  tick={{ fontSize: 11, fill: "var(--muted-foreground)" }}
                  axisLine={false}
                  tickLine={false}
                  tickFormatter={(value: number) => formatCompactAxisTick(value, cur)}
                />
                <Tooltip
                  cursor={{ fill: "var(--secondary)", fillOpacity: 0.5 }}
                  content={({ active, payload }) => {
                    const datum = payload?.[0]?.payload as ForecastMonthDatum | undefined;
                    if (!active || !datum) return null;
                    return (
                      <ChartTooltipBox
                        title={formatIsoMonthLabel(datum.mes)}
                        badge={datum.isNextMonth ? "Próximo mes" : undefined}
                        rows={buildForecastTooltipRows(
                          datum,
                          cur,
                          variablesTooltipLabel,
                          analysis.incomeAvgCents,
                          analysis.incomeSource,
                          analysis.incomeBaseMonths,
                        )}
                        footer={
                          analysis.liveRate !== null
                            ? `${rateLabel} vigente: ${formatRate(analysis.liveRate)}`
                            : cur === "USD"
                              ? "Valores nativos en USD"
                              : "Sin cotización USD (valores en ARS)"
                        }
                      />
                    );
                  }}
                />
                {analysis.incomePlot !== null && analysis.incomePlot > 0 && (
                  <ReferenceLine
                    y={analysis.incomePlot}
                    stroke="var(--income)"
                    strokeWidth={2}
                    strokeDasharray="6 4"
                    ifOverflow="extendDomain"
                  />
                )}
                <Bar dataKey="fixedPlot" stackId="forecast" maxBarSize={36}>
                  {analysis.chartData.map((entry) => (
                    <Cell
                      key={`fixed-${entry.mes}`}
                      fill="var(--chart-1)"
                      fillOpacity={entry.isNextMonth ? 1 : 0.72}
                    />
                  ))}
                </Bar>
                <Bar dataKey="installmentsPlot" stackId="forecast" maxBarSize={36}>
                  {analysis.chartData.map((entry) => (
                    <Cell
                      key={`inst-${entry.mes}`}
                      fill="var(--ring)"
                      fillOpacity={entry.isNextMonth ? 1 : 0.72}
                    />
                  ))}
                </Bar>
                <Bar
                  dataKey="variablesPlot"
                  stackId="forecast"
                  radius={[4, 4, 0, 0]}
                  maxBarSize={36}
                >
                  {analysis.chartData.map((entry) => (
                    <Cell
                      key={`var-${entry.mes}`}
                      fill="var(--chart-5)"
                      fillOpacity={entry.isNextMonth ? 0.9 : 0.65}
                    />
                  ))}
                </Bar>
              </ComposedChart>
            </ResponsiveContainer>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
            <div className="flex flex-wrap items-center gap-4">
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-xs bg-[var(--chart-1)]" />
                Fijos vigentes
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-xs bg-ring" />
                Cuotas agendadas
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-xs bg-[var(--chart-5)]" />
                {analysis.variablesLegendLabel}
              </span>
              {analysis.incomeLegendLabel && (
                <span className="inline-flex items-center gap-1.5 font-medium text-income">
                  <span className="w-3.5 border-t-2 border-dashed border-income" />
                  {analysis.incomeLegendLabel}
                </span>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-3">
              {analysis.usdFallbackToArs && (
                <span>Sin cotización {rateLabel} vigente · Vista en ARS.</span>
              )}
              {analysis.incomeSource === "none" && (
                <span>
                  {analysis.unvaluedPastIncomeMonths > 0
                    ? "Sin cotización para valuar los ingresos de referencia."
                    : "Sin ingresos registrados para la línea de referencia."}
                </span>
              )}
              {analysis.unvaluedPastIncomeMonths > 0 && (
                <span>
                  {analysis.unvaluedPastIncomeMonths === 1
                    ? "1 mes pasado con ingreso sin snapshot de cotización."
                    : `${analysis.unvaluedPastIncomeMonths} meses pasados con ingresos sin snapshot de cotización.`}
                </span>
              )}
            </div>
          </div>
        </div>
      )}
    </ChartCard>
  );
}
