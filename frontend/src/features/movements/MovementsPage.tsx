import { useMemo, useState } from "react";
import { AlertCircle, ChevronLeft, ChevronRight, Plus, Search } from "lucide-react";

import { useCategoriesQuery } from "@/features/categories";
import {
  INCOME_TYPE_LABELS,
  type Income,
  type VariableExpense,
} from "@/features/movements/api";
import { ExpenseFormDialog } from "@/features/movements/ExpenseFormDialog";
import { ExpensesList } from "@/features/movements/ExpensesList";
import { IncomeFormDialog } from "@/features/movements/IncomeFormDialog";
import { IncomesList } from "@/features/movements/IncomesList";
import {
  useDeleteExpenseMutation,
  useDeleteIncomeMutation,
  useExpensesQuery,
  useIncomesQuery,
} from "@/features/movements/queries";
import { ConfirmDeleteDialog } from "@/shared/components/ConfirmDeleteDialog";
import { Button } from "@/shared/components/ui/button";
import { Card, CardContent } from "@/shared/components/ui/card";
import { Input } from "@/shared/components/ui/input";
import { Select } from "@/shared/components/ui/select";
import { useArtToday } from "@/shared/hooks/useArtToday";
import {
  formatDisplayDate,
  formatMonthLabel,
  formatYearMonthStartIso,
  isAtMaxMovementMonth,
  isAtMinMovementMonth,
  shiftYearMonth,
  type YearMonth,
} from "@/shared/lib/dates";
import { formatCents, formatMoney, sumAmountsInCents } from "@/shared/lib/money";
import { cn } from "@/shared/lib/utils";

type ActiveTab = "expenses" | "incomes";

type DeleteTarget =
  | { kind: "expense"; item: VariableExpense }
  | { kind: "income"; item: Income };

export function MovementsPage() {
  const { todayIsoDate, currentMonth: todayMonth } = useArtToday();
  const [selectedMonth, setSelectedMonth] = useState<YearMonth>(todayMonth);
  const [activeTab, setActiveTab] = useState<ActiveTab>("expenses");

  const [categoryFilter, setCategoryFilter] = useState<string>("");
  const [incomeTypeFilter, setIncomeTypeFilter] = useState<string>("");
  const [searchTerm, setSearchTerm] = useState("");

  const [expenseDialogOpen, setExpenseDialogOpen] = useState(false);
  const [editingExpense, setEditingExpense] = useState<VariableExpense | null>(null);
  const [incomeDialogOpen, setIncomeDialogOpen] = useState(false);
  const [editingIncome, setEditingIncome] = useState<Income | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<DeleteTarget | null>(null);

  const selectedCategoryId = categoryFilter ? Number.parseInt(categoryFilter, 10) : undefined;

  const categoriesQuery = useCategoriesQuery();
  const categories = useMemo(() => categoriesQuery.data ?? [], [categoriesQuery.data]);

  const expensesQuery = useExpensesQuery({
    year: selectedMonth.year,
    month: selectedMonth.month,
    categoriaId: selectedCategoryId,
  });
  const incomesQuery = useIncomesQuery({
    year: selectedMonth.year,
    month: selectedMonth.month,
  });

  const deleteExpenseMutation = useDeleteExpenseMutation();
  const deleteIncomeMutation = useDeleteIncomeMutation();

  const categoryNameById = useMemo(
    () => new Map(categories.map((category) => [category.id_categoria, category.nombre])),
    [categories],
  );

  const normalizedSearch = searchTerm.trim().toLowerCase();

  const filteredExpenses = useMemo(() => {
    const items = expensesQuery.data ?? [];
    if (!normalizedSearch) {
      return items;
    }
    return items.filter((expense) => {
      const concept = (expense.concepto ?? "").toLowerCase();
      const categoryName = (categoryNameById.get(expense.categoria_id) ?? "").toLowerCase();
      return concept.includes(normalizedSearch) || categoryName.includes(normalizedSearch);
    });
  }, [expensesQuery.data, normalizedSearch, categoryNameById]);

  const filteredIncomes = useMemo(() => {
    const items = incomesQuery.data ?? [];
    return items.filter((income) => {
      if (incomeTypeFilter && income.tipo !== incomeTypeFilter) {
        return false;
      }
      if (!normalizedSearch) {
        return true;
      }
      const concept = income.concepto.toLowerCase();
      const typeLabel = INCOME_TYPE_LABELS[income.tipo].toLowerCase();
      return concept.includes(normalizedSearch) || typeLabel.includes(normalizedSearch);
    });
  }, [incomesQuery.data, incomeTypeFilter, normalizedSearch]);

  const expensesTotalCents = useMemo(
    () => sumAmountsInCents(filteredExpenses.map((expense) => expense.monto)),
    [filteredExpenses],
  );

  const incomeTotals = useMemo(() => {
    const arsAmounts: string[] = [];
    const usdAmounts: string[] = [];
    for (const income of filteredIncomes) {
      if (income.moneda === "USD") {
        usdAmounts.push(income.monto);
      } else {
        arsAmounts.push(income.monto);
      }
    }
    return {
      arsCents: sumAmountsInCents(arsAmounts),
      usdCents: sumAmountsInCents(usdAmounts),
      hasArs: arsAmounts.length > 0,
      hasUsd: usdAmounts.length > 0,
    };
  }, [filteredIncomes]);

  const isCurrentMonth =
    selectedMonth.year === todayMonth.year && selectedMonth.month === todayMonth.month;
  const monthLabel = formatMonthLabel(selectedMonth);
  const atMinMonth = isAtMinMovementMonth(selectedMonth);
  const atMaxMonth = isAtMaxMovementMonth(selectedMonth);
  const defaultNewMovementDate = isCurrentMonth
    ? todayIsoDate
    : formatYearMonthStartIso(selectedMonth);

  function openNewExpense(): void {
    setEditingExpense(null);
    setExpenseDialogOpen(true);
  }

  function openEditExpense(expense: VariableExpense): void {
    setEditingExpense(expense);
    setExpenseDialogOpen(true);
  }

  function openNewIncome(): void {
    setEditingIncome(null);
    setIncomeDialogOpen(true);
  }

  function openEditIncome(income: Income): void {
    setEditingIncome(income);
    setIncomeDialogOpen(true);
  }

  async function handleConfirmDelete(): Promise<void> {
    if (!deleteTarget) {
      return;
    }
    if (deleteTarget.kind === "expense") {
      await deleteExpenseMutation.mutateAsync(deleteTarget.item.id_gasto_variable);
    } else {
      await deleteIncomeMutation.mutateAsync(deleteTarget.item.id_ingreso);
    }
  }

  const deleteDialogCopy = useMemo(() => {
    if (!deleteTarget) {
      return { title: "", description: "" };
    }
    if (deleteTarget.kind === "expense") {
      const label =
        deleteTarget.item.concepto ??
        categoryNameById.get(deleteTarget.item.categoria_id) ??
        "Gasto variable";
      return {
        title: "Eliminar gasto variable",
        description: `¿Seguro que querés eliminar "${label}" por ${formatMoney(deleteTarget.item.monto, "ARS")} del ${formatDisplayDate(deleteTarget.item.fecha)}? Esta acción no se puede deshacer.`,
      };
    }
    return {
      title: "Eliminar ingreso",
      description: `¿Seguro que querés eliminar "${deleteTarget.item.concepto}" por ${formatMoney(deleteTarget.item.monto, deleteTarget.item.moneda)} del ${formatDisplayDate(deleteTarget.item.fecha)}? Esta acción no se puede deshacer.`,
    };
  }, [deleteTarget, categoryNameById]);

  const hasActiveFilters =
    activeTab === "expenses"
      ? Boolean(categoryFilter || normalizedSearch)
      : Boolean(incomeTypeFilter || normalizedSearch);

  function resetFilters(): void {
    setCategoryFilter("");
    setIncomeTypeFilter("");
    setSearchTerm("");
  }

  return (
    <section className="space-y-6">
      {/* Header + Month Selector ("Mes actual" pinned to the left so arrows never shift) */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-foreground">Movimientos</h1>
          <p className="text-sm text-muted-foreground">
            Consultá, editá y filtrá tus gastos variables e ingresos por mes.
          </p>
        </div>

        <div className="flex w-full items-center justify-end gap-2 sm:w-auto">
          {!isCurrentMonth && (
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => setSelectedMonth(todayMonth)}
            >
              Mes actual
            </Button>
          )}

          <div className="flex shrink-0 items-center rounded-lg border border-border bg-card p-1 shadow-xs">
            <Button
              type="button"
              variant="ghost"
              size="icon"
              className="h-8 w-8"
              aria-label="Mes anterior"
              disabled={atMinMonth}
              onClick={() => setSelectedMonth((prev) => shiftYearMonth(prev, -1))}
            >
              <ChevronLeft className="h-4 w-4" aria-hidden="true" />
            </Button>
            <span className="min-w-36 px-2 text-center text-sm font-medium text-foreground">
              {monthLabel}
            </span>
            <Button
              type="button"
              variant="ghost"
              size="icon"
              className="h-8 w-8"
              aria-label="Mes siguiente"
              disabled={atMaxMonth}
              onClick={() => setSelectedMonth((prev) => shiftYearMonth(prev, 1))}
            >
              <ChevronRight className="h-4 w-4" aria-hidden="true" />
            </Button>
          </div>
        </div>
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

      {/* Tabs + Primary Create Action */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div
          role="tablist"
          aria-label="Tipo de movimiento"
          className="inline-flex rounded-lg border border-border bg-secondary p-1"
        >
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "expenses"}
            onClick={() => setActiveTab("expenses")}
            className={cn(
              "flex-1 rounded-md px-3.5 py-2 text-sm font-medium transition-colors cursor-pointer sm:flex-none",
              activeTab === "expenses"
                ? "bg-card text-foreground shadow-xs"
                : "text-muted-foreground hover:text-foreground",
            )}
          >
            Gastos variables
            {expensesQuery.data ? ` (${filteredExpenses.length})` : ""}
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "incomes"}
            onClick={() => setActiveTab("incomes")}
            className={cn(
              "flex-1 rounded-md px-3.5 py-2 text-sm font-medium transition-colors cursor-pointer sm:flex-none",
              activeTab === "incomes"
                ? "bg-card text-foreground shadow-xs"
                : "text-muted-foreground hover:text-foreground",
            )}
          >
            Ingresos
            {incomesQuery.data ? ` (${filteredIncomes.length})` : ""}
          </button>
        </div>

        <Button
          type="button"
          variant={activeTab === "expenses" ? "expense" : "default"}
          onClick={activeTab === "expenses" ? openNewExpense : openNewIncome}
        >
          <Plus className="h-4 w-4" aria-hidden="true" />
          {activeTab === "expenses" ? "Nuevo gasto" : "Nuevo ingreso"}
        </Button>
      </div>

      {/* Filters + Live Total Strip */}
      <Card>
        <CardContent className="flex flex-col gap-4 p-4 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex flex-1 flex-col gap-3 sm:flex-row sm:items-center">
            {activeTab === "expenses" ? (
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
            ) : (
              <Select
                aria-label="Filtrar por tipo de ingreso"
                value={incomeTypeFilter}
                onChange={(event) => setIncomeTypeFilter(event.target.value)}
                className="sm:w-52"
              >
                <option value="">Todos los tipos</option>
                <option value="sueldo">Sueldo</option>
                <option value="bono">Bono</option>
                <option value="otro">Otro</option>
              </Select>
            )}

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
            {activeTab === "expenses" ? (
              <div className="text-left sm:text-right">
                <p className="text-xs text-muted-foreground">
                  {hasActiveFilters ? "Total filtrado" : "Total del mes"}
                </p>
                <p className="text-lg font-semibold tabular-nums text-foreground">
                  {formatCents(expensesTotalCents, "ARS")}
                </p>
              </div>
            ) : (
              <div className="flex flex-wrap items-baseline gap-4 sm:justify-end">
                {(incomeTotals.hasArs || !incomeTotals.hasUsd) && (
                  <div className="text-left sm:text-right">
                    <p className="text-xs text-muted-foreground">Total ARS</p>
                    <p className="text-lg font-semibold tabular-nums text-foreground">
                      {formatCents(incomeTotals.arsCents, "ARS")}
                    </p>
                  </div>
                )}
                {incomeTotals.hasUsd && (
                  <div className="text-left sm:text-right">
                    <p className="text-xs text-muted-foreground">Total USD</p>
                    <p className="text-lg font-semibold tabular-nums text-primary">
                      {formatCents(incomeTotals.usdCents, "USD")}
                    </p>
                  </div>
                )}
              </div>
            )}
          </div>
        </CardContent>
      </Card>

      {/* Movement List */}
      {activeTab === "expenses" ? (
        <ExpensesList
          expenses={filteredExpenses}
          categoryNameById={categoryNameById}
          isLoading={expensesQuery.isLoading}
          isError={expensesQuery.isError}
          monthLabel={monthLabel}
          hasActiveFilters={hasActiveFilters}
          onEdit={openEditExpense}
          onDelete={(expense) => setDeleteTarget({ kind: "expense", item: expense })}
        />
      ) : (
        <IncomesList
          incomes={filteredIncomes}
          isLoading={incomesQuery.isLoading}
          isError={incomesQuery.isError}
          monthLabel={monthLabel}
          hasActiveFilters={hasActiveFilters}
          onEdit={openEditIncome}
          onDelete={(income) => setDeleteTarget({ kind: "income", item: income })}
        />
      )}

      {/* Dialogs */}
      <ExpenseFormDialog
        open={expenseDialogOpen}
        onOpenChange={setExpenseDialogOpen}
        expense={editingExpense}
        defaultDate={defaultNewMovementDate}
        categories={categories}
        isLoadingCategories={categoriesQuery.isLoading}
      />

      <IncomeFormDialog
        open={incomeDialogOpen}
        onOpenChange={setIncomeDialogOpen}
        income={editingIncome}
        defaultDate={defaultNewMovementDate}
      />

      <ConfirmDeleteDialog
        open={deleteTarget !== null}
        onOpenChange={(open) => {
          if (!open) {
            setDeleteTarget(null);
          }
        }}
        title={deleteDialogCopy.title}
        description={deleteDialogCopy.description}
        onConfirm={handleConfirmDelete}
      />
    </section>
  );
}
