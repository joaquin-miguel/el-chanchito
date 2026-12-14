import { useState } from "react";
import { CreditCard, Plus, Repeat } from "lucide-react";
import { useLocation, useSearchParams } from "react-router-dom";

import { FixedExpensesPanel } from "@/features/fixed-expenses/FixedExpensesPanel";
import { InstallmentsPanel } from "@/features/installments";
import { Button } from "@/shared/components/ui/button";
import { useArtToday } from "@/shared/hooks/useArtToday";
import type { YearMonth } from "@/shared/lib/dates";
import { cn } from "@/shared/lib/utils";

type SectionTab = "fixed" | "installments";

const SECTION_TABS: readonly { value: SectionTab; label: string; icon: typeof Repeat }[] = [
  { value: "fixed", label: "Gastos fijos", icon: Repeat },
  { value: "installments", label: "Cuotas", icon: CreditCard },
];

export function FixedExpensesPage() {
  const { currentMonth: todayMonth } = useArtToday();
  const location = useLocation();
  const [searchParams, setSearchParams] = useSearchParams();
  const [selectedMonth, setSelectedMonth] = useState<YearMonth>(todayMonth);
  // Scope the open create modal to the active `location.key` so browser Back/Forward never reopens it.
  const [createModalLocationKey, setCreateModalLocationKey] = useState<string | null>(null);

  const activeTab: SectionTab =
    searchParams.get("tab") === "installments" ? "installments" : "fixed";
  const isCreateDialogOpen = createModalLocationKey === location.key;

  function handleCreateDialogOpenChange(open: boolean): void {
    setCreateModalLocationKey(open ? location.key : null);
  }

  function handleTabChange(nextTab: SectionTab): void {
    setCreateModalLocationKey(null);
    setSearchParams(
      (prev) => {
        const next = new URLSearchParams(prev);
        if (nextTab === "installments") {
          next.set("tab", "installments");
        } else {
          next.delete("tab");
        }
        return next;
      },
      { replace: true },
    );
  }

  return (
    <section className="space-y-6">
      {/* Header + Contextual Primary Create Action */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-foreground">Fijos y cuotas</h1>
          <p className="text-sm text-muted-foreground">
            Administrá tus gastos mensuales recurrentes con historial y tus compras en cuotas.
          </p>
        </div>

        <Button type="button" variant="expense" onClick={() => handleCreateDialogOpenChange(true)}>
          <Plus className="h-4 w-4" aria-hidden="true" />
          {activeTab === "fixed" ? "Nuevo gasto fijo" : "Nueva compra en cuotas"}
        </Button>
      </div>

      {/* Top-Level Section Tabs (distinct underline style so Installments sub-tabs don't clash) */}
      <div
        role="tablist"
        aria-label="Secciones de fijos y cuotas"
        className="flex border-b border-border"
      >
        {SECTION_TABS.map(({ value, label, icon: Icon }) => {
          const isSelected = activeTab === value;
          return (
            <button
              key={value}
              type="button"
              role="tab"
              id={`tab-${value}`}
              aria-selected={isSelected}
              aria-controls={`panel-${value}`}
              onClick={() => handleTabChange(value)}
              className={cn(
                "-mb-px inline-flex flex-1 items-center justify-center gap-2 border-b-2 px-4 py-2.5 text-sm font-medium transition-colors cursor-pointer sm:flex-none",
                isSelected
                  ? "border-primary text-foreground"
                  : "border-transparent text-muted-foreground hover:border-border hover:text-foreground",
              )}
            >
              <Icon className="h-4 w-4" aria-hidden="true" />
              <span>{label}</span>
            </button>
          );
        })}
      </div>

      <div role="tabpanel" id={`panel-${activeTab}`} aria-labelledby={`tab-${activeTab}`}>
        {activeTab === "fixed" ? (
          <FixedExpensesPanel
            selectedMonth={selectedMonth}
            onSelectMonth={setSelectedMonth}
            createDialogOpen={isCreateDialogOpen}
            onCreateDialogOpenChange={handleCreateDialogOpenChange}
          />
        ) : (
          <InstallmentsPanel
            selectedMonth={selectedMonth}
            onSelectMonth={setSelectedMonth}
            createDialogOpen={isCreateDialogOpen}
            onCreateDialogOpenChange={handleCreateDialogOpenChange}
          />
        )}
      </div>
    </section>
  );
}
