import { useMemo } from "react";
import { CalendarClock, PiggyBank, Wallet } from "lucide-react";

import {
  buildForecastAnalysis,
  type ForecastInstallmentItem,
} from "@/features/analytics/analytics-forecast";
import type { MonthlyEvolution } from "@/features/analytics/api";
import { ForecastProjectionChartCard } from "@/features/analytics/ForecastProjectionChartCard";
import { NextMonthChangesCard } from "@/features/analytics/NextMonthChangesCard";
import { KpiCard } from "@/shared/components/KpiCard";
import { formatMonthLabel, shiftYearMonth, type YearMonth } from "@/shared/lib/dates";
import type { CurrencyCode } from "@/shared/lib/money";

interface AnalyticsForecastTabProps {
  currentMonth: YearMonth;
  evolution: MonthlyEvolution | undefined;
  currentMonthInstallments: readonly ForecastInstallmentItem[];
  nextMonthInstallments: readonly ForecastInstallmentItem[];
  currency: CurrencyCode;
  isEvolutionLoading: boolean;
  isEvolutionError: boolean;
  isInstallmentsLoading: boolean;
  isInstallmentsError: boolean;
}

export function AnalyticsForecastTab({
  currentMonth,
  evolution,
  currentMonthInstallments,
  nextMonthInstallments,
  currency,
  isEvolutionLoading,
  isEvolutionError,
  isInstallmentsLoading,
  isInstallmentsError,
}: AnalyticsForecastTabProps) {
  const nextMonth = useMemo(() => shiftYearMonth(currentMonth, 1), [currentMonth]);
  const currentMonthLabel = formatMonthLabel(currentMonth);
  const nextMonthLabel = formatMonthLabel(nextMonth);
  const rateType = evolution?.dolar_referencia ?? "mep";

  const analysis = useMemo(
    () =>
      buildForecastAnalysis(
        evolution,
        currentMonth,
        currentMonthInstallments,
        nextMonthInstallments,
        currency,
      ),
    [evolution, currentMonth, currentMonthInstallments, nextMonthInstallments, currency],
  );

  const { nextCommitted, nextEstimatedSpend, nextProjectedSurplus } = analysis.kpis;

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3 sm:gap-3">
        <KpiCard
          label={nextCommitted.label}
          value={isEvolutionLoading || isEvolutionError ? "—" : nextCommitted.value}
          hint={
            isEvolutionError
              ? "Error al cargar"
              : isEvolutionLoading
                ? "Cargando…"
                : nextCommitted.hint
          }
          icon={CalendarClock}
          valueClassName={
            isEvolutionLoading || isEvolutionError
              ? "text-muted-foreground"
              : nextCommitted.toneClass
          }
        />
        <KpiCard
          label={nextEstimatedSpend.label}
          value={isEvolutionLoading || isEvolutionError ? "—" : nextEstimatedSpend.value}
          hint={
            isEvolutionError
              ? "Error al cargar"
              : isEvolutionLoading
                ? "Cargando…"
                : nextEstimatedSpend.hint
          }
          icon={Wallet}
          valueClassName={
            isEvolutionLoading || isEvolutionError
              ? "text-muted-foreground"
              : nextEstimatedSpend.toneClass
          }
        />
        <KpiCard
          label={nextProjectedSurplus.label}
          value={isEvolutionLoading || isEvolutionError ? "—" : nextProjectedSurplus.value}
          hint={
            isEvolutionError
              ? "Error al cargar"
              : isEvolutionLoading
                ? "Cargando…"
                : nextProjectedSurplus.hint
          }
          icon={PiggyBank}
          valueClassName={
            isEvolutionLoading || isEvolutionError
              ? "text-muted-foreground"
              : nextProjectedSurplus.toneClass
          }
        />
      </div>

      <ForecastProjectionChartCard
        analysis={analysis}
        rateType={rateType}
        isLoading={isEvolutionLoading}
        isError={isEvolutionError}
      />

      <NextMonthChangesCard
        changes={analysis.changes}
        displayCurrency={analysis.displayCurrency}
        currentMonthLabel={currentMonthLabel}
        nextMonthLabel={nextMonthLabel}
        isLoading={isInstallmentsLoading || isEvolutionLoading}
        isError={isInstallmentsError}
      />
    </div>
  );
}
