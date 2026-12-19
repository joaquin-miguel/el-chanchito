import { BarChart3 } from "lucide-react";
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

import type { CategoryBreakdown, CategoryExpenseItem } from "@/features/analytics/api";
import { ChartCard, ChartTooltipBox, SegmentedToggle, type TooltipRow } from "@/features/analytics/ChartCard";
import {
  centsToChartNumber,
  convertArsToUsdCents,
  formatArsAsUsd,
  formatCompactAxisTick,
  toChartNumber,
} from "@/features/analytics/chart-format";
import {
  formatMoney,
  formatPercentageDisplay,
  parseAmountToCents,
  type CurrencyCode,
} from "@/shared/lib/money";

export type CategoryScope = "month" | "year";

const SCOPE_OPTIONS = [
  { value: "month" as const, label: "Mes" },
  { value: "year" as const, label: "Año" },
];

// Ordered darkest-to-lightest so ranked spending bars fade from charcoal through warm gray to soft rose.
const CATEGORY_CHART_COLORS: readonly string[] = [
  "var(--chart-1)",
  "var(--chart-2)",
  "var(--chart-3)",
  "var(--chart-4)",
  "var(--chart-5)",
  "var(--chart-6)",
];

interface CategoryExpensesChartCardProps {
  breakdown: CategoryBreakdown | undefined;
  currency: CurrencyCode;
  scope: CategoryScope;
  periodLabel: string;
  isLoading: boolean;
  isError: boolean;
  onChangeScope: (scope: CategoryScope) => void;
}

interface CategoryDatum {
  categoriaId: number;
  nombre: string;
  value: number;
  raw: CategoryExpenseItem;
}

function buildCategoryTooltipRows(
  item: CategoryExpenseItem,
  currency: CurrencyCode,
  singleMonthRate: string | null,
): TooltipRow[] {
  const hasFixedUsd = parseAmountToCents(item.gastos_fijos_usd) > 0n;
  const hasInstallmentsUsd = parseAmountToCents(item.cuotas_usd) > 0n;
  const convertedUsd =
    currency === "USD" ? formatArsAsUsd(item.total_ars_eq, singleMonthRate) : null;

  const rows: TooltipRow[] = [
    { label: "Variables", value: formatMoney(item.gastos_variables_ars, "ARS") },
    {
      label: "Fijos",
      value: `${formatMoney(item.gastos_fijos_ars, "ARS")}${hasFixedUsd ? ` + ${formatMoney(item.gastos_fijos_usd, "USD")}` : ""}`,
    },
    {
      label: "Cuotas",
      value: `${formatMoney(item.cuotas_ars, "ARS")}${hasInstallmentsUsd ? ` + ${formatMoney(item.cuotas_usd, "USD")}` : ""}`,
    },
    {
      label: convertedUsd
        ? "Total valuado USD"
        : item.total_ars_eq !== null
          ? "Total consolidado"
          : "Total ARS nativo",
      value: convertedUsd ?? formatMoney(item.total_ars_eq ?? item.total_ars, "ARS"),
      tone: "strong",
      divider: true,
    },
  ];
  if (item.total_ars_eq === null && parseAmountToCents(item.total_usd) > 0n) {
    rows.push({
      label: "USD sin cotización",
      value: formatMoney(item.total_usd, "USD"),
      tone: "muted",
    });
  }
  return rows;
}

export function CategoryExpensesChartCard({
  breakdown,
  currency,
  scope,
  periodLabel,
  isLoading,
  isError,
  onChangeScope,
}: CategoryExpensesChartCardProps) {
  const items = breakdown?.items ?? [];
  const singleMonthRate = breakdown?.cotizacion_usd ?? null;
  const canDisplayInUsd = currency === "USD" && singleMonthRate !== null && breakdown?.total_ars_eq !== null;
  const usesUsdOnlyFallback =
    breakdown !== undefined &&
    breakdown.total_ars_eq === null &&
    parseAmountToCents(breakdown.total_ars) === 0n &&
    parseAmountToCents(breakdown.total_usd) > 0n;
  const axisCurrency: CurrencyCode = canDisplayInUsd || usesUsdOnlyFallback ? "USD" : "ARS";

  const chartData: CategoryDatum[] = items.map((item) => {
    const value = canDisplayInUsd
      ? (centsToChartNumber(convertArsToUsdCents(item.total_ars_eq, singleMonthRate)) ?? 0)
      : (toChartNumber(
          usesUsdOnlyFallback ? item.total_usd : (item.total_ars_eq ?? item.total_ars),
        ) ?? 0);
    return { categoriaId: item.categoria_id, nombre: item.categoria_nombre, value, raw: item };
  });

  // Compact height keeps both dashboard charts aligned inside a single desktop screen.
  const chartHeight = Math.min(288, Math.max(224, chartData.length * 28 + 20));
  const periodTotalUsd = canDisplayInUsd
    ? formatArsAsUsd(breakdown?.total_ars_eq ?? null, singleMonthRate)
    : null;

  return (
    <ChartCard
      title="Gastos por categoría"
      description={`${periodLabel} · Variables, fijos y cuotas.`}
      headerControl={
        <SegmentedToggle
          value={scope}
          options={SCOPE_OPTIONS}
          ariaLabel="Período de categorías"
          onChange={onChangeScope}
        />
      }
      isLoading={isLoading}
      loadingLabel="Calculando distribución…"
      isError={isError}
      errorMessage="No se pudo cargar el desglose por categoría."
      isEmpty={chartData.length === 0}
      emptyIcon={BarChart3}
      emptyMessage={`Sin gastos registrados en ${periodLabel}.`}
    >
      <div className="flex flex-1 flex-col justify-between gap-3">
        <div style={{ height: `${chartHeight}px` }} className="w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={chartData}
              layout="vertical"
              margin={{ top: 4, right: 12, left: 4, bottom: 4 }}
            >
              <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" horizontal={false} />
              <XAxis
                type="number"
                tick={{ fontSize: 11, fill: "var(--muted-foreground)" }}
                axisLine={false}
                tickLine={false}
                tickFormatter={(value: number) => formatCompactAxisTick(value, axisCurrency)}
              />
              <YAxis
                type="category"
                dataKey="nombre"
                width={96}
                tick={{ fontSize: 11, fill: "var(--foreground)" }}
                axisLine={false}
                tickLine={false}
              />
              <Tooltip
                cursor={{ fill: "var(--secondary)", fillOpacity: 0.5 }}
                content={({ active, payload }) => {
                  const datum = payload?.[0]?.payload as CategoryDatum | undefined;
                  if (!active || !datum) return null;
                  return (
                    <ChartTooltipBox
                      title={datum.raw.categoria_nombre}
                      badge={formatPercentageDisplay(datum.raw.porcentaje)}
                      rows={buildCategoryTooltipRows(datum.raw, currency, singleMonthRate)}
                    />
                  );
                }}
              />
              <Bar dataKey="value" radius={[0, 4, 4, 0]} maxBarSize={18}>
                {chartData.map((entry, index) => (
                  <Cell
                    key={entry.categoriaId}
                    fill={CATEGORY_CHART_COLORS[Math.min(index, CATEGORY_CHART_COLORS.length - 1)]}
                  />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>

        {breakdown && (
          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border pt-2.5 text-xs tabular-nums text-muted-foreground">
            <span>
              Total período:{" "}
              <strong className="text-foreground">
                {periodTotalUsd ?? formatMoney(breakdown.total_ars_eq ?? breakdown.total_ars, "ARS")}
              </strong>
              {!periodTotalUsd &&
                breakdown.total_ars_eq === null &&
                parseAmountToCents(breakdown.total_usd) > 0n &&
                ` + ${formatMoney(breakdown.total_usd, "USD")}`}
            </span>
            {currency === "USD" && !canDisplayInUsd && (
              <span>
                {scope === "year" ? "Vista anual en ARS (múltiples cierres)." : "Sin cotización en este mes."}
              </span>
            )}
          </div>
        )}
      </div>
    </ChartCard>
  );
}
