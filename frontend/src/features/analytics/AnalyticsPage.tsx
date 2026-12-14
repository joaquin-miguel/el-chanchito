import { useMemo, useState } from "react";
import { Activity, AlertCircle, Lock, PiggyBank, Wallet } from "lucide-react";

import { buildAnalyticsKpis, type KpiTone } from "@/features/analytics/analytics-kpis";
import {
  CategoryExpensesChartCard,
  type CategoryScope,
} from "@/features/analytics/CategoryExpensesChartCard";
import { SegmentedToggle } from "@/features/analytics/ChartCard";
import { REFERENCE_DOLLAR_LABELS } from "@/features/analytics/chart-format";
import {
  useAnalyticsCategoriesQuery,
  useAnalyticsEvolutionQuery,
  useAnalyticsSummaryQuery,
} from "@/features/analytics/queries";
import { SavingsEvolutionCard } from "@/features/analytics/SavingsEvolutionCard";
import { KpiCard } from "@/shared/components/KpiCard";
import { MonthSelector } from "@/shared/components/MonthSelector";
import { useArtToday } from "@/shared/hooks/useArtToday";
import { formatMonthLabel, formatYearMonthStartIso, type YearMonth } from "@/shared/lib/dates";
import { formatRate, type CurrencyCode } from "@/shared/lib/money";

const CURRENCY_OPTIONS = [
  { value: "ARS" as const, label: "ARS" },
  { value: "USD" as const, label: "USD" },
];

const KPI_TONE_CLASS: Record<KpiTone, string | undefined> = {
  positive: "text-primary",
  negative: "text-expense",
  neutral: undefined,
  muted: "text-muted-foreground",
};

export function AnalyticsPage() {
  const { currentMonth } = useArtToday();

  const [selectedMonth, setSelectedMonth] = useState<YearMonth>(currentMonth);
  const [currency, setCurrency] = useState<CurrencyCode>("ARS");
  const [evolutionMonths, setEvolutionMonths] = useState(12);
  const [categoryScope, setCategoryScope] = useState<CategoryScope>("month");

  const monthLabel = formatMonthLabel(selectedMonth);
  const selectedMonthIso = formatYearMonthStartIso(selectedMonth);
  const categoryPeriodLabel =
    categoryScope === "month"
      ? monthLabel
      : selectedMonth.year === currentMonth.year
        ? `${selectedMonth.year} (acumulado YTD)`
        : `Año ${selectedMonth.year}`;

  const summaryQuery = useAnalyticsSummaryQuery(selectedMonth);
  const evolutionQuery = useAnalyticsEvolutionQuery({ ...selectedMonth, months: evolutionMonths });
  const categoriesQuery = useAnalyticsCategoriesQuery(
    categoryScope === "month" ? selectedMonth : { year: selectedMonth.year },
  );

  const summary = summaryQuery.data;
  const evolution = evolutionQuery.data;
  const rateLabel = summary ? REFERENCE_DOLLAR_LABELS[summary.dolar_referencia] : "MEP";

  const kpis = useMemo(
    () => buildAnalyticsKpis(summary, evolution, currency, evolutionMonths),
    [summary, evolution, currency, evolutionMonths],
  );

  const hasHeaderError = summaryQuery.isError || evolutionQuery.isError;

  return (
    <section className="space-y-4">
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-foreground">Análisis</h1>
          <p className="text-sm text-muted-foreground">
            Tablero conectado · {monthLabel}
            {summary?.cotizacion_usd
              ? ` · ${rateLabel} ${formatRate(summary.cotizacion_usd)}`
              : summary
                ? " · Sin cotización registrada en este mes"
                : ""}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <MonthSelector
            selectedMonth={selectedMonth}
            todayMonth={currentMonth}
            onChange={setSelectedMonth}
            todayButtonPosition="left"
          />
          <SegmentedToggle
            value={currency}
            options={CURRENCY_OPTIONS}
            ariaLabel="Moneda de visualización"
            onChange={setCurrency}
          />
        </div>
      </div>

      {hasHeaderError && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-md border border-destructive/30 bg-destructive/10 px-3 py-2 text-sm text-destructive"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>No se pudieron cargar los indicadores de {monthLabel}. Verificá la conexión con la API.</span>
        </div>
      )}

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <KpiCard
          label={`Ahorro acumulado (${evolutionMonths}m)`}
          value={
            evolutionQuery.isError || !kpis.accumulatedSavings
              ? "—"
              : kpis.accumulatedSavings.value
          }
          hint={
            evolutionQuery.isError
              ? "Error al cargar"
              : (kpis.accumulatedSavings?.hint ?? "Cargando…")
          }
          icon={PiggyBank}
          valueClassName={
            evolutionQuery.isError || !kpis.accumulatedSavings
              ? "text-muted-foreground"
              : KPI_TONE_CLASS[kpis.accumulatedSavings.tone]
          }
        />
        <KpiCard
          label="Compromiso fijo + cuotas"
          value={summaryQuery.isError || !kpis.committedRatio ? "—" : kpis.committedRatio.value}
          hint={
            summaryQuery.isError ? "Error al cargar" : (kpis.committedRatio?.hint ?? "Cargando…")
          }
          icon={Lock}
          valueClassName={
            summaryQuery.isError || !kpis.committedRatio
              ? "text-muted-foreground"
              : KPI_TONE_CLASS[kpis.committedRatio.tone]
          }
        />
        <KpiCard
          label="Egresos vs promedio"
          value={hasHeaderError || !kpis.expensesVsAverage ? "—" : kpis.expensesVsAverage.value}
          hint={
            hasHeaderError ? "Error al cargar" : (kpis.expensesVsAverage?.hint ?? "Cargando…")
          }
          icon={Activity}
          valueClassName={
            hasHeaderError || !kpis.expensesVsAverage
              ? "text-muted-foreground"
              : KPI_TONE_CLASS[kpis.expensesVsAverage.tone]
          }
        />
        <KpiCard
          label={`Costo de vida prom. (${evolutionMonths}m)`}
          value={
            evolutionQuery.isError || !kpis.averageLivingCost ? "—" : kpis.averageLivingCost.value
          }
          hint={
            evolutionQuery.isError
              ? "Error al cargar"
              : (kpis.averageLivingCost?.hint ?? "Cargando…")
          }
          icon={Wallet}
          valueClassName={
            evolutionQuery.isError || !kpis.averageLivingCost
              ? "text-muted-foreground"
              : KPI_TONE_CLASS[kpis.averageLivingCost.tone]
          }
        />
      </div>

      {/* Single-screen desktop layout: Evolution (7 cols) + Categories (5 cols) */}
      <div className="grid gap-4 lg:grid-cols-12 lg:items-stretch">
        <div className="lg:col-span-7">
          <SavingsEvolutionCard
            evolution={evolution}
            currency={currency}
            months={evolutionMonths}
            selectedMonthIso={selectedMonthIso}
            isLoading={evolutionQuery.isLoading}
            isError={evolutionQuery.isError}
            onChangeMonths={setEvolutionMonths}
            onSelectMonth={setSelectedMonth}
          />
        </div>
        <div className="lg:col-span-5">
          <CategoryExpensesChartCard
            breakdown={categoriesQuery.data}
            currency={currency}
            scope={categoryScope}
            periodLabel={categoryPeriodLabel}
            isLoading={categoriesQuery.isLoading}
            isError={categoriesQuery.isError}
            onChangeScope={setCategoryScope}
          />
        </div>
      </div>
    </section>
  );
}
