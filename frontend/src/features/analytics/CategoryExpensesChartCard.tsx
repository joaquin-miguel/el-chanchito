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
import { ChartCard, ChartTooltipBox, type TooltipRow } from "@/features/analytics/ChartCard";
import {
  centsToChartNumber,
  convertArsToUsdCents,
  formatArsAsUsd,
  formatCompactAxisTick,
  resolveChartClickIndex,
  toChartNumber,
} from "@/features/analytics/chart-format";
import { SegmentedToggle } from "@/shared/components/SegmentedToggle";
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

export interface SelectedCategoryFilter {
  id: number;
  name: string;
}

interface CategoryExpensesChartCardProps {
  breakdown: CategoryBreakdown | undefined;
  currency: CurrencyCode;
  scope: CategoryScope;
  periodLabel: string;
  selectedCategoryId: number | null;
  isLoading: boolean;
  isError: boolean;
  onChangeScope: (scope: CategoryScope) => void;
  onToggleCategory: (category: SelectedCategoryFilter) => void;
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
  selectedCategoryId,
  isLoading,
  isError,
  onChangeScope,
  onToggleCategory,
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

  function handleChartClick(index: number | string | null | undefined): void {
    const resolvedIndex = resolveChartClickIndex(index);
    const clicked = resolvedIndex !== null ? chartData[resolvedIndex] : undefined;
    if (clicked) {
      onToggleCategory({ id: clicked.categoriaId, name: clicked.nombre });
    }
  }

  return (
    <ChartCard
      title="Gastos por categoría"
      description={`${periodLabel} · Hacé clic en una categoría para filtrar el tablero.`}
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
              className="cursor-pointer"
              onClick={(state) => {
                if (!state.isTooltipActive) return;
                handleChartClick(state.activeTooltipIndex);
              }}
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
                  const isSelected = selectedCategoryId === datum.categoriaId;
                  return (
                    <ChartTooltipBox
                      title={datum.raw.categoria_nombre}
                      badge={formatPercentageDisplay(datum.raw.porcentaje)}
                      rows={buildCategoryTooltipRows(datum.raw, currency, singleMonthRate)}
                      footer={
                        isSelected
                          ? "Filtro activo · Clic para quitar"
                          : "Clic para filtrar todo el tablero"
                      }
                    />
                  );
                }}
              />
              <Bar dataKey="value" radius={[0, 4, 4, 0]} maxBarSize={18}>
                {chartData.map((entry, index) => {
                  const hasSelection = selectedCategoryId !== null;
                  const isSelected = selectedCategoryId === entry.categoriaId;
                  const fill = hasSelection
                    ? isSelected
                      ? "var(--ring)"
                      : "var(--muted-foreground)"
                    : CATEGORY_CHART_COLORS[Math.min(index, CATEGORY_CHART_COLORS.length - 1)];
                  return (
                    <Cell
                      key={entry.categoriaId}
                      fill={fill}
                      fillOpacity={hasSelection && !isSelected ? 0.22 : 1}
                    />
                  );
                })}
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
