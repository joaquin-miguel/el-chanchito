import type { MonthlyEvolution } from "@/features/analytics/api";
import { EVOLUTION_HORIZON_OPTIONS } from "@/features/analytics/chart-format";
import { ExpenseCompositionChartCard } from "@/features/analytics/ExpenseCompositionChartCard";
import { SavingsRateChartCard } from "@/features/analytics/SavingsRateChartCard";
import { SegmentedToggle } from "@/shared/components/SegmentedToggle";
import { formatShortIsoMonthLabel, type YearMonth } from "@/shared/lib/dates";
import type { CurrencyCode } from "@/shared/lib/money";

interface AnalyticsStructureTabProps {
  evolution: MonthlyEvolution | undefined;
  currency: CurrencyCode;
  months: number;
  selectedMonthIso: string;
  savingsGoalPct: number | null;
  isLoading: boolean;
  isError: boolean;
  onChangeMonths: (months: number) => void;
  onSelectMonth: (month: YearMonth) => void;
}

export function AnalyticsStructureTab({
  evolution,
  currency,
  months,
  selectedMonthIso,
  savingsGoalPct,
  isLoading,
  isError,
  onChangeMonths,
  onSelectMonth,
}: AnalyticsStructureTabProps) {
  const rangeLabel = evolution
    ? `${formatShortIsoMonthLabel(evolution.start_month)} – ${formatShortIsoMonthLabel(evolution.end_month)}`
    : `Últimos ${months} meses`;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-xs text-muted-foreground">
          Ventana de análisis: <strong className="font-medium text-foreground">{rangeLabel}</strong>
        </p>
        <SegmentedToggle
          value={months}
          options={EVOLUTION_HORIZON_OPTIONS}
          ariaLabel="Horizonte de estructura mensual"
          onChange={onChangeMonths}
        />
      </div>

      <div className="grid gap-4 lg:grid-cols-12 lg:items-stretch">
        <div className="lg:col-span-6">
          <ExpenseCompositionChartCard
            evolution={evolution}
            currency={currency}
            months={months}
            selectedMonthIso={selectedMonthIso}
            isLoading={isLoading}
            isError={isError}
            onSelectMonth={onSelectMonth}
          />
        </div>
        <div className="lg:col-span-6">
          <SavingsRateChartCard
            evolution={evolution}
            currency={currency}
            months={months}
            selectedMonthIso={selectedMonthIso}
            savingsGoalPct={savingsGoalPct}
            isLoading={isLoading}
            isError={isError}
            onSelectMonth={onSelectMonth}
          />
        </div>
      </div>
    </div>
  );
}
