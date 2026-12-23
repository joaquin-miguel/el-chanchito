import { useMemo, useState } from "react";
import { AlertCircle, CalendarClock, Search } from "lucide-react";

import { formatCategoryOptionLabel, useCategoriesQuery } from "@/features/categories";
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
import {
  buildPaymentMethodLabelMap,
  parsePaymentMethodFilter,
  PaymentMethodFilterSelect,
  usePaymentMethodsQuery,
} from "@/features/payment-methods";
import { ConfirmDeleteDialog } from "@/shared/components/ConfirmDeleteDialog";
import { SegmentedToggle } from "@/shared/components/SegmentedToggle";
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

export type FixedExpensesViewMode = "monthly" | "all";

export interface FixedExpensesFilterState {
  viewMode: FixedExpensesViewMode;
  categoryFilter: string;
  paymentMethodFilter: string;
  searchTerm: string;
}

const VIEW_MODE_OPTIONS = [
  { value: "monthly" as const, label: "Vigentes del mes" },
  { value: "all" as const, label: "Todas las vigencias" },
] as const;

export interface FixedExpensesPanelProps {
  selectedMonth: YearMonth;
  filters: FixedExpensesFilterState;
  onFiltersChange: (next: FixedExpensesFilterState) => void;
  createDialogOpen: boolean;
  onCreateDialogOpenChange: (open: boolean) => void;
}

export function FixedExpensesPanel({
  selectedMonth,
  filters,
  onFiltersChange,
  createDialogOpen,
  onCreateDialogOpenChange,
}: FixedExpensesPanelProps) {
  const { todayIsoDate: todayIso, currentMonth: todayMonth } = useArtToday();
  const { viewMode, categoryFilter, paymentMethodFilter, searchTerm } = filters;
  const showAllVersions = viewMode === "all";

  const [editingItem, setEditingItem] = useState<FixedExpense | null>(null);
  const [versionTarget, setVersionTarget] = useState<FixedExpense | null>(null);
  const [historyConcept, setHistoryConcept] = useState<string | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<FixedExpense | null>(null);

  const selectedCategoryId = categoryFilter ? Number.parseInt(categoryFilter, 10) : undefined;
  const parsedPaymentMethodFilter = parsePaymentMethodFilter(paymentMethodFilter);

  const categoriesQuery = useCategoriesQuery();
  const categories = useMemo(() => categoriesQuery.data ?? [], [categoriesQuery.data]);
  const paymentMethodsQuery = usePaymentMethodsQuery();
  const paymentMethods = useMemo(
    () => paymentMethodsQuery.data ?? [],
    [paymentMethodsQuery.data],
  );

  const monthlyQuery = useMonthlyFixedExpensesQuery({
    year: selectedMonth.year,
    month: selectedMonth.month,
    categoriaId: selectedCategoryId,
    medioPagoId: parsedPaymentMethodFilter.medioPagoId,
    sinMedioPago: parsedPaymentMethodFilter.sinMedioPago,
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
  const paymentMethodLabelById = useMemo(
    () => buildPaymentMethodLabelMap(paymentMethods),
    [paymentMethods],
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
      const methodLabel =
        item.medio_pago_id !== null
          ? (paymentMethodLabelById.get(item.medio_pago_id) ?? "").toLowerCase()
          : "";
      return (
        concept.includes(normalizedSearch) ||
        categoryName.includes(normalizedSearch) ||
        methodLabel.includes(normalizedSearch)
      );
    });
  }, [monthlyQuery.data, normalizedSearch, categoryNameById, paymentMethodLabelById]);

  const filteredAllVersions = useMemo(() => {
    const items = allVersionsQuery.data ?? [];
    return items.filter((item) => {
      if (selectedCategoryId !== undefined && item.categoria_id !== selectedCategoryId) {
        return false;
      }
      if (parsedPaymentMethodFilter.sinMedioPago && item.medio_pago_id !== null) {
        return false;
      }
      if (
        parsedPaymentMethodFilter.medioPagoId !== undefined &&
        item.medio_pago_id !== parsedPaymentMethodFilter.medioPagoId
      ) {
        return false;
      }
      if (!normalizedSearch) {
        return true;
      }
      const concept = item.concepto.toLowerCase();
      const categoryName = (categoryNameById.get(item.categoria_id) ?? "").toLowerCase();
      const methodLabel =
        item.medio_pago_id !== null
          ? (paymentMethodLabelById.get(item.medio_pago_id) ?? "").toLowerCase()
          : "";
      return (
        concept.includes(normalizedSearch) ||
        categoryName.includes(normalizedSearch) ||
        methodLabel.includes(normalizedSearch)
      );
    });
  }, [
    allVersionsQuery.data,
    selectedCategoryId,
    parsedPaymentMethodFilter.medioPagoId,
    parsedPaymentMethodFilter.sinMedioPago,
    normalizedSearch,
    categoryNameById,
    paymentMethodLabelById,
  ]);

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
  const hasActiveFilters = Boolean(categoryFilter || paymentMethodFilter || normalizedSearch);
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
    onFiltersChange({
      ...filters,
      categoryFilter: "",
      paymentMethodFilter: "",
      searchTerm: "",
    });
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

      {paymentMethodsQuery.isError && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-md border border-destructive/30 bg-destructive/10 px-3 py-2.5 text-sm text-destructive"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>
            No se pudieron cargar los medios de pago. Los nombres pueden figurar incompletos.
          </span>
        </div>
      )}

      {/* Scope Toggle (Monthly vs All SCD2 Versions) */}
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <SegmentedToggle
          value={viewMode}
          options={VIEW_MODE_OPTIONS}
          ariaLabel="Alcance de gastos fijos"
          size="default"
          className="self-start"
          onChange={(nextViewMode) => onFiltersChange({ ...filters, viewMode: nextViewMode })}
        />

        {showAllVersions && (
          <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
            <CalendarClock className="h-3.5 w-3.5 shrink-0 text-primary" aria-hidden="true" />
            <span>Mostrando activas, programadas y dadas de baja (sin filtro de mes).</span>
          </div>
        )}
      </div>

      {/* Filters + Live Total Strip */}
      <Card>
        <CardContent className="flex flex-col gap-4 p-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex flex-1 flex-col gap-3 sm:flex-row sm:items-center">
            <Select
              aria-label="Filtrar por categoría"
              value={categoryFilter}
              onChange={(event) =>
                onFiltersChange({ ...filters, categoryFilter: event.target.value })
              }
              className="sm:w-48"
            >
              <option value="">Todas las categorías</option>
              {categories.map((category) => (
                <option key={category.id_categoria} value={category.id_categoria}>
                  {formatCategoryOptionLabel(category)}
                </option>
              ))}
            </Select>

            <PaymentMethodFilterSelect
              value={paymentMethodFilter}
              onChange={(nextPaymentMethod) =>
                onFiltersChange({ ...filters, paymentMethodFilter: nextPaymentMethod })
              }
              paymentMethods={paymentMethods}
              className="sm:w-48"
            />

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
                onChange={(event) =>
                  onFiltersChange({ ...filters, searchTerm: event.target.value })
                }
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
          paymentMethodLabelById={paymentMethodLabelById}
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
          paymentMethodLabelById={paymentMethodLabelById}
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
        paymentMethods={paymentMethods}
        isLoadingPaymentMethods={paymentMethodsQuery.isLoading}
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
        paymentMethods={paymentMethods}
        isLoadingPaymentMethods={paymentMethodsQuery.isLoading}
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
        paymentMethodLabelById={paymentMethodLabelById}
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
