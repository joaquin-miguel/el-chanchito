import { TrendingUp } from "lucide-react";
import {
  Bar,
  CartesianGrid,
  Cell,
  ComposedChart,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import type { MonthlyEvolution, MonthlyEvolutionPoint } from "@/features/analytics/api";
import { ChartCard, ChartTooltipBox, SegmentedToggle, type TooltipRow } from "@/features/analytics/ChartCard";
import {
  centsToChartNumber,
  formatCompactAxisTick,
  REFERENCE_DOLLAR_LABELS,
  toChartNumber,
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

const HORIZON_OPTIONS = [
  { value: 6, label: "6m" },
  { value: 12, label: "12m" },
  { value: 24, label: "24m" },
] as const;

interface SavingsEvolutionCardProps {
  evolution: MonthlyEvolution | undefined;
  currency: CurrencyCode;
  months: number;
  selectedMonthIso: string;
  isLoading: boolean;
  isError: boolean;
  onChangeMonths: (months: number) => void;
  onSelectMonth: (month: YearMonth) => void;
}

interface EvolutionDatum {
  mes: string;
  shortLabel: string;
  ingresosArsCents: bigint;
  egresosArsCents: bigint;
  ingresos: number | null;
  egresos: number | null;
  ahorro: number | null;
  raw: MonthlyEvolutionPoint;
}

function buildEvolutionTooltipRows(
  datum: EvolutionDatum,
  currency: CurrencyCode,
  rateLabel: string,
): TooltipRow[] {
  const { raw } = datum;
  if (currency === "USD") {
    return [
      {
        label: "Ahorro valuado USD",
        value: raw.ahorro_usd_eq !== null ? formatMoney(raw.ahorro_usd_eq, "USD") : "Sin cotización",
        tone: "strong",
      },
      { label: "Ahorro ARS nativo", value: formatMoney(raw.ahorro_ars, "ARS") },
      { label: "Ahorro USD nativo", value: formatMoney(raw.ahorro_usd, "USD") },
    ];
  }

  const isConsolidated = raw.cotizacion_usd !== null;
  const rows: TooltipRow[] = [
    {
      label: isConsolidated ? "Ingresos (ARS eq.)" : "Ingresos ARS",
      value: formatCents(datum.ingresosArsCents, "ARS"),
      tone: "primary",
    },
    {
      label: isConsolidated ? "Egresos (ARS eq.)" : "Egresos ARS",
      value: formatCents(datum.egresosArsCents, "ARS"),
      tone: "expense",
    },
    {
      label: isConsolidated ? "Ahorro consolidado" : "Ahorro ARS nativo",
      value: formatMoney(raw.ahorro_ars_eq ?? raw.ahorro_ars, "ARS"),
      tone: "strong",
      divider: true,
    },
  ];
  if (raw.ahorro_usd_eq !== null) {
    rows.push({
      label: `Equiv. USD (${rateLabel})`,
      value: formatMoney(raw.ahorro_usd_eq, "USD"),
      tone: "muted",
    });
  }
  return rows;
}

export function SavingsEvolutionCard({
  evolution,
  currency,
  months,
  selectedMonthIso,
  isLoading,
  isError,
  onChangeMonths,
  onSelectMonth,
}: SavingsEvolutionCardProps) {
  const items = evolution?.items ?? [];
  const rateLabel = evolution ? REFERENCE_DOLLAR_LABELS[evolution.dolar_referencia] : "MEP";

  // Keep ARS bars and net savings line on the exact same basis (`ingresos - egresos === ahorro`).
  const chartData: EvolutionDatum[] = items.map((point) => {
    const ingresosArsCents = toConsolidatedArsCents(
      point.ingresos_ars,
      point.ingresos_usd,
      point.cotizacion_usd,
    );
    const egresosArsCents = toConsolidatedArsCents(
      point.egresos_ars,
      point.egresos_usd,
      point.cotizacion_usd,
    );
    return {
      mes: point.mes,
      shortLabel: formatShortIsoMonthLabel(point.mes),
      ingresosArsCents,
      egresosArsCents,
      ingresos: currency === "ARS" ? centsToChartNumber(ingresosArsCents) : null,
      egresos: currency === "ARS" ? centsToChartNumber(egresosArsCents) : null,
      ahorro:
        currency === "ARS"
          ? toChartNumber(point.ahorro_ars_eq ?? point.ahorro_ars)
          : toChartNumber(point.ahorro_usd_eq),
      raw: point,
    };
  });

  const missingSnapshotsCount = items.filter((item) => item.cotizacion_usd === null).length;
  const isEmpty = !items.some(
    (item) =>
      parseAmountToCents(item.ingresos_ars) !== 0n ||
      parseAmountToCents(item.egresos_ars) !== 0n ||
      parseAmountToCents(item.ingresos_usd) !== 0n ||
      parseAmountToCents(item.egresos_usd) !== 0n,
  );

  function handleSelectBar(index: number): void {
    const clicked = chartData[index];
    const parsed = clicked ? parseIsoYearMonth(clicked.mes) : null;
    if (parsed) {
      onSelectMonth(parsed);
    }
  }

  return (
    <ChartCard
      title={
        currency === "ARS"
          ? "Evolución mensual de flujo y ahorro (ARS)"
          : `Evolución mensual de ahorro valuado en USD (${rateLabel})`
      }
      description="Hacé clic en cualquier mes del gráfico para sincronizar todo el tablero."
      headerControl={
        <SegmentedToggle
          value={months}
          options={HORIZON_OPTIONS}
          ariaLabel="Horizonte de evolución"
          onChange={onChangeMonths}
        />
      }
      isLoading={isLoading}
      loadingLabel="Cargando serie mensual…"
      isError={isError}
      errorMessage="No se pudo cargar la evolución mensual de ahorro."
      isEmpty={isEmpty}
      emptyIcon={TrendingUp}
      emptyMessage={`Sin movimientos registrados en los últimos ${months} meses.`}
    >
      <div className="flex flex-1 flex-col justify-between gap-3">
        <div className="h-64 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={chartData} margin={{ top: 8, right: 12, left: 4, bottom: 0 }}>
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
                tickFormatter={(value: number) => formatCompactAxisTick(value, currency)}
              />
              <Tooltip
                cursor={{ fill: "var(--secondary)", fillOpacity: 0.5 }}
                content={({ active, payload }) => {
                  const datum = payload?.[0]?.payload as EvolutionDatum | undefined;
                  if (!active || !datum) return null;
                  return (
                    <ChartTooltipBox
                      title={formatIsoMonthLabel(datum.raw.mes)}
                      rows={buildEvolutionTooltipRows(datum, currency, rateLabel)}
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

              {currency === "ARS" ? (
                <>
                  <Bar
                    dataKey="ingresos"
                    radius={[4, 4, 0, 0]}
                    maxBarSize={24}
                    className="cursor-pointer"
                    onClick={(_data, index) => handleSelectBar(index)}
                  >
                    {chartData.map((entry) => (
                      <Cell
                        key={`in-${entry.mes}`}
                        fill="var(--primary)"
                        fillOpacity={entry.mes === selectedMonthIso ? 1 : 0.72}
                      />
                    ))}
                  </Bar>
                  <Bar
                    dataKey="egresos"
                    radius={[4, 4, 0, 0]}
                    maxBarSize={24}
                    className="cursor-pointer"
                    onClick={(_data, index) => handleSelectBar(index)}
                  >
                    {chartData.map((entry) => (
                      <Cell
                        key={`out-${entry.mes}`}
                        fill="var(--expense)"
                        fillOpacity={entry.mes === selectedMonthIso ? 1 : 0.72}
                      />
                    ))}
                  </Bar>
                  <Line
                    type="monotone"
                    dataKey="ahorro"
                    stroke="var(--foreground)"
                    strokeWidth={2}
                    dot={{ r: 3, fill: "var(--card)", stroke: "var(--foreground)", strokeWidth: 2 }}
                    activeDot={{ r: 5 }}
                  />
                </>
              ) : (
                <Bar
                  dataKey="ahorro"
                  radius={[4, 4, 0, 0]}
                  maxBarSize={32}
                  className="cursor-pointer"
                  onClick={(_data, index) => handleSelectBar(index)}
                >
                  {chartData.map((entry) => (
                    <Cell
                      key={`usd-${entry.mes}`}
                      fill={(entry.ahorro ?? 0) < 0 ? "var(--expense)" : "var(--primary)"}
                      fillOpacity={entry.mes === selectedMonthIso ? 1 : 0.75}
                    />
                  ))}
                </Bar>
              )}
            </ComposedChart>
          </ResponsiveContainer>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
          {currency === "ARS" ? (
            <div className="flex flex-wrap items-center gap-4">
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-xs bg-primary" /> Ingresos
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-xs bg-expense" /> Egresos
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-0.5 w-3.5 bg-foreground" /> Ahorro neto
              </span>
            </div>
          ) : (
            <div className="flex flex-wrap items-center gap-4">
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-xs bg-primary" /> Superávit USD
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-xs bg-expense" /> Déficit USD
              </span>
            </div>
          )}

          {currency === "USD" && missingSnapshotsCount > 0 && (
            <span>
              {missingSnapshotsCount === 1
                ? "1 mes pasado sin snapshot de cotización."
                : `${missingSnapshotsCount} meses pasados sin snapshot de cotización.`}
            </span>
          )}
        </div>
      </div>
    </ChartCard>
  );
}
