import { useMemo, useState } from "react";
import { Activity, AlertCircle, Filter, Lock, PiggyBank, Wallet, X } from "lucide-react";

import { buildAnalyticsKpis, type KpiTone } from "@/features/analytics/analytics-kpis";
import {
  CategoryExpensesChartCard,
  type CategoryScope,
  type SelectedCategoryFilter,
} from "@/features/analytics/CategoryExpensesChartCard";
import {
  centsToChartNumber,
  REFERENCE_DOLLAR_LABELS,
  toChartNumber,
} from "@/features/analytics/chart-format";
import {
  useAnalyticsCategoriesQuery,
  useAnalyticsEvolutionQuery,
  useAnalyticsSummaryQuery,
} from "@/features/analytics/queries";
import { SavingsEvolutionCard } from "@/features/analytics/SavingsEvolutionCard";
import { BudgetProgressCard, useBudgetStatusQuery } from "@/features/budgets";
import { KpiCard } from "@/shared/components/KpiCard";
import { MonthSelector } from "@/shared/components/MonthSelector";
import { SegmentedToggle } from "@/shared/components/SegmentedToggle";
import { useSelectedMonth } from "@/shared/context/selected-month-context";
import { useArtToday } from "@/shared/hooks/useArtToday";
import {
  formatMonthLabel,
  formatYearMonthStartIso,
  shiftYearMonth,
  type YearMonth,
} from "@/shared/lib/dates";
import { formatMoney, formatRate, type CurrencyCode } from "@/shared/lib/money";

const DEFAULT_EVOLUTION_MONTHS = 6;

const CURRENCY_OPTIONS = [
  { value: "ARS" as const, label: "ARS" },
  { value: "USD" as const, label: "USD" },
];

const KPI_TONE_CLASS: Record<KpiTone, string | undefined> = {
  positive: "text-income",
  negative: "text-expense",
  neutral: undefined,
  muted: "text-muted-foreground",
};

function toMonthIndex({ year, month }: YearMonth): number {
  return year * 12 + (month - 1);
}

function isMonthInWindow(target: YearMonth, anchor: YearMonth, months: number): boolean {
  const windowStart = shiftYearMonth(anchor, -(months - 1));
  const targetIdx = toMonthIndex(target);
  return targetIdx >= toMonthIndex(windowStart) && targetIdx <= toMonthIndex(anchor);
}

export function AnalyticsPage() {
  const { currentMonth } = useArtToday();
  const { selectedMonth, setSelectedMonth } = useSelectedMonth();

  const [evolutionMonths, setEvolutionMonths] = useState(DEFAULT_EVOLUTION_MONTHS);
  const [evolutionAnchorMonth, setEvolutionAnchorMonth] = useState<YearMonth>(() => {
    if (isMonthInWindow(selectedMonth, currentMonth, DEFAULT_EVOLUTION_MONTHS)) {
      return currentMonth;
    }
    if (toMonthIndex(selectedMonth) > toMonthIndex(currentMonth)) {
      return selectedMonth;
    }
    return shiftYearMonth(selectedMonth, DEFAULT_EVOLUTION_MONTHS - 1);
  });
  // Guard against overnight ART month rollovers advancing `selectedMonth` outside the stored window.
  const effectiveEvolutionAnchorMonth = isMonthInWindow(
    selectedMonth,
    evolutionAnchorMonth,
    evolutionMonths,
  )
    ? evolutionAnchorMonth
    : toMonthIndex(selectedMonth) > toMonthIndex(evolutionAnchorMonth)
      ? selectedMonth
      : shiftYearMonth(selectedMonth, evolutionMonths - 1);
  const [selectedCategory, setSelectedCategory] = useState<SelectedCategoryFilter | null>(null);
  const [currency, setCurrency] = useState<CurrencyCode>("ARS");
  const [categoryScope, setCategoryScope] = useState<CategoryScope>("month");

  const monthLabel = formatMonthLabel(selectedMonth);
  const selectedMonthIso = formatYearMonthStartIso(selectedMonth);
  const categoryPeriodLabel =
    categoryScope === "month"
      ? monthLabel
      : selectedMonth.year === currentMonth.year
        ? `${selectedMonth.year} (acumulado YTD)`
        : `Año ${selectedMonth.year}`;

  const categoryFilterParam = selectedCategory ? { categoriaId: selectedCategory.id } : {};

  const summaryQuery = useAnalyticsSummaryQuery({ ...selectedMonth, ...categoryFilterParam });
  const evolutionQuery = useAnalyticsEvolutionQuery({
    ...effectiveEvolutionAnchorMonth,
    months: evolutionMonths,
    ...categoryFilterParam,
  });
  const categoriesQuery = useAnalyticsCategoriesQuery(
    categoryScope === "month" ? selectedMonth : { year: selectedMonth.year },
  );
  const budgetStatusQuery = useBudgetStatusQuery(selectedMonth);

  const summary = summaryQuery.data;
  const evolution = evolutionQuery.data;
  const budgetStatus = budgetStatusQuery.data;
  const rateLabel = summary ? REFERENCE_DOLLAR_LABELS[summary.dolar_referencia] : "MEP";
  const isCategoryFiltered = selectedCategory !== null;

  const kpis = useMemo(
    () => buildAnalyticsKpis(summary, evolution, currency, evolutionMonths, isCategoryFiltered),
    [summary, evolution, currency, evolutionMonths, isCategoryFiltered],
  );

  const averageCategoryExpense = isCategoryFiltered
    ? centsToChartNumber(kpis.averageExpenseCents)
    : null;

  const budgetReference = useMemo<{ value: number; label: string } | null>(() => {
    if (!budgetStatus) return null;
    if (selectedCategory !== null) {
      const catBudget = budgetStatus.categories.find(
        (item) => item.categoria_id === selectedCategory.id,
      );
      if (!catBudget) return null;
      const capStr = currency === "ARS" ? catBudget.tope_ars_eq : catBudget.tope_usd_eq;
      const value = toChartNumber(capStr);
      if (capStr === null || value === null) return null;
      const fxSuffix = catBudget.moneda !== currency ? " (TC del mes)" : "";
      return {
        value,
        label: `Tope ${selectedCategory.name}: ${formatMoney(capStr, currency)}${fxSuffix}`,
      };
    }
    if (currency === "ARS" && budgetStatus.global_status?.tope_ars_eq != null) {
      const value = toChartNumber(budgetStatus.global_status.tope_ars_eq);
      if (value === null) return null;
      const fxSuffix = budgetStatus.global_status.moneda !== "ARS" ? " (TC del mes)" : "";
      return {
        value,
        label: `Tope global: ${formatMoney(budgetStatus.global_status.tope_ars_eq, "ARS")}${fxSuffix}`,
      };
    }
    return null;
  }, [budgetStatus, currency, selectedCategory]);

  // Keep the 6m/12m window fixed when navigating within it; re-anchor to today if returning from a future window.
  function handleSelectMonthFromSelector(nextMonth: YearMonth): void {
    setSelectedMonth(nextMonth);
    const isReturningToCurrentFromFuture =
      toMonthIndex(nextMonth) === toMonthIndex(currentMonth) &&
      toMonthIndex(evolutionAnchorMonth) > toMonthIndex(currentMonth);
    if (isReturningToCurrentFromFuture) {
      setEvolutionAnchorMonth(currentMonth);
      return;
    }
    if (isMonthInWindow(nextMonth, evolutionAnchorMonth, evolutionMonths)) {
      return;
    }
    if (toMonthIndex(nextMonth) > toMonthIndex(evolutionAnchorMonth)) {
      setEvolutionAnchorMonth(nextMonth);
      return;
    }
    setEvolutionAnchorMonth(shiftYearMonth(nextMonth, evolutionMonths - 1));
  }

  function handleChangeEvolutionMonths(nextMonths: number): void {
    setEvolutionMonths(nextMonths);
    if (isMonthInWindow(selectedMonth, currentMonth, nextMonths)) {
      setEvolutionAnchorMonth(currentMonth);
      return;
    }
    if (!isMonthInWindow(selectedMonth, evolutionAnchorMonth, nextMonths)) {
      setEvolutionAnchorMonth(shiftYearMonth(selectedMonth, nextMonths - 1));
    }
  }

  function handleToggleCategory(category: SelectedCategoryFilter): void {
    setSelectedCategory((prev) => (prev?.id === category.id ? null : category));
  }

  const hasHeaderError = summaryQuery.isError || evolutionQuery.isError;

  return (
    <section className="space-y-4">
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-foreground">Análisis</h1>
          {(summaryQuery.isLoading || summary) && (
            <p className="min-h-5 text-sm text-muted-foreground">
              {summary?.cotizacion_usd
                ? `${rateLabel} ${formatRate(summary.cotizacion_usd)}`
                : summary
                  ? "Sin cotización USD en este mes"
                  : ""}
            </p>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <MonthSelector
            selectedMonth={selectedMonth}
            todayMonth={currentMonth}
            onChange={handleSelectMonthFromSelector}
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

      {selectedCategory && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-ring/30 bg-accent/50 px-3 py-2 text-sm text-accent-foreground">
          <span className="inline-flex items-center gap-2 font-medium">
            <Filter className="h-4 w-4 shrink-0" aria-hidden="true" />
            Filtrado por categoría: <strong>{selectedCategory.name}</strong>
          </span>
          <button
            type="button"
            onClick={() => setSelectedCategory(null)}
            className="inline-flex cursor-pointer items-center gap-1 rounded-md border border-ring/30 bg-card px-2.5 py-1 text-xs font-medium text-foreground transition-colors hover:bg-secondary"
          >
            Quitar filtro
            <X className="h-3.5 w-3.5" aria-hidden="true" />
          </button>
        </div>
      )}

      {hasHeaderError && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-md border border-destructive/30 bg-destructive/10 px-3 py-2 text-sm text-destructive"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>No se pudieron cargar los indicadores de {monthLabel}. Verificá la conexión con la API.</span>
        </div>
      )}

      <div className="grid grid-cols-2 gap-2.5 sm:gap-3 lg:grid-cols-4">
        <KpiCard
          label={
            isCategoryFiltered
              ? `Gasto acumulado (${evolutionMonths}m)`
              : `Ahorro acumulado (${evolutionMonths}m)`
          }
          value={
            evolutionQuery.isError || !kpis.accumulatedPrimary
              ? "—"
              : kpis.accumulatedPrimary.value
          }
          hint={
            evolutionQuery.isError
              ? "Error al cargar"
              : (kpis.accumulatedPrimary?.hint ?? "Cargando…")
          }
          icon={PiggyBank}
          valueClassName={
            evolutionQuery.isError || !kpis.accumulatedPrimary
              ? "text-muted-foreground"
              : KPI_TONE_CLASS[kpis.accumulatedPrimary.tone]
          }
        />
        <KpiCard
          label={isCategoryFiltered ? "Fijo + cuotas del rubro" : "Compromiso fijo + cuotas"}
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
          label={isCategoryFiltered ? "Rubro vs promedio" : "Egresos vs promedio"}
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
          label={
            isCategoryFiltered
              ? `Gasto mensual prom. (${evolutionMonths}m)`
              : `Costo de vida prom. (${evolutionMonths}m)`
          }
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
            selectedCategoryName={selectedCategory?.name ?? null}
            averageCategoryExpense={averageCategoryExpense}
            budgetReferenceValue={budgetReference?.value ?? null}
            budgetReferenceLabel={budgetReference?.label ?? null}
            isLoading={evolutionQuery.isLoading}
            isError={evolutionQuery.isError}
            onChangeMonths={handleChangeEvolutionMonths}
            onSelectMonth={setSelectedMonth}
          />
        </div>
        <div className="lg:col-span-5">
          <CategoryExpensesChartCard
            breakdown={categoriesQuery.data}
            currency={currency}
            scope={categoryScope}
            periodLabel={categoryPeriodLabel}
            selectedCategoryId={selectedCategory?.id ?? null}
            isLoading={categoriesQuery.isLoading}
            isError={categoriesQuery.isError}
            onChangeScope={setCategoryScope}
            onToggleCategory={handleToggleCategory}
          />
        </div>
      </div>

      <BudgetProgressCard
        status={budgetStatus}
        monthLabel={monthLabel}
        variant="analytics"
        currency={currency}
        isLoading={budgetStatusQuery.isLoading}
        isError={budgetStatusQuery.isError}
        selectedCategoryId={selectedCategory?.id ?? null}
        onSelectCategory={handleToggleCategory}
      />
    </section>
  );
}
