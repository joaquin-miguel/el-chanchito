import { useMemo, useState } from "react";
import { AlertCircle, CalendarClock, CreditCard, Plus, Repeat, Search } from "lucide-react";
import { useSearchParams } from "react-router-dom";

import { useCategoriesQuery } from "@/features/categories";
import { getVigenciaStatus, type FixedExpense } from "@/features/fixed-expenses/api";
import { ConceptHistoryDialog } from "@/features/fixed-expenses/ConceptHistoryDialog";
import { FixedExpenseFormDialog } from "@/features/fixed-expenses/FixedExpenseFormDialog";
import { FixedExpensesList } from "@/features/fixed-expenses/FixedExpensesList";
import {
  useDeleteFixedExpenseMutation,
  useFixedExpensesHistoryQuery,
  useMonthlyFixedExpensesQuery,
} from "@/features/fixed-expenses/queries";
import { UpdateAmountDialog } from "@/features/fixed-expenses/UpdateAmountDialog";
import { InstallmentsPanel } from "@/features/installments";
import { ConfirmDeleteDialog } from "@/shared/components/ConfirmDeleteDialog";
import { MonthSelector } from "@/shared/components/MonthSelector";
import { Button } from "@/shared/components/ui/button";
import { Card, CardContent } from "@/shared/components/ui/card";
import { Input } from "@/shared/components/ui/input";
import { Select } from "@/shared/components/ui/select";
import { useArtToday } from "@/shared/hooks/useArtToday";
import {
  formatDisplayDate,
  formatMonthLabel,
  formatYearMonthStartIso,
  type YearMonth,
} from "@/shared/lib/dates";
import { formatCents, formatMoney, sumByCurrency } from "@/shared/lib/money";
import { cn } from "@/shared/lib/utils";

type SectionTab = "fixed" | "installments";

const SECTION_TABS: readonly { value: SectionTab; label: string; icon: typeof Repeat }[] = [
  { value: "fixed", label: "Gastos fijos", icon: Repeat },
  { value: "installments", label: "Cuotas", icon: CreditCard },
];

interface FixedExpensesPanelProps {
  selectedMonth: YearMonth;
  onSelectMonth: (month: YearMonth) => void;
  createDialogOpen: boolean;
  onCreateDialogOpenChange: (open: boolean) => void;
}

function FixedExpensesPanel({
  selectedMonth,
  onSelectMonth,
  createDialogOpen,
  onCreateDialogOpenChange,
}: FixedExpensesPanelProps) {
  const { todayIsoDate: todayIso, currentMonth: todayMonth } = useArtToday();
  const [showAllVersions, setShowAllVersions] = useState(false);

  const [categoryFilter, setCategoryFilter] = useState<string>("");
  const [searchTerm, setSearchTerm] = useState("");

  const [editingItem, setEditingItem] = useState<FixedExpense | null>(null);
  const [versionTarget, setVersionTarget] = useState<FixedExpense | null>(null);
  const [historyConcept, setHistoryConcept] = useState<string | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<FixedExpense | null>(null);

  const selectedCategoryId = categoryFilter ? Number.parseInt(categoryFilter, 10) : undefined;

  const categoriesQuery = useCategoriesQuery();
  const categories = useMemo(() => categoriesQuery.data ?? [], [categoriesQuery.data]);

  const monthlyQuery = useMonthlyFixedExpensesQuery({
    year: selectedMonth.year,
    month: selectedMonth.month,
    categoriaId: selectedCategoryId,
  });
  // Load full SCD2 versions lazily only when inspecting a concept timeline or all versions.
  const allVersionsQuery = useFixedExpensesHistoryQuery(
    {},
    { enabled: showAllVersions || historyConcept !== null },
  );

  const deleteMutation = useDeleteFixedExpenseMutation();

  const categoryNameById = useMemo(
    () => new Map(categories.map((category) => [category.id_categoria, category.nombre])),
    [categories],
  );

  const normalizedSearch = searchTerm.trim().toLowerCase();

  const filteredMonthly = useMemo(() => {
    const items = monthlyQuery.data ?? [];
    if (!normalizedSearch) {
      return items;
    }
    return items.filter((item) => {
      const concept = item.concepto.toLowerCase();
      const categoryName = (categoryNameById.get(item.categoria_id) ?? "").toLowerCase();
      return concept.includes(normalizedSearch) || categoryName.includes(normalizedSearch);
    });
  }, [monthlyQuery.data, normalizedSearch, categoryNameById]);

  const filteredAllVersions = useMemo(() => {
    const items = allVersionsQuery.data ?? [];
    return items.filter((item) => {
      if (selectedCategoryId !== undefined && item.categoria_id !== selectedCategoryId) {
        return false;
      }
      if (!normalizedSearch) {
        return true;
      }
      const concept = item.concepto.toLowerCase();
      const categoryName = (categoryNameById.get(item.categoria_id) ?? "").toLowerCase();
      return concept.includes(normalizedSearch) || categoryName.includes(normalizedSearch);
    });
  }, [allVersionsQuery.data, selectedCategoryId, normalizedSearch, categoryNameById]);

  const conceptTimelineVersions = useMemo(() => {
    if (!historyConcept) {
      return [];
    }
    const target = historyConcept.toLowerCase();
    return (allVersionsQuery.data ?? []).filter((item) => item.concepto.toLowerCase() === target);
  }, [allVersionsQuery.data, historyConcept]);

  const monthlyTotals = useMemo(
    () =>
      sumByCurrency(filteredMonthly, (item) => ({
        amount: item.monto,
        currency: item.moneda,
      })),
    [filteredMonthly],
  );

  const activeVersionsCount = useMemo(
    () =>
      filteredAllVersions.filter((item) => getVigenciaStatus(item, todayIso) === "active").length,
    [filteredAllVersions, todayIso],
  );

  const isCurrentMonth =
    selectedMonth.year === todayMonth.year && selectedMonth.month === todayMonth.month;
  const monthLabel = formatMonthLabel(selectedMonth);
  const hasActiveFilters = Boolean(categoryFilter || normalizedSearch);
  const defaultNewStartDate =
    !showAllVersions && !isCurrentMonth ? formatYearMonthStartIso(selectedMonth) : todayIso;
  const formDialogOpen = createDialogOpen || editingItem !== null;

  function openEditFixedExpense(item: FixedExpense): void {
    onCreateDialogOpenChange(false);
    setEditingItem(item);
  }

  function handleFormOpenChange(open: boolean): void {
    if (!open) {
      onCreateDialogOpenChange(false);
      setEditingItem(null);
    }
  }

  function resetFilters(): void {
    setCategoryFilter("");
    setSearchTerm("");
  }

  async function handleConfirmDelete(): Promise<void> {
    if (!deleteTarget) {
      return;
    }
    await deleteMutation.mutateAsync(deleteTarget.id_gasto_fijo);
  }

  const deleteDialogDescription = useMemo(() => {
    if (!deleteTarget) {
      return "";
    }
    const period =
      deleteTarget.vigente_hasta === null
        ? `vigente desde el ${formatDisplayDate(deleteTarget.vigente_desde)}`
        : `del ${formatDisplayDate(deleteTarget.vigente_desde)} al ${formatDisplayDate(deleteTarget.vigente_hasta)}`;
    return `¿Seguro que querés eliminar la versión de "${deleteTarget.concepto}" por ${formatMoney(deleteTarget.monto, deleteTarget.moneda)} (${period})? Esta acción no se puede deshacer.`;
  }, [deleteTarget]);

  return (
    <div className="space-y-6">
      {categoriesQuery.isError && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-md border border-destructive/30 bg-destructive/10 px-3 py-2.5 text-sm text-destructive"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>No se pudieron cargar las categorías. Los nombres pueden figurar incompletos.</span>
        </div>
      )}

      {/* Period Navigation + Optional All-Versions Toggle */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        {!showAllVersions ? (
          <MonthSelector
            selectedMonth={selectedMonth}
            todayMonth={todayMonth}
            onChange={onSelectMonth}
            todayButtonPosition="right"
          />
        ) : (
          <div className="flex flex-wrap items-center gap-2 text-sm text-muted-foreground">
            <CalendarClock className="h-4 w-4 shrink-0 text-primary" aria-hidden="true" />
            <span>Mostrando todas las vigencias (activas, programadas y dadas de baja).</span>
          </div>
        )}

        <Button
          type="button"
          variant={showAllVersions ? "outline" : "ghost"}
          size="sm"
          className="self-start sm:self-auto"
          onClick={() => setShowAllVersions((prev) => !prev)}
        >
          <CalendarClock className="h-4 w-4" aria-hidden="true" />
          {showAllVersions ? `Volver a ${monthLabel}` : "Ver bajas y todas las vigencias"}
        </Button>
      </div>

      {/* Filters + Live Total Strip */}
      <Card>
        <CardContent className="flex flex-col gap-4 p-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex flex-1 flex-col gap-3 sm:flex-row sm:items-center">
            <Select
              aria-label="Filtrar por categoría"
              value={categoryFilter}
              onChange={(event) => setCategoryFilter(event.target.value)}
              className="sm:w-52"
            >
              <option value="">Todas las categorías</option>
              {categories.map((category) => (
                <option key={category.id_categoria} value={category.id_categoria}>
                  {category.nombre}
                </option>
              ))}
            </Select>

            <div className="relative flex-1 sm:max-w-xs">
              <Search
                className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-muted-foreground"
                aria-hidden="true"
              />
              <Input
                type="search"
                aria-label="Buscar por concepto"
                placeholder="Buscar por concepto…"
                value={searchTerm}
                onChange={(event) => setSearchTerm(event.target.value)}
                className="pl-9"
              />
            </div>

            {hasActiveFilters && (
              <Button type="button" variant="ghost" size="sm" onClick={resetFilters}>
                Limpiar
              </Button>
            )}
          </div>

          <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1 border-t border-border pt-3 sm:border-t-0 sm:pt-0">
            {!showAllVersions ? (
              <div className="flex flex-wrap items-baseline gap-4 sm:justify-end">
                {(monthlyTotals.hasArs || !monthlyTotals.hasUsd) && (
                  <div className="text-left sm:text-right">
                    <p className="text-xs text-muted-foreground">
                      {hasActiveFilters ? "Total filtrado ARS" : "Total mensual ARS"}
                    </p>
                    <p className="text-lg font-semibold tabular-nums text-foreground">
                      {formatCents(monthlyTotals.arsCents, "ARS")}
                    </p>
                  </div>
                )}
                {monthlyTotals.hasUsd && (
                  <div className="text-left sm:text-right">
                    <p className="text-xs text-muted-foreground">
                      {hasActiveFilters ? "Total filtrado USD" : "Total mensual USD"}
                    </p>
                    <p className="text-lg font-semibold tabular-nums text-primary">
                      {formatCents(monthlyTotals.usdCents, "USD")}
                    </p>
                  </div>
                )}
              </div>
            ) : (
              <div className="text-left sm:text-right">
                <p className="text-xs text-muted-foreground">Vigencias registradas</p>
                <p className="text-sm font-medium text-foreground">
                  {filteredAllVersions.length} total · {activeVersionsCount} vigentes hoy
                </p>
              </div>
            )}
          </div>
        </CardContent>
      </Card>

      {/* Fixed Expenses Table / Cards */}
      {!showAllVersions ? (
        <FixedExpensesList
          items={filteredMonthly}
          categoryNameById={categoryNameById}
          todayIso={todayIso}
          isLoading={monthlyQuery.isLoading}
          isError={monthlyQuery.isError}
          mode="monthly"
          monthLabel={monthLabel}
          hasActiveFilters={hasActiveFilters}
          onUpdateAmount={setVersionTarget}
          onViewHistory={(item) => setHistoryConcept(item.concepto)}
          onEdit={openEditFixedExpense}
          onDelete={setDeleteTarget}
        />
      ) : (
        <FixedExpensesList
          items={filteredAllVersions}
          categoryNameById={categoryNameById}
          todayIso={todayIso}
          isLoading={allVersionsQuery.isLoading}
          isError={allVersionsQuery.isError}
          mode="all"
          monthLabel={monthLabel}
          hasActiveFilters={hasActiveFilters}
          onUpdateAmount={setVersionTarget}
          onEdit={openEditFixedExpense}
          onDelete={setDeleteTarget}
        />
      )}

      {/* Dialogs */}
      <FixedExpenseFormDialog
        open={formDialogOpen}
        onOpenChange={handleFormOpenChange}
        fixedExpense={editingItem}
        defaultStartDate={defaultNewStartDate}
        categories={categories}
        isLoadingCategories={categoriesQuery.isLoading}
      />

      <UpdateAmountDialog
        open={versionTarget !== null}
        onOpenChange={(open) => {
          if (!open) {
            setVersionTarget(null);
          }
        }}
        fixedExpense={versionTarget}
        categories={categories}
        isLoadingCategories={categoriesQuery.isLoading}
      />

      <ConceptHistoryDialog
        open={historyConcept !== null}
        onOpenChange={(open) => {
          if (!open) {
            setHistoryConcept(null);
          }
        }}
        concepto={historyConcept}
        versions={conceptTimelineVersions}
        categoryNameById={categoryNameById}
        todayIso={todayIso}
        isLoading={allVersionsQuery.isLoading}
        isError={allVersionsQuery.isError}
        onUpdateAmount={setVersionTarget}
        onEdit={openEditFixedExpense}
        onDelete={setDeleteTarget}
      />

      <ConfirmDeleteDialog
        open={deleteTarget !== null}
        onOpenChange={(open) => {
          if (!open) {
            setDeleteTarget(null);
          }
        }}
        title="Eliminar versión de gasto fijo"
        description={deleteDialogDescription}
        onConfirm={handleConfirmDelete}
      />
    </div>
  );
}

export function FixedExpensesPage() {
  const { currentMonth: todayMonth } = useArtToday();
  const [searchParams, setSearchParams] = useSearchParams();
  const [selectedMonth, setSelectedMonth] = useState<YearMonth>(todayMonth);
  const [createFixedOpen, setCreateFixedOpen] = useState(false);
  const [createInstallmentOpen, setCreateInstallmentOpen] = useState(false);

  const activeTab: SectionTab =
    searchParams.get("tab") === "installments" ? "installments" : "fixed";

  function handleTabChange(nextTab: SectionTab): void {
    setCreateFixedOpen(false);
    setCreateInstallmentOpen(false);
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

        <Button
          type="button"
          variant="expense"
          onClick={() =>
            activeTab === "fixed" ? setCreateFixedOpen(true) : setCreateInstallmentOpen(true)
          }
        >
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
            createDialogOpen={createFixedOpen}
            onCreateDialogOpenChange={setCreateFixedOpen}
          />
        ) : (
          <InstallmentsPanel
            selectedMonth={selectedMonth}
            onSelectMonth={setSelectedMonth}
            createDialogOpen={createInstallmentOpen}
            onCreateDialogOpenChange={setCreateInstallmentOpen}
          />
        )}
      </div>
    </section>
  );
}
