import { useMemo, useState } from "react";
import { AlertCircle, Plus, Search } from "lucide-react";

import { useCategoriesQuery } from "@/features/categories";
import type { Installment } from "@/features/installments/api";
import { FutureCalendarCard } from "@/features/installments/FutureCalendarCard";
import { InstallmentFormDialog } from "@/features/installments/InstallmentFormDialog";
import { InstallmentScheduleDialog } from "@/features/installments/InstallmentScheduleDialog";
import { InstallmentsList } from "@/features/installments/InstallmentsList";
import {
  useDeleteInstallmentMutation,
  useFutureCalendarQuery,
  useInstallmentsQuery,
} from "@/features/installments/queries";
import { ConfirmDeleteDialog } from "@/shared/components/ConfirmDeleteDialog";
import { MonthSelector } from "@/shared/components/MonthSelector";
import { Button } from "@/shared/components/ui/button";
import { Card, CardContent } from "@/shared/components/ui/card";
import { Input } from "@/shared/components/ui/input";
import { Select } from "@/shared/components/ui/select";
import { useArtToday } from "@/shared/hooks/useArtToday";
import { formatMonthLabel, type YearMonth } from "@/shared/lib/dates";
import { formatCents, formatMoney, sumByCurrency } from "@/shared/lib/money";
import { cn } from "@/shared/lib/utils";

type ActiveTab = "active" | "calendar" | "all";

const TABS: readonly { value: ActiveTab; label: string }[] = [
  { value: "active", label: "Activas del mes" },
  { value: "calendar", label: "Calendario futuro" },
  { value: "all", label: "Todas" },
];

export function InstallmentsPage() {
  const { currentMonth: todayMonth } = useArtToday();
  const [selectedMonth, setSelectedMonth] = useState<YearMonth>(todayMonth);
  const [activeTab, setActiveTab] = useState<ActiveTab>("active");
  const [calendarHorizon, setCalendarHorizon] = useState<number>(12);
  const [categoryFilter, setCategoryFilter] = useState<string>("");
  const [searchTerm, setSearchTerm] = useState("");

  const [formDialogOpen, setFormDialogOpen] = useState(false);
  const [editingItem, setEditingItem] = useState<Installment | null>(null);
  const [scheduleTarget, setScheduleTarget] = useState<Installment | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<Installment | null>(null);

  const selectedCategoryId = categoryFilter ? Number.parseInt(categoryFilter, 10) : undefined;
  const categoriesQuery = useCategoriesQuery();
  const categories = useMemo(() => categoriesQuery.data ?? [], [categoriesQuery.data]);
  const categoryNameById = useMemo(
    () => new Map(categories.map((cat) => [cat.id_categoria, cat.nombre])),
    [categories],
  );

  const listQuery = useInstallmentsQuery(
    {
      year: selectedMonth.year,
      month: selectedMonth.month,
      categoriaId: selectedCategoryId,
      includeAll: activeTab === "all",
    },
    { enabled: activeTab !== "calendar" },
  );

  const calendarQuery = useFutureCalendarQuery(
    {
      year: selectedMonth.year,
      month: selectedMonth.month,
      months: calendarHorizon,
      categoriaId: selectedCategoryId,
    },
    { enabled: activeTab === "calendar" },
  );

  const deleteMutation = useDeleteInstallmentMutation();
  const normalizedSearch = searchTerm.trim().toLowerCase();

  const filteredItems = useMemo(() => {
    const items = listQuery.data ?? [];
    if (!normalizedSearch) {
      return items;
    }
    return items.filter((item) => {
      const categoryName = (categoryNameById.get(item.categoria_id) ?? "").toLowerCase();
      return (
        item.concepto.toLowerCase().includes(normalizedSearch) ||
        categoryName.includes(normalizedSearch)
      );
    });
  }, [listQuery.data, normalizedSearch, categoryNameById]);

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
  const hasActiveFilters =
    activeTab === "calendar" ? Boolean(categoryFilter) : Boolean(categoryFilter || normalizedSearch);

  function openForm(item: Installment | null): void {
    setEditingItem(item);
    setFormDialogOpen(true);
  }

  return (
    <section className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-foreground">Cuotas</h1>
          <p className="text-sm text-muted-foreground">
            Compras en cuotas activas, progreso exacto y calendario futuro.
          </p>
        </div>

        <Button type="button" variant="expense" onClick={() => openForm(null)}>
          <Plus className="h-4 w-4" aria-hidden="true" />
          Nueva compra en cuotas
        </Button>
      </div>

      {categoriesQuery.isError && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-md border border-destructive/30 bg-destructive/10 px-3 py-2.5 text-sm text-destructive"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>No se pudieron cargar las categorías. Los nombres pueden figurar incompletos.</span>
        </div>
      )}

      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div
          role="tablist"
          aria-label="Vista de cuotas"
          className="inline-flex rounded-lg border border-border bg-secondary p-1"
        >
          {TABS.map((tab) => (
            <button
              key={tab.value}
              type="button"
              role="tab"
              aria-selected={activeTab === tab.value}
              onClick={() => setActiveTab(tab.value)}
              className={cn(
                "flex-1 rounded-md px-3 py-2 text-sm font-medium transition-colors cursor-pointer sm:flex-none",
                activeTab === tab.value
                  ? "bg-card text-foreground shadow-xs"
                  : "text-muted-foreground hover:text-foreground",
              )}
            >
              {tab.label}
            </button>
          ))}
        </div>

        <MonthSelector
          selectedMonth={selectedMonth}
          todayMonth={todayMonth}
          onChange={setSelectedMonth}
          todayButtonPosition="left"
          className="w-full justify-end sm:w-auto"
        />
      </div>

      <Card>
        <CardContent className="flex flex-col gap-4 p-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex flex-1 flex-col gap-3 sm:flex-row sm:items-center">
            <Select
              aria-label="Filtrar por categoría"
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
              className="sm:w-48"
            >
              <option value="">Todas las categorías</option>
              {categories.map((cat) => (
                <option key={cat.id_categoria} value={cat.id_categoria}>
                  {cat.nombre}
                </option>
              ))}
            </Select>

            {activeTab === "calendar" ? (
              <Select
                aria-label="Horizonte del calendario futuro"
                value={calendarHorizon}
                onChange={(e) => setCalendarHorizon(Number(e.target.value))}
                className="sm:w-44"
              >
                <option value={6}>Próximos 6 meses</option>
                <option value={12}>Próximos 12 meses</option>
                <option value={24}>Próximos 24 meses</option>
              </Select>
            ) : (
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
                  onChange={(e) => setSearchTerm(e.target.value)}
                  className="pl-9"
                />
              </div>
            )}

            {hasActiveFilters && (
              <Button
                type="button"
                variant="ghost"
                size="sm"
                onClick={() => {
                  setCategoryFilter("");
                  setSearchTerm("");
                }}
              >
                Limpiar
              </Button>
            )}
          </div>

          {activeTab === "active" && (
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

          {activeTab === "all" && (
            <p className="border-t border-border pt-3 text-sm text-muted-foreground sm:border-t-0 sm:pt-0">
              {filteredItems.length} compras registradas
            </p>
          )}
        </CardContent>
      </Card>

      {activeTab === "calendar" ? (
        <FutureCalendarCard
          calendar={calendarQuery.data}
          isLoading={calendarQuery.isLoading}
          isError={calendarQuery.isError}
          onSelectMonth={(month) => {
            setSelectedMonth(month);
            setActiveTab("active");
          }}
        />
      ) : (
        <InstallmentsList
          items={filteredItems}
          categoryNameById={categoryNameById}
          isLoading={listQuery.isLoading}
          isError={listQuery.isError}
          mode={activeTab}
          monthLabel={monthLabel}
          hasActiveFilters={hasActiveFilters}
          onViewSchedule={setScheduleTarget}
          onEdit={openForm}
          onDelete={setDeleteTarget}
        />
      )}

      <InstallmentFormDialog
        open={formDialogOpen}
        onOpenChange={setFormDialogOpen}
        installment={editingItem}
        defaultFirstMonth={selectedMonth}
        categories={categories}
        isLoadingCategories={categoriesQuery.isLoading}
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
    </section>
  );
}
