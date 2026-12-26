import { useState } from "react";
import { CalendarClock, CreditCard, Plus, Repeat } from "lucide-react";
import { useLocation } from "react-router-dom";

import {
  FixedExpensesPanel,
  type FixedExpensesFilterState,
} from "@/features/fixed-expenses/FixedExpensesPanel";
import {
  InstallmentsPanel,
  type InstallmentsFilterState,
  type InstallmentsProjectionTarget,
} from "@/features/installments/InstallmentsPanel";
import { UNASSIGNED_PAYMENT_METHOD_FILTER } from "@/features/payment-methods";
import {
  PaymentMethodsPanel,
  type ProjectionFilterMode,
  type ProjectionScope,
} from "@/features/payment-methods/PaymentMethodsPanel";
import { MonthSelector } from "@/shared/components/MonthSelector";
import { PageTabPanel, PageTabs, type PageTabItem } from "@/shared/components/PageTabs";
import { Button } from "@/shared/components/ui/button";
import { useSelectedMonth } from "@/shared/context/selected-month-context";
import { useArtToday } from "@/shared/hooks/useArtToday";
import { useUrlTab } from "@/shared/hooks/useUrlTab";
import { formatMonthLabel, shiftYearMonth, type YearMonth } from "@/shared/lib/dates";
import type { CardsAndFixedTab } from "@/shared/lib/routes";

const DEFAULT_PROJECTION_MONTHS = 6;

const SECTION_TABS: readonly PageTabItem<CardsAndFixedTab>[] = [
  { value: "cards", label: "Tarjetas", icon: CreditCard },
  { value: "fixed", label: "Gastos fijos", mobileLabel: "Fijos", icon: Repeat },
  { value: "installments", label: "Cuotas", icon: CalendarClock },
];

const CREATE_CTA_LABELS: Record<CardsAndFixedTab, string> = {
  cards: "Nuevo medio",
  fixed: "Nuevo gasto fijo",
  installments: "Nueva compra en cuotas",
};

const INITIAL_FIXED_FILTERS: FixedExpensesFilterState = {
  viewMode: "monthly",
  categoryFilter: "",
  paymentMethodFilter: "",
  searchTerm: "",
};

const INITIAL_INSTALLMENTS_FILTERS: InstallmentsFilterState = {
  viewMode: "active",
  categoryFilter: "",
  paymentMethodFilter: "",
  searchTerm: "",
};

function parseCardsTab(tabParam: string | null): CardsAndFixedTab {
  switch (tabParam) {
    case "cards":
    case "fixed":
    case "installments":
      return tabParam;
    default:
      return "cards";
  }
}

function toMonthIndex({ year, month }: YearMonth): number {
  return year * 12 + (month - 1);
}

function isMonthInWindow(target: YearMonth, start: YearMonth, months: number): boolean {
  const targetIdx = toMonthIndex(target);
  return (
    targetIdx >= toMonthIndex(start) &&
    targetIdx <= toMonthIndex(shiftYearMonth(start, months - 1))
  );
}

/**
 * App-level composition page uniting three independent feature panels (`payment-methods`,
 * `fixed-expenses`, `installments`) under `/cards` without introducing cross-feature cycles.
 */
export function CardsAndFixedPage() {
  const { currentMonth: todayMonth } = useArtToday();
  const { selectedMonth, setSelectedMonth } = useSelectedMonth();
  const location = useLocation();
  const [projectionStartMonth, setProjectionStartMonth] = useState<YearMonth>(() =>
    isMonthInWindow(selectedMonth, todayMonth, DEFAULT_PROJECTION_MONTHS)
      ? todayMonth
      : selectedMonth,
  );
  const [projectionMonths, setProjectionMonths] = useState<number>(DEFAULT_PROJECTION_MONTHS);
  const [projectionScopeMode, setProjectionScopeMode] = useState<ProjectionFilterMode>("credit");
  const [selectedScope, setSelectedScope] = useState<ProjectionScope>({ kind: "all" });
  const [fixedFilters, setFixedFilters] = useState<FixedExpensesFilterState>(INITIAL_FIXED_FILTERS);
  const [installmentsFilters, setInstallmentsFilters] = useState<InstallmentsFilterState>(
    INITIAL_INSTALLMENTS_FILTERS,
  );
  // Scope the open create modal to the active `location.key` so browser Back/Forward never reopens it.
  const [createModalLocationKey, setCreateModalLocationKey] = useState<string | null>(null);

  const { activeTab, setActiveTab } = useUrlTab({
    defaultTab: "cards",
    parseTab: parseCardsTab,
    onTabChange: () => setCreateModalLocationKey(null),
  });

  const isCreateDialogOpen = createModalLocationKey === location.key;
  const monthLabel = formatMonthLabel(selectedMonth);
  const isShowingAllFixedVersions = activeTab === "fixed" && fixedFilters.viewMode === "all";
  // Guard against overnight ART month rollovers advancing `selectedMonth` outside the stored window.
  const effectiveProjectionStartMonth = isMonthInWindow(
    selectedMonth,
    projectionStartMonth,
    projectionMonths,
  )
    ? projectionStartMonth
    : selectedMonth;

  function handleCreateDialogOpenChange(open: boolean): void {
    setCreateModalLocationKey(open ? location.key : null);
  }

  function handleSelectMonthFromSelector(nextMonth: YearMonth): void {
    setSelectedMonth(nextMonth);
    if (toMonthIndex(nextMonth) === toMonthIndex(todayMonth)) {
      setProjectionStartMonth(todayMonth);
    } else if (!isMonthInWindow(nextMonth, projectionStartMonth, projectionMonths)) {
      setProjectionStartMonth(nextMonth);
    }
    // Switching months from "Todas las vigencias" returns to monthly view so the change is immediately visible.
    if (activeTab === "fixed" && fixedFilters.viewMode === "all") {
      setFixedFilters((prev) => ({ ...prev, viewMode: "monthly" }));
    }
  }

  function handleChangeProjectionMonths(nextMonths: number): void {
    setProjectionMonths(nextMonths);
    if (!isMonthInWindow(selectedMonth, projectionStartMonth, nextMonths)) {
      setProjectionStartMonth(selectedMonth);
    }
  }

  function handleGoToProjection(target: InstallmentsProjectionTarget): void {
    if (target.sinMedioPago) {
      setSelectedScope({ kind: "unassigned" });
    } else if (target.medioPagoId !== undefined) {
      setSelectedScope({
        kind: "method",
        id: target.medioPagoId,
        fallbackLabel: target.fallbackLabel ?? `Medio #${target.medioPagoId}`,
      });
    } else {
      setSelectedScope({ kind: "all" });
    }
    setActiveTab("cards");
  }

  function handleInspectUnassignedInstallments(): void {
    setInstallmentsFilters({
      viewMode: "active",
      categoryFilter: "",
      paymentMethodFilter: UNASSIGNED_PAYMENT_METHOD_FILTER,
      searchTerm: "",
    });
    setActiveTab("installments");
  }

  return (
    <section className="space-y-6">
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-foreground">
            Tarjetas y fijos
          </h1>
          <p className="text-sm text-muted-foreground">
            {isShowingAllFixedVersions
              ? "Resúmenes de tarjetas, gastos fijos y cuotas · Todas las vigencias."
              : `Resúmenes de tarjetas, gastos fijos y cuotas · ${monthLabel}.`}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <MonthSelector
            selectedMonth={selectedMonth}
            todayMonth={todayMonth}
            onChange={handleSelectMonthFromSelector}
            todayButtonPosition="left"
          />
          <Button type="button" onClick={() => handleCreateDialogOpenChange(true)}>
            <Plus className="h-4 w-4" aria-hidden="true" />
            {CREATE_CTA_LABELS[activeTab]}
          </Button>
        </div>
      </div>

      <PageTabs
        tabs={SECTION_TABS}
        value={activeTab}
        onChange={setActiveTab}
        ariaLabel="Secciones de tarjetas y fijos"
        idPrefix="cards"
      />

      <PageTabPanel idPrefix="cards" value={activeTab}>
        {activeTab === "cards" && (
          <PaymentMethodsPanel
            selectedMonth={selectedMonth}
            projectionStartMonth={effectiveProjectionStartMonth}
            projectionMonths={projectionMonths}
            projectionScopeMode={projectionScopeMode}
            selectedScope={selectedScope}
            onSelectMonthFromProjection={setSelectedMonth}
            onChangeProjectionMonths={handleChangeProjectionMonths}
            onChangeProjectionScopeMode={setProjectionScopeMode}
            onChangeScope={setSelectedScope}
            onInspectUnassignedInstallments={handleInspectUnassignedInstallments}
            createDialogOpen={isCreateDialogOpen}
            onCreateDialogOpenChange={handleCreateDialogOpenChange}
          />
        )}
        {activeTab === "fixed" && (
          <FixedExpensesPanel
            selectedMonth={selectedMonth}
            filters={fixedFilters}
            onFiltersChange={setFixedFilters}
            createDialogOpen={isCreateDialogOpen}
            onCreateDialogOpenChange={handleCreateDialogOpenChange}
          />
        )}
        {activeTab === "installments" && (
          <InstallmentsPanel
            selectedMonth={selectedMonth}
            filters={installmentsFilters}
            onFiltersChange={setInstallmentsFilters}
            createDialogOpen={isCreateDialogOpen}
            onCreateDialogOpenChange={handleCreateDialogOpenChange}
            onGoToProjection={handleGoToProjection}
          />
        )}
      </PageTabPanel>
    </section>
  );
}
