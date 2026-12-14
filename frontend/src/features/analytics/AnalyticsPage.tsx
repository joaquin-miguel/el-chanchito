import { useState } from "react";
import { AlertCircle, CreditCard, PiggyBank, TrendingDown, TrendingUp, X } from "lucide-react";

import type { MonthlySummary } from "@/features/analytics/api";
import {
  CategoryExpensesChartCard,
  type CategoryScope,
} from "@/features/analytics/CategoryExpensesChartCard";
import { SegmentedToggle } from "@/features/analytics/ChartCard";
import {
  formatArsAsUsd,
  formatArsCentsAsUsd,
  REFERENCE_DOLLAR_LABELS,
  toConsolidatedArsCents,
} from "@/features/analytics/chart-format";
import { CommittedInstallmentsChartCard } from "@/features/analytics/CommittedInstallmentsChartCard";
import {
  useAnalyticsCategoriesQuery,
  useAnalyticsCommittedInstallmentsQuery,
  useAnalyticsEvolutionQuery,
  useAnalyticsSummaryQuery,
} from "@/features/analytics/queries";
import { SavingsEvolutionCard } from "@/features/analytics/SavingsEvolutionCard";
import { KpiCard } from "@/shared/components/KpiCard";
import { MonthSelector } from "@/shared/components/MonthSelector";
import { Button } from "@/shared/components/ui/button";
import { useArtToday } from "@/shared/hooks/useArtToday";
import { formatMonthLabel, formatYearMonthStartIso, type YearMonth } from "@/shared/lib/dates";
import {
  formatCents,
  formatMoney,
  formatRate,
  parseAmountToCents,
  type CurrencyCode,
} from "@/shared/lib/money";

const CURRENCY_OPTIONS = [
  { value: "ARS" as const, label: "ARS" },
  { value: "USD" as const, label: "USD" },
];

/** Exact integer percentage savings rate from bigint cents (e.g. `"28% de los ingresos"`). */
function computeSavingsRateLabel(incomesAmount: string | null, surplusAmount: string | null): string | null {
  if (!incomesAmount || !surplusAmount) return null;
  const incomeCents = parseAmountToCents(incomesAmount);
  if (incomeCents <= 0n) return null;
  const surplusCents = parseAmountToCents(surplusAmount);
  const absRate = (surplusCents < 0n ? -surplusCents : surplusCents) * 100n;
  const rounded = (absRate + incomeCents / 2n) / incomeCents;
  return `${surplusCents < 0n ? "-" : ""}${rounded}% de los ingresos`;
}

/** Build all 4 KPIs on the exact same valuation basis so `Ingresos - Egresos = Sobrante` holds in both ARS and USD. */
function buildKpiValues(
  summary: MonthlySummary,
  currency: CurrencyCode,
  monthLabel: string,
  committedHint: string,
) {
  const rate = summary.cotizacion_usd;
  const rateLabel = REFERENCE_DOLLAR_LABELS[summary.dolar_referencia];
  const savingsRate = computeSavingsRateLabel(
    summary.total_ingresos_ars_eq ?? summary.ingresos_ars,
    summary.sobrante_ars_eq ?? summary.sobrante_ars,
  );
  const installmentsArsEqCents = toConsolidatedArsCents(summary.cuotas_ars, summary.cuotas_usd, rate);

  if (currency === "USD") {
    const incomesUsd = formatArsAsUsd(summary.total_ingresos_ars_eq, rate);
    const expensesUsd = formatArsAsUsd(summary.total_egresos_ars_eq, rate);
    const installmentsUsd = formatArsCentsAsUsd(installmentsArsEqCents, rate);
    const surplusUsd = summary.sobrante_usd_eq !== null ? formatMoney(summary.sobrante_usd_eq, "USD") : null;
    const noRateHint = "Sin cotización en este mes";

    return {
      incomes: {
        value: incomesUsd ?? "Sin cotización",
        hint: incomesUsd ? `Valuado a ${rateLabel}` : `USD nativo: ${formatMoney(summary.ingresos_usd, "USD")}`,
      },
      expenses: {
        value: expensesUsd ?? "Sin cotización",
        hint: expensesUsd ? `Valuado a ${rateLabel}` : `USD nativo: ${formatMoney(summary.total_egresos_usd, "USD")}`,
      },
      surplus: {
        value: surplusUsd ?? "Sin cotización",
        hint: surplusUsd ? (savingsRate ?? `${rateLabel} ${rate ? formatRate(rate) : ""}`) : noRateHint,
        isPositive: summary.sobrante_usd_eq !== null ? parseAmountToCents(summary.sobrante_usd_eq) >= 0n : null,
      },
      installments: {
        value: installmentsUsd ?? "Sin cotización",
        hint: installmentsUsd ? `Nativo: ${formatMoney(summary.cuotas_ars, "ARS")}` : `USD nativo: ${formatMoney(summary.cuotas_usd, "USD")}`,
      },
    };
  }

  const surplusArs = summary.sobrante_ars_eq ?? summary.sobrante_ars;
  return {
    incomes: {
      value: formatMoney(summary.total_ingresos_ars_eq ?? summary.ingresos_ars, "ARS"),
      hint:
        parseAmountToCents(summary.ingresos_usd) > 0n
          ? `Nativo: ${formatMoney(summary.ingresos_ars, "ARS")} + ${formatMoney(summary.ingresos_usd, "USD")}`
          : monthLabel,
    },
    expenses: {
      value: formatMoney(summary.total_egresos_ars_eq ?? summary.total_egresos_ars, "ARS"),
      hint: `Var ${formatMoney(summary.gastos_variables_ars, "ARS")} · Fijos ${formatMoney(summary.gastos_fijos_ars, "ARS")}`,
    },
    surplus: {
      value: formatMoney(surplusArs, "ARS"),
      hint:
        savingsRate ??
        (summary.sobrante_usd_eq !== null
          ? `≈ ${formatMoney(summary.sobrante_usd_eq, "USD")} (${rateLabel})`
          : "Sin ingresos en el mes"),
      isPositive: parseAmountToCents(surplusArs) >= 0n,
    },
    installments: {
      value: rate !== null ? formatCents(installmentsArsEqCents, "ARS") : formatMoney(summary.cuotas_ars, "ARS"),
      hint:
        parseAmountToCents(summary.cuotas_usd) > 0n
          ? `Incluye ${formatMoney(summary.cuotas_usd, "USD")}`
          : committedHint,
    },
  };
}

export function AnalyticsPage() {
  const { currentMonth } = useArtToday();

  const [selectedMonth, setSelectedMonth] = useState<YearMonth>(currentMonth);
  const [currency, setCurrency] = useState<CurrencyCode>("ARS");
  const [evolutionMonths, setEvolutionMonths] = useState(12);
  const [categoryScope, setCategoryScope] = useState<CategoryScope>("month");
  const [committedMonths, setCommittedMonths] = useState(12);
  const [selectedCategory, setSelectedCategory] = useState<{ id: number; name: string } | null>(null);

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
  const committedQuery = useAnalyticsCommittedInstallmentsQuery({
    ...selectedMonth,
    months: committedMonths,
    categoriaId: selectedCategory?.id,
  });

  const summary = summaryQuery.data;
  const rateLabel = summary ? REFERENCE_DOLLAR_LABELS[summary.dolar_referencia] : "MEP";
  const committedHint = committedQuery.data
    ? `${committedMonths}m: ${formatMoney(committedQuery.data.total_ars_eq ?? committedQuery.data.total_ars, "ARS")}`
    : "Cuotas del mes";
  const kpis = summary ? buildKpiValues(summary, currency, monthLabel, committedHint) : null;

  return (
    <section className="space-y-6">
      <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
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

      {selectedCategory && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-primary/30 bg-accent/60 px-3.5 py-2 text-xs text-accent-foreground">
          <span>
            Filtro activo en cuotas comprometidas: <strong>{selectedCategory.name}</strong>
          </span>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            className="h-7 px-2 text-xs text-accent-foreground"
            onClick={() => setSelectedCategory(null)}
          >
            <X className="h-3.5 w-3.5" aria-hidden="true" />
            Limpiar filtro
          </Button>
        </div>
      )}

      {summaryQuery.isError && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-md border border-destructive/30 bg-destructive/10 px-3 py-2.5 text-sm text-destructive"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>No se pudo cargar el resumen de {monthLabel}. Verificá la conexión con la API.</span>
        </div>
      )}

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <KpiCard
          label={`Ingresos (${currency})`}
          value={kpis ? kpis.incomes.value : "—"}
          hint={summaryQuery.isError ? "Error al cargar" : (kpis?.incomes.hint ?? "Cargando…")}
          icon={TrendingUp}
          valueClassName={summaryQuery.isError ? "text-muted-foreground" : "text-primary"}
        />
        <KpiCard
          label={`Total egresos (${currency})`}
          value={kpis ? kpis.expenses.value : "—"}
          hint={summaryQuery.isError ? "Error al cargar" : (kpis?.expenses.hint ?? "Cargando…")}
          icon={TrendingDown}
          valueClassName={summaryQuery.isError ? "text-muted-foreground" : "text-expense"}
        />
        <KpiCard
          label={`Sobrante / Ahorro (${currency})`}
          value={kpis ? kpis.surplus.value : "—"}
          hint={summaryQuery.isError ? "Error al cargar" : (kpis?.surplus.hint ?? "Cargando…")}
          icon={PiggyBank}
          valueClassName={
            !kpis || kpis.surplus.isPositive === null
              ? "text-muted-foreground"
              : kpis.surplus.isPositive
                ? "text-primary"
                : "text-expense"
          }
        />
        <KpiCard
          label={`Cuotas del mes (${currency})`}
          value={kpis ? kpis.installments.value : "—"}
          hint={summaryQuery.isError ? "Error al cargar" : (kpis?.installments.hint ?? "Cargando…")}
          icon={CreditCard}
          valueClassName={summaryQuery.isError ? "text-muted-foreground" : undefined}
        />
      </div>

      <SavingsEvolutionCard
        evolution={evolutionQuery.data}
        currency={currency}
        months={evolutionMonths}
        selectedMonthIso={selectedMonthIso}
        isLoading={evolutionQuery.isLoading}
        isError={evolutionQuery.isError}
        onChangeMonths={setEvolutionMonths}
        onSelectMonth={setSelectedMonth}
      />

      <div className="grid gap-6 lg:grid-cols-12 lg:items-start">
        <div className="lg:col-span-6">
          <CategoryExpensesChartCard
            breakdown={categoriesQuery.data}
            currency={currency}
            scope={categoryScope}
            periodLabel={categoryPeriodLabel}
            selectedCategoryId={selectedCategory?.id ?? null}
            isLoading={categoriesQuery.isLoading}
            isError={categoriesQuery.isError}
            onChangeScope={setCategoryScope}
            onToggleCategory={(id, name) =>
              setSelectedCategory((prev) => (prev?.id === id ? null : { id, name }))
            }
          />
        </div>
        <div className="lg:col-span-6">
          <CommittedInstallmentsChartCard
            committed={committedQuery.data}
            currency={currency}
            months={committedMonths}
            selectedCategoryName={selectedCategory?.name ?? null}
            isLoading={committedQuery.isLoading}
            isError={committedQuery.isError}
            onChangeMonths={setCommittedMonths}
            onClearCategoryFilter={() => setSelectedCategory(null)}
          />
        </div>
      </div>
    </section>
  );
}
