import type { ReactNode } from "react";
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
import { ChartCard, ChartTooltipBox, type TooltipRow } from "@/features/analytics/ChartCard";
import {
  centsToChartNumber,
  convertArsCentsToUsdCents,
  formatCompactAxisTick,
  REFERENCE_DOLLAR_LABELS,
  resolveChartClickIndex,
  toChartNumber,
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
  formatCents,
  formatMoney,
  formatRate,
  parseAmountToCents,
  type CurrencyCode,
} from "@/shared/lib/money";

const HORIZON_OPTIONS = [
  { value: 6, label: "6m" },
  { value: 12, label: "12m" },
] as const;

interface SavingsEvolutionCardProps {
  evolution: MonthlyEvolution | undefined;
  currency: CurrencyCode;
  months: number;
  selectedMonthIso: string;
  selectedCategoryName: string | null;
  averageCategoryExpense: number | null;
  budgetReferenceValue: number | null;
  budgetReferenceLabel: string | null;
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
  egresosUsdCents: bigint | null;
  hasUnvaluedUsdExpense: boolean;
  ingresos: number | null;
  egresos: number | null;
  ahorro: number | null;
  raw: MonthlyEvolutionPoint;
}

interface EvolutionCardMeta {
  title: string;
  description: string;
  emptyMessage: string;
}

function buildEvolutionCardMeta(
  selectedCategoryName: string | null,
  currency: CurrencyCode,
  rateLabel: string,
  months: number,
): EvolutionCardMeta {
  if (selectedCategoryName !== null) {
    return {
      title:
        currency === "ARS"
          ? `Evolución mensual · ${selectedCategoryName} (ARS)`
          : `Evolución mensual · ${selectedCategoryName} (USD ${rateLabel})`,
      description:
        "Gasto mensual del rubro sin recortar la ventana · Hacé clic en un mes para inspeccionarlo.",
      emptyMessage: `Sin gastos en ${selectedCategoryName} en este período (${months}m).`,
    };
  }
  return {
    title:
      currency === "ARS"
        ? "Evolución mensual de flujo y ahorro (ARS)"
        : `Evolución mensual de ahorro valuado en USD (${rateLabel})`,
    description:
      "Hacé clic en cualquier mes del gráfico para sincronizar el tablero sin cambiar la ventana.",
    emptyMessage: `Sin movimientos registrados en este período (${months}m).`,
  };
}

function buildEvolutionDatum(
  point: MonthlyEvolutionPoint,
  currency: CurrencyCode,
  isCategoryFiltered: boolean,
): EvolutionDatum {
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
  const hasUsdExpense = parseAmountToCents(point.egresos_usd) !== 0n;
  const hasPointExpense = parseAmountToCents(point.egresos_ars) !== 0n || hasUsdExpense;
  const hasUnvaluedUsdExpense = hasUsdExpense && point.cotizacion_usd === null;
  const egresosUsdCents = hasPointExpense
    ? convertArsCentsToUsdCents(egresosArsCents, point.cotizacion_usd)
    : 0n;

  // Keep category ARS bars aligned with KPIs: omit bars with unvalued USD instead of plotting `$0`.
  let ingresos: number | null = null;
  let egresos: number | null = null;
  let ahorro: number | null = null;

  if (isCategoryFiltered) {
    if (currency === "ARS") {
      egresos = hasUnvaluedUsdExpense ? null : centsToChartNumber(egresosArsCents);
    } else {
      egresos = centsToChartNumber(egresosUsdCents);
    }
  } else if (currency === "ARS") {
    ingresos = centsToChartNumber(ingresosArsCents);
    egresos = centsToChartNumber(egresosArsCents);
    ahorro = toChartNumber(point.ahorro_ars_eq ?? point.ahorro_ars);
  } else {
    ahorro = toChartNumber(point.ahorro_usd_eq);
  }

  return {
    mes: point.mes,
    shortLabel: formatShortIsoMonthLabel(point.mes),
    ingresosArsCents,
    egresosArsCents,
    egresosUsdCents,
    hasUnvaluedUsdExpense,
    ingresos,
    egresos,
    ahorro,
    raw: point,
  };
}

function buildCategoryEvolutionTooltipRows(
  datum: EvolutionDatum,
  currency: CurrencyCode,
  rateLabel: string,
  categoryName: string,
): TooltipRow[] {
  const { raw } = datum;
  const hasUsdExpense = parseAmountToCents(raw.egresos_usd) > 0n;
  const isConsolidated = raw.cotizacion_usd !== null;

  if (currency === "USD") {
    const rows: TooltipRow[] = [
      {
        label: `Gasto en ${categoryName} (USD)`,
        value:
          datum.egresosUsdCents !== null
            ? formatCents(datum.egresosUsdCents, "USD")
            : "Sin cotización",
        tone: "strong",
      },
      { label: "Gasto ARS nativo", value: formatMoney(raw.egresos_ars, "ARS") },
    ];
    if (hasUsdExpense) {
      rows.push({ label: "Gasto USD nativo", value: formatMoney(raw.egresos_usd, "USD") });
    }
    return rows;
  }

  if (datum.hasUnvaluedUsdExpense) {
    return [
      { label: `Gasto en ${categoryName} (ARS eq.)`, value: "Sin cotización", tone: "strong" },
      { label: "Gasto ARS nativo", value: formatMoney(raw.egresos_ars, "ARS") },
      { label: "USD sin cotización", value: formatMoney(raw.egresos_usd, "USD"), tone: "muted" },
    ];
  }

  const rows: TooltipRow[] = [
    {
      label: isConsolidated ? `Gasto en ${categoryName} (ARS eq.)` : `Gasto en ${categoryName} (ARS)`,
      value: formatCents(datum.egresosArsCents, "ARS"),
      tone: "strong",
    },
  ];
  if (isConsolidated && datum.egresosUsdCents !== null) {
    rows.push({
      label: `Equiv. USD (${rateLabel})`,
      value: formatCents(datum.egresosUsdCents, "USD"),
      tone: "muted",
    });
  }
  return rows;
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
      tone: "income",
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

interface EvolutionLegendProps {
  selectedCategoryName: string | null;
  currency: CurrencyCode;
  hasAverageLine: boolean;
  budgetReferenceLabel: string | null;
  unvaluedMonthsCount: number;
}

function EvolutionLegend({
  selectedCategoryName,
  currency,
  hasAverageLine,
  budgetReferenceLabel,
  unvaluedMonthsCount,
}: EvolutionLegendProps) {
  let itemsNode: ReactNode;
  if (selectedCategoryName !== null) {
    itemsNode = (
      <div className="flex flex-wrap items-center gap-4">
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-xs bg-ring" /> Gasto en {selectedCategoryName}
        </span>
        {hasAverageLine && (
          <span className="inline-flex items-center gap-1.5">
            <span className="w-3.5 border-t border-dashed border-muted-foreground" /> Promedio del
            período
          </span>
        )}
        {budgetReferenceLabel && (
          <span className="inline-flex items-center gap-1.5 font-medium text-warning">
            <span className="w-3.5 border-t-2 border-dashed border-warning" /> {budgetReferenceLabel}
          </span>
        )}
      </div>
    );
  } else if (currency === "ARS") {
    itemsNode = (
      <div className="flex flex-wrap items-center gap-4">
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-xs bg-income" /> Ingresos
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-xs bg-expense" /> Egresos
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-0.5 w-3.5 bg-foreground" /> Ahorro neto
        </span>
        {budgetReferenceLabel && (
          <span className="inline-flex items-center gap-1.5 font-medium text-warning">
            <span className="w-3.5 border-t-2 border-dashed border-warning" /> {budgetReferenceLabel}
          </span>
        )}
      </div>
    );
  } else {
    itemsNode = (
      <div className="flex flex-wrap items-center gap-4">
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-xs bg-income" /> Superávit USD
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-2.5 w-2.5 rounded-xs bg-expense" /> Déficit USD
        </span>
      </div>
    );
  }

  return (
    <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
      {itemsNode}
      {unvaluedMonthsCount > 0 && (
        <span>
          {unvaluedMonthsCount === 1
            ? "1 mes pasado sin snapshot de cotización."
            : `${unvaluedMonthsCount} meses pasados sin snapshot de cotización.`}
        </span>
      )}
    </div>
  );
}

export function SavingsEvolutionCard({
  evolution,
  currency,
  months,
  selectedMonthIso,
  selectedCategoryName,
  averageCategoryExpense,
  budgetReferenceValue,
  budgetReferenceLabel,
  isLoading,
  isError,
  onChangeMonths,
  onSelectMonth,
}: SavingsEvolutionCardProps) {
  const items = evolution?.items ?? [];
  const rateLabel = evolution ? REFERENCE_DOLLAR_LABELS[evolution.dolar_referencia] : "MEP";
  const isCategoryFiltered = selectedCategoryName !== null;

  // Keep ARS bars and net savings line on the exact same basis (`ingresos - egresos === ahorro`).
  const chartData: EvolutionDatum[] = items.map((point) =>
    buildEvolutionDatum(point, currency, isCategoryFiltered),
  );

  const unvaluedMonthsCount =
    currency === "USD"
      ? items.filter((item) => item.cotizacion_usd === null).length
      : isCategoryFiltered
        ? chartData.filter((datum) => datum.hasUnvaluedUsdExpense).length
        : 0;

  const isEmpty = !items.some(
    (item) =>
      parseAmountToCents(item.ingresos_ars) !== 0n ||
      parseAmountToCents(item.egresos_ars) !== 0n ||
      parseAmountToCents(item.ingresos_usd) !== 0n ||
      parseAmountToCents(item.egresos_usd) !== 0n,
  );

  function handleChartClick(index: number | string | null | undefined): void {
    const resolvedIndex = resolveChartClickIndex(index);
    const clicked = resolvedIndex !== null ? chartData[resolvedIndex] : undefined;
    const parsed = clicked ? parseIsoYearMonth(clicked.mes) : null;
    if (parsed) {
      onSelectMonth(parsed);
    }
  }

  const cardMeta = buildEvolutionCardMeta(selectedCategoryName, currency, rateLabel, months);
  const averageLineValue =
    isCategoryFiltered && averageCategoryExpense !== null && averageCategoryExpense > 0
      ? averageCategoryExpense
      : null;
  const activeBudgetLineValue =
    budgetReferenceValue !== null &&
    budgetReferenceValue > 0 &&
    (isCategoryFiltered || currency === "ARS")
      ? budgetReferenceValue
      : null;

  return (
    <ChartCard
      title={cardMeta.title}
      description={cardMeta.description}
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
      emptyMessage={cardMeta.emptyMessage}
    >
      <div className="flex flex-1 flex-col justify-between gap-3">
        <div className="h-64 w-full">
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
                      rows={
                        selectedCategoryName !== null
                          ? buildCategoryEvolutionTooltipRows(
                              datum,
                              currency,
                              rateLabel,
                              selectedCategoryName,
                            )
                          : buildEvolutionTooltipRows(datum, currency, rateLabel)
                      }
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
              {activeBudgetLineValue !== null && (
                <ReferenceLine
                  y={activeBudgetLineValue}
                  stroke="var(--warning)"
                  strokeWidth={1.5}
                  strokeDasharray="6 4"
                  ifOverflow="extendDomain"
                />
              )}

              {isCategoryFiltered ? (
                <>
                  {averageLineValue !== null && (
                    <ReferenceLine
                      y={averageLineValue}
                      stroke="var(--muted-foreground)"
                      strokeDasharray="4 4"
                    />
                  )}
                  <Bar dataKey="egresos" radius={[4, 4, 0, 0]} maxBarSize={32}>
                    {chartData.map((entry) => (
                      <Cell
                        key={`cat-${entry.mes}`}
                        fill="var(--ring)"
                        fillOpacity={entry.mes === selectedMonthIso ? 1 : 0.42}
                      />
                    ))}
                  </Bar>
                </>
              ) : currency === "ARS" ? (
                <>
                  <Bar dataKey="ingresos" radius={[4, 4, 0, 0]} maxBarSize={24}>
                    {chartData.map((entry) => (
                      <Cell
                        key={`in-${entry.mes}`}
                        fill="var(--income)"
                        fillOpacity={entry.mes === selectedMonthIso ? 1 : 0.52}
                      />
                    ))}
                  </Bar>
                  <Bar dataKey="egresos" radius={[4, 4, 0, 0]} maxBarSize={24}>
                    {chartData.map((entry) => (
                      <Cell
                        key={`out-${entry.mes}`}
                        fill="var(--expense)"
                        fillOpacity={entry.mes === selectedMonthIso ? 1 : 0.52}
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
                <Bar dataKey="ahorro" radius={[4, 4, 0, 0]} maxBarSize={32}>
                  {chartData.map((entry) => (
                    <Cell
                      key={`usd-${entry.mes}`}
                      fill={(entry.ahorro ?? 0) < 0 ? "var(--expense)" : "var(--income)"}
                      fillOpacity={entry.mes === selectedMonthIso ? 1 : 0.52}
                    />
                  ))}
                </Bar>
              )}
            </ComposedChart>
          </ResponsiveContainer>
        </div>

        <EvolutionLegend
          selectedCategoryName={selectedCategoryName}
          currency={currency}
          hasAverageLine={averageLineValue !== null}
          budgetReferenceLabel={activeBudgetLineValue !== null ? budgetReferenceLabel : null}
          unvaluedMonthsCount={unvaluedMonthsCount}
        />
      </div>
    </ChartCard>
  );
}
