import { useMemo, useState } from "react";
import { AlertCircle, ArrowRight, Search } from "lucide-react";

import { formatCategoryOptionLabel, useCategoriesQuery } from "@/features/categories";
import type { Installment } from "@/features/installments/api";
import { InstallmentFormDialog } from "@/features/installments/InstallmentFormDialog";
import { InstallmentScheduleDialog } from "@/features/installments/InstallmentScheduleDialog";
import { InstallmentsList } from "@/features/installments/InstallmentsList";
import {
  useDeleteInstallmentMutation,
  useInstallmentsQuery,
} from "@/features/installments/queries";
import {
  buildPaymentMethodLabelMap,
  parsePaymentMethodFilter,
  PaymentMethodFilterSelect,
  usePaymentMethodsQuery,
  type ParsedPaymentMethodFilter,
} from "@/features/payment-methods";
import { ConfirmDeleteDialog } from "@/shared/components/ConfirmDeleteDialog";
import { SegmentedToggle } from "@/shared/components/SegmentedToggle";
import { Button } from "@/shared/components/ui/button";
import { Card, CardContent } from "@/shared/components/ui/card";
import { Input } from "@/shared/components/ui/input";
import { Select } from "@/shared/components/ui/select";
import { formatMonthLabel, type YearMonth } from "@/shared/lib/dates";
import { formatCents, formatMoney, sumByCurrency } from "@/shared/lib/money";

export type InstallmentsView = "active" | "all";

export interface InstallmentsFilterState {
  viewMode: InstallmentsView;
  categoryFilter: string;
  paymentMethodFilter: string;
  searchTerm: string;
}

export interface InstallmentsProjectionTarget extends ParsedPaymentMethodFilter {
  fallbackLabel?: string;
}

const VIEWS = [
  { value: "active" as const, label: "Activas del mes" },
  { value: "all" as const, label: "Todas" },
] as const;

export interface InstallmentsPanelProps {
  selectedMonth: YearMonth;
  filters: InstallmentsFilterState;
  onFiltersChange: (next: InstallmentsFilterState) => void;
  createDialogOpen: boolean;
  onCreateDialogOpenChange: (open: boolean) => void;
  onGoToProjection?: (target: InstallmentsProjectionTarget) => void;
}

export function InstallmentsPanel({
  selectedMonth,
  filters,
  onFiltersChange,
  createDialogOpen,
  onCreateDialogOpenChange,
  onGoToProjection,
}: InstallmentsPanelProps) {
  const { viewMode, categoryFilter, paymentMethodFilter, searchTerm } = filters;

  const [editingItem, setEditingItem] = useState<Installment | null>(null);
  const [scheduleTarget, setScheduleTarget] = useState<Installment | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<Installment | null>(null);

  const selectedCategoryId = categoryFilter ? Number.parseInt(categoryFilter, 10) : undefined;
  const parsedPaymentMethodFilter = parsePaymentMethodFilter(paymentMethodFilter);
  const categoriesQuery = useCategoriesQuery();
  const categories = useMemo(() => categoriesQuery.data ?? [], [categoriesQuery.data]);
  const categoryNameById = useMemo(
    () => new Map(categories.map((cat) => [cat.id_categoria, cat.nombre])),
    [categories],
  );
  const paymentMethodsQuery = usePaymentMethodsQuery();
  const paymentMethods = useMemo(
    () => paymentMethodsQuery.data ?? [],
    [paymentMethodsQuery.data],
  );
  const paymentMethodLabelById = useMemo(
    () => buildPaymentMethodLabelMap(paymentMethods),
    [paymentMethods],
  );

  const listQuery = useInstallmentsQuery({
    year: selectedMonth.year,
    month: selectedMonth.month,
    categoriaId: selectedCategoryId,
    medioPagoId: parsedPaymentMethodFilter.medioPagoId,
    sinMedioPago: parsedPaymentMethodFilter.sinMedioPago,
    includeAll: viewMode === "all",
  });

  const deleteMutation = useDeleteInstallmentMutation();
  const normalizedSearch = searchTerm.trim().toLowerCase();

  const filteredItems = useMemo(() => {
    const items = listQuery.data ?? [];
    if (!normalizedSearch) {
      return items;
    }
    return items.filter((item) => {
      const categoryName = (categoryNameById.get(item.categoria_id) ?? "").toLowerCase();
      const methodLabel =
        item.medio_pago_id !== null
          ? (paymentMethodLabelById.get(item.medio_pago_id) ?? "").toLowerCase()
          : "";
      return (
        item.concepto.toLowerCase().includes(normalizedSearch) ||
        categoryName.includes(normalizedSearch) ||
        methodLabel.includes(normalizedSearch)
      );
    });
  }, [listQuery.data, normalizedSearch, categoryNameById, paymentMethodLabelById]);

  const monthlyTotals = useMemo(
    () =>
      sumByCurrency(filteredItems, (item) =>
        item.monto_cuota_actual !== null
          ? { amount: item.monto_cuota_actual, currency: item.moneda }
          : null,
      ),
    [filteredItems],
  );

  const monthLabel = formatMonthLabel(selectedMonth);
  const hasActiveFilters = Boolean(categoryFilter || paymentMethodFilter || normalizedSearch);
  const formDialogOpen = createDialogOpen || editingItem !== null;

  function openEditForm(item: Installment): void {
    onCreateDialogOpenChange(false);
    setEditingItem(item);
  }

  function handleFormOpenChange(open: boolean): void {
    if (!open) {
      onCreateDialogOpenChange(false);
      setEditingItem(null);
    }
  }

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

      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <SegmentedToggle
          value={viewMode}
          options={VIEWS}
          ariaLabel="Vista de cuotas"
          size="default"
          className="self-start"
          onChange={(nextViewMode) => onFiltersChange({ ...filters, viewMode: nextViewMode })}
        />

        {onGoToProjection && (
          <Button
            type="button"
            variant="ghost"
            size="sm"
            className="self-start text-muted-foreground hover:text-foreground sm:self-auto"
            onClick={() =>
              onGoToProjection({
                ...parsedPaymentMethodFilter,
                fallbackLabel:
                  parsedPaymentMethodFilter.medioPagoId !== undefined
                    ? paymentMethodLabelById.get(parsedPaymentMethodFilter.medioPagoId)
                    : undefined,
              })
            }
          >
            Ver proyección 6m/12m en Tarjetas
            <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Button>
        )}
      </div>

      <Card>
        <CardContent className="flex flex-col gap-4 p-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex flex-1 flex-col gap-3 sm:flex-row sm:items-center">
            <Select
              aria-label="Filtrar por categoría"
              value={categoryFilter}
              onChange={(e) => onFiltersChange({ ...filters, categoryFilter: e.target.value })}
              className="sm:w-44"
            >
              <option value="">Todas las categorías</option>
              {categories.map((cat) => (
                <option key={cat.id_categoria} value={cat.id_categoria}>
                  {formatCategoryOptionLabel(cat)}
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
                onChange={(e) => onFiltersChange({ ...filters, searchTerm: e.target.value })}
                className="pl-9"
              />
            </div>

            {hasActiveFilters && (
              <Button
                type="button"
                variant="ghost"
                size="sm"
                onClick={() =>
                  onFiltersChange({
                    ...filters,
                    categoryFilter: "",
                    paymentMethodFilter: "",
                    searchTerm: "",
                  })
                }
              >
                Limpiar
              </Button>
            )}
          </div>

          {viewMode === "active" && (
            <div className="flex flex-wrap items-baseline gap-4 border-t border-border pt-3 sm:justify-end sm:border-t-0 sm:pt-0">
              {(monthlyTotals.hasArs || !monthlyTotals.hasUsd) && (
                <div className="text-left sm:text-right">
                  <p className="text-xs text-muted-foreground">Cuotas {monthLabel} (ARS)</p>
                  <p className="text-lg font-semibold tabular-nums text-foreground">
                    {formatCents(monthlyTotals.arsCents, "ARS")}
                  </p>
                </div>
              )}
              {monthlyTotals.hasUsd && (
                <div className="text-left sm:text-right">
                  <p className="text-xs text-muted-foreground">Cuotas {monthLabel} (USD)</p>
                  <p className="text-lg font-semibold tabular-nums text-primary">
                    {formatCents(monthlyTotals.usdCents, "USD")}
                  </p>
                </div>
              )}
            </div>
          )}

          {viewMode === "all" && (
            <p className="border-t border-border pt-3 text-sm text-muted-foreground sm:border-t-0 sm:pt-0">
              {filteredItems.length} compras registradas
            </p>
          )}
        </CardContent>
      </Card>

      <InstallmentsList
        items={filteredItems}
        categoryNameById={categoryNameById}
        paymentMethodLabelById={paymentMethodLabelById}
        isLoading={listQuery.isLoading}
        isError={listQuery.isError}
        mode={viewMode}
        monthLabel={monthLabel}
        hasActiveFilters={hasActiveFilters}
        onViewSchedule={setScheduleTarget}
        onEdit={openEditForm}
        onDelete={setDeleteTarget}
      />

      <InstallmentFormDialog
        open={formDialogOpen}
        onOpenChange={handleFormOpenChange}
        installment={editingItem}
        defaultFirstMonth={selectedMonth}
        categories={categories}
        isLoadingCategories={categoriesQuery.isLoading}
        paymentMethods={paymentMethods}
        isLoadingPaymentMethods={paymentMethodsQuery.isLoading}
      />

      <InstallmentScheduleDialog
        open={scheduleTarget !== null}
        onOpenChange={(open) => !open && setScheduleTarget(null)}
        installment={scheduleTarget}
        referenceMonth={selectedMonth}
        categoryName={
          scheduleTarget
            ? (categoryNameById.get(scheduleTarget.categoria_id) ??
              `#${scheduleTarget.categoria_id}`)
            : ""
        }
      />

      <ConfirmDeleteDialog
        open={deleteTarget !== null}
        onOpenChange={(open) => !open && setDeleteTarget(null)}
        title="Eliminar compra en cuotas"
        description={
          deleteTarget
            ? `¿Seguro que querés eliminar "${deleteTarget.concepto}" (${deleteTarget.cant_cuotas} cuotas por ${formatMoney(deleteTarget.total_financiado, deleteTarget.moneda)})? Esta acción no se puede deshacer.`
            : ""
        }
        onConfirm={async () => {
          if (deleteTarget) {
            await deleteMutation.mutateAsync(deleteTarget.id_cuota);
          }
        }}
      />
    </div>
  );
}
