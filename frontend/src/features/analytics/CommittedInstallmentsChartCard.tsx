import { CreditCard, X } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import type { CommittedInstallmentMonth, CommittedInstallments } from "@/features/analytics/api";
import { ChartCard, ChartTooltipBox, SegmentedToggle, type TooltipRow } from "@/features/analytics/ChartCard";
import {
  centsToChartNumber,
  convertArsToUsdCents,
  formatArsAsUsd,
  formatCompactAxisTick,
  REFERENCE_DOLLAR_LABELS,
  toChartNumber,
} from "@/features/analytics/chart-format";
import { formatIsoMonthLabel, formatShortIsoMonthLabel } from "@/shared/lib/dates";
import { formatMoney, parseAmountToCents, type CurrencyCode } from "@/shared/lib/money";

const HORIZON_OPTIONS = [
  { value: 6, label: "6m" },
  { value: 12, label: "12m" },
  { value: 24, label: "24m" },
] as const;

interface CommittedInstallmentsChartCardProps {
  committed: CommittedInstallments | undefined;
  currency: CurrencyCode;
  months: number;
  selectedCategoryName: string | null;
  isLoading: boolean;
  isError: boolean;
  onChangeMonths: (months: number) => void;
  onClearCategoryFilter: () => void;
}

interface CommittedDatum {
  mes: string;
  shortLabel: string;
  value: number;
  raw: CommittedInstallmentMonth;
}

function buildCommittedTooltipRows(
  entry: CommittedInstallmentMonth,
  currency: CurrencyCode,
  rate: string | null,
  rateLabel: string,
): TooltipRow[] {
  const hasUsd = parseAmountToCents(entry.total_usd) > 0n;
  const rows: TooltipRow[] = [
    { label: "Cuotas activas", value: String(entry.cantidad_cuotas), tone: "strong" },
    { label: "Comprometido ARS", value: formatMoney(entry.total_ars, "ARS") },
  ];
  if (hasUsd) {
    rows.push({ label: "Comprometido USD", value: formatMoney(entry.total_usd, "USD") });
  }
  const usdEq = currency === "USD" ? formatArsAsUsd(entry.total_ars_eq, rate) : null;
  if (usdEq) {
    rows.push({ label: `Equiv. USD (${rateLabel})`, value: usdEq, tone: "strong", divider: true });
  } else if (hasUsd && entry.total_ars_eq !== null) {
    rows.push({
      label: `Equiv. ARS (${rateLabel})`,
      value: formatMoney(entry.total_ars_eq, "ARS"),
      tone: "strong",
      divider: true,
    });
  }
  return rows;
}

export function CommittedInstallmentsChartCard({
  committed,
  currency,
  months,
  selectedCategoryName,
  isLoading,
  isError,
  onChangeMonths,
  onClearCategoryFilter,
}: CommittedInstallmentsChartCardProps) {
  const items = committed?.items ?? [];
  const rate = committed?.cotizacion_usd ?? null;
  const rateLabel = committed ? REFERENCE_DOLLAR_LABELS[committed.dolar_referencia] : "MEP";
  const canDisplayInUsd = currency === "USD" && rate !== null && committed?.total_ars_eq !== null;
  const usesUsdOnlyFallback =
    committed !== undefined &&
    committed.total_ars_eq === null &&
    parseAmountToCents(committed.total_ars) === 0n &&
    parseAmountToCents(committed.total_usd) > 0n;
  const axisCurrency: CurrencyCode = canDisplayInUsd || usesUsdOnlyFallback ? "USD" : "ARS";

  const chartData: CommittedDatum[] = items.map((entry) => ({
    mes: entry.mes,
    shortLabel: formatShortIsoMonthLabel(entry.mes),
    value: canDisplayInUsd
      ? (centsToChartNumber(convertArsToUsdCents(entry.total_ars_eq, rate)) ?? 0)
      : (toChartNumber(
          usesUsdOnlyFallback ? entry.total_usd : (entry.total_ars_eq ?? entry.total_ars),
        ) ?? 0),
    raw: entry,
  }));

  const isEmpty = !items.some((entry) => entry.cantidad_cuotas > 0);
  const totalDisplay = canDisplayInUsd
    ? formatArsAsUsd(committed?.total_ars_eq ?? null, rate)
    : committed
      ? formatMoney(committed.total_ars_eq ?? committed.total_ars, "ARS")
      : null;

  return (
    <ChartCard
      title="Cuotas comprometidas a futuro"
      description={`Próximos ${months} meses desde el mes seleccionado.`}
      headerBadge={
        selectedCategoryName ? (
          <button
            type="button"
            onClick={onClearCategoryFilter}
            className="inline-flex items-center gap-1 rounded-full bg-accent px-2.5 py-0.5 text-xs font-medium text-accent-foreground transition-colors hover:bg-accent/80"
          >
            <span>Categoría: {selectedCategoryName}</span>
            <X className="h-3 w-3" aria-hidden="true" />
          </button>
        ) : undefined
      }
      headerControl={
        <SegmentedToggle
          value={months}
          options={HORIZON_OPTIONS}
          ariaLabel="Horizonte de cuotas"
          onChange={onChangeMonths}
        />
      }
      isLoading={isLoading}
      loadingLabel="Proyectando cuotas…"
      isError={isError}
      errorMessage="No se pudo cargar el calendario de cuotas comprometidas."
      isEmpty={isEmpty}
      emptyIcon={CreditCard}
      emptyMessage={
        selectedCategoryName
          ? `Sin cuotas futuras comprometidas en "${selectedCategoryName}".`
          : `Sin cuotas comprometidas en los próximos ${months} meses.`
      }
    >
      <div className="space-y-3">
        <div className="h-60 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={chartData} margin={{ top: 8, right: 12, left: 4, bottom: 0 }}>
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
                tickFormatter={(value: number) => formatCompactAxisTick(value, axisCurrency)}
              />
              <Tooltip
                cursor={{ fill: "var(--secondary)", fillOpacity: 0.5 }}
                content={({ active, payload }) => {
                  const datum = payload?.[0]?.payload as CommittedDatum | undefined;
                  if (!active || !datum) return null;
                  return (
                    <ChartTooltipBox
                      title={formatIsoMonthLabel(datum.raw.mes)}
                      rows={buildCommittedTooltipRows(datum.raw, currency, rate, rateLabel)}
                    />
                  );
                }}
              />
              <Bar
                dataKey="value"
                fill="var(--expense)"
                fillOpacity={0.85}
                radius={[4, 4, 0, 0]}
                maxBarSize={28}
              />
            </BarChart>
          </ResponsiveContainer>
        </div>

        {committed && totalDisplay && (
          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border pt-2.5 text-xs tabular-nums text-muted-foreground">
            <span>
              Comprometido ({months}m): <strong className="text-foreground">{totalDisplay}</strong>
              {!canDisplayInUsd &&
                committed.total_ars_eq === null &&
                parseAmountToCents(committed.total_usd) > 0n &&
                ` + ${formatMoney(committed.total_usd, "USD")}`}
            </span>
            {parseAmountToCents(committed.total_usd) > 0n && committed.total_ars_eq !== null && (
              <span>Incluye {formatMoney(committed.total_usd, "USD")}</span>
            )}
          </div>
        )}
      </div>
    </ChartCard>
  );
}
