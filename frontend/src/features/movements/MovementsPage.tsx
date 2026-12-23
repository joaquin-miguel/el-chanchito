import { useMemo, useState } from "react";
import { AlertCircle, Plus, Receipt, Search, TrendingUp } from "lucide-react";
import { useLocation } from "react-router-dom";

import { formatCategoryOptionLabel, useCategoriesQuery } from "@/features/categories";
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
import {
  buildPaymentMethodLabelMap,
  parsePaymentMethodFilter,
  PaymentMethodFilterSelect,
  usePaymentMethodsQuery,
} from "@/features/payment-methods";
import { ConfirmDeleteDialog } from "@/shared/components/ConfirmDeleteDialog";
import { MonthSelector } from "@/shared/components/MonthSelector";
import { PageTabPanel, PageTabs, type PageTabItem } from "@/shared/components/PageTabs";
import { Button } from "@/shared/components/ui/button";
import { Input } from "@/shared/components/ui/input";
import { Select } from "@/shared/components/ui/select";
import { useSelectedMonth } from "@/shared/context/selected-month-context";
import { useArtToday } from "@/shared/hooks/useArtToday";
import { useUrlTab } from "@/shared/hooks/useUrlTab";
import {
  formatDisplayDate,
  formatMonthLabel,
  formatYearMonthStartIso,
} from "@/shared/lib/dates";
import { formatCents, formatMoney, sumAmountsInCents, sumByCurrency } from "@/shared/lib/money";

type ActiveTab = "expenses" | "incomes";

function parseMovementsTab(tabParam: string | null): ActiveTab {
  return tabParam === "incomes" ? "incomes" : "expenses";
}

type DeleteTarget =
  | { kind: "expense"; item: VariableExpense }
  | { kind: "income"; item: Income };

type OpenMovementDialog = { kind: "expense" | "income"; locationKey: string };

export function MovementsPage() {
  const { todayIsoDate, currentMonth: todayMonth } = useArtToday();
  const { selectedMonth, setSelectedMonth } = useSelectedMonth();
  const location = useLocation();
  const [openDialog, setOpenDialog] = useState<OpenMovementDialog | null>(null);
  const { activeTab, setActiveTab } = useUrlTab({
    defaultTab: "expenses",
    parseTab: parseMovementsTab,
    onTabChange: () => setOpenDialog(null),
  });

  const [categoryFilter, setCategoryFilter] = useState<string>("");
  const [paymentMethodFilter, setPaymentMethodFilter] = useState<string>("");
  const [expenseSearchTerm, setExpenseSearchTerm] = useState("");
  const [incomeTypeFilter, setIncomeTypeFilter] = useState<string>("");
  const [incomeSearchTerm, setIncomeSearchTerm] = useState("");

  const [editingExpense, setEditingExpense] = useState<VariableExpense | null>(null);
  const [editingIncome, setEditingIncome] = useState<Income | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<DeleteTarget | null>(null);

  const expenseDialogOpen =
    openDialog?.kind === "expense" && openDialog.locationKey === location.key;
  const incomeDialogOpen =
    openDialog?.kind === "income" && openDialog.locationKey === location.key;

  const selectedCategoryId = categoryFilter ? Number.parseInt(categoryFilter, 10) : undefined;
  const parsedPaymentMethodFilter = parsePaymentMethodFilter(paymentMethodFilter);

  const categoriesQuery = useCategoriesQuery();
  const categories = useMemo(() => categoriesQuery.data ?? [], [categoriesQuery.data]);
  const paymentMethodsQuery = usePaymentMethodsQuery();
  const paymentMethods = useMemo(
    () => paymentMethodsQuery.data ?? [],
    [paymentMethodsQuery.data],
  );

  const expensesQuery = useExpensesQuery({
    year: selectedMonth.year,
    month: selectedMonth.month,
    categoriaId: selectedCategoryId,
    medioPagoId: parsedPaymentMethodFilter.medioPagoId,
    sinMedioPago: parsedPaymentMethodFilter.sinMedioPago,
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
  const paymentMethodLabelById = useMemo(
    () => buildPaymentMethodLabelMap(paymentMethods),
    [paymentMethods],
  );

  const normalizedExpenseSearch = expenseSearchTerm.trim().toLowerCase();
  const normalizedIncomeSearch = incomeSearchTerm.trim().toLowerCase();

  const filteredExpenses = useMemo(() => {
    const items = expensesQuery.data ?? [];
    if (!normalizedExpenseSearch) {
      return items;
    }
    return items.filter((expense) => {
      const concept = (expense.concepto ?? "").toLowerCase();
      const categoryName = (categoryNameById.get(expense.categoria_id) ?? "").toLowerCase();
      const methodLabel =
        expense.medio_pago_id !== null
          ? (paymentMethodLabelById.get(expense.medio_pago_id) ?? "").toLowerCase()
          : "";
      return (
        concept.includes(normalizedExpenseSearch) ||
        categoryName.includes(normalizedExpenseSearch) ||
        methodLabel.includes(normalizedExpenseSearch)
      );
    });
  }, [expensesQuery.data, normalizedExpenseSearch, categoryNameById, paymentMethodLabelById]);

  const filteredIncomes = useMemo(() => {
    const items = incomesQuery.data ?? [];
    return items.filter((income) => {
      if (incomeTypeFilter && income.tipo !== incomeTypeFilter) {
        return false;
      }
      if (!normalizedIncomeSearch) {
        return true;
      }
      const concept = income.concepto.toLowerCase();
      const typeLabel = INCOME_TYPE_LABELS[income.tipo].toLowerCase();
      return concept.includes(normalizedIncomeSearch) || typeLabel.includes(normalizedIncomeSearch);
    });
  }, [incomesQuery.data, incomeTypeFilter, normalizedIncomeSearch]);

  const expensesTotalCents = useMemo(
    () => sumAmountsInCents(filteredExpenses.map((expense) => expense.monto)),
    [filteredExpenses],
  );

  const incomeTotals = useMemo(
    () =>
      sumByCurrency(filteredIncomes, (income) => ({
        amount: income.monto,
        currency: income.moneda,
      })),
    [filteredIncomes],
  );

  const isCurrentMonth =
    selectedMonth.year === todayMonth.year && selectedMonth.month === todayMonth.month;
  const monthLabel = formatMonthLabel(selectedMonth);
  const defaultNewMovementDate = isCurrentMonth
    ? todayIsoDate
    : formatYearMonthStartIso(selectedMonth);

  function openNewExpense(): void {
    setEditingExpense(null);
    setOpenDialog({ kind: "expense", locationKey: location.key });
  }

  function openEditExpense(expense: VariableExpense): void {
    setEditingExpense(expense);
    setOpenDialog({ kind: "expense", locationKey: location.key });
  }

  function openNewIncome(): void {
    setEditingIncome(null);
    setOpenDialog({ kind: "income", locationKey: location.key });
  }

  function openEditIncome(income: Income): void {
    setEditingIncome(income);
    setOpenDialog({ kind: "income", locationKey: location.key });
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

  const activeSearchTerm = activeTab === "expenses" ? expenseSearchTerm : incomeSearchTerm;

  const hasActiveFilters =
    activeTab === "expenses"
      ? Boolean(categoryFilter || paymentMethodFilter || normalizedExpenseSearch)
      : Boolean(incomeTypeFilter || normalizedIncomeSearch);

  function resetFilters(): void {
    if (activeTab === "expenses") {
      setCategoryFilter("");
      setPaymentMethodFilter("");
      setExpenseSearchTerm("");
    } else {
      setIncomeTypeFilter("");
      setIncomeSearchTerm("");
    }
  }

  const movementTabs: readonly PageTabItem<ActiveTab>[] = useMemo(
    () => [
      {
        value: "expenses",
        label: "Gastos variables",
        mobileLabel: "Gastos",
        icon: Receipt,
        count: expensesQuery.data ? filteredExpenses.length : undefined,
      },
      {
        value: "incomes",
        label: "Ingresos",
        icon: TrendingUp,
        count: incomesQuery.data ? filteredIncomes.length : undefined,
      },
    ],
    [expensesQuery.data, filteredExpenses.length, incomesQuery.data, filteredIncomes.length],
  );

  return (
    <section className="space-y-6">
      {/* Header + Month Selector + Primary Create Action */}
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-foreground">Movimientos</h1>
          <p className="text-sm text-muted-foreground">
            Consultá, editá y filtrá tus gastos variables e ingresos · {monthLabel}.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <MonthSelector
            selectedMonth={selectedMonth}
            todayMonth={todayMonth}
            onChange={setSelectedMonth}
            todayButtonPosition="left"
          />
          <Button
            type="button"
            onClick={activeTab === "expenses" ? openNewExpense : openNewIncome}
          >
            <Plus className="h-4 w-4" aria-hidden="true" />
            {activeTab === "expenses" ? "Nuevo gasto" : "Nuevo ingreso"}
          </Button>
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

      <PageTabs
        tabs={movementTabs}
        value={activeTab}
        onChange={setActiveTab}
        ariaLabel="Tipo de movimiento"
        idPrefix="movements"
      />

      <PageTabPanel idPrefix="movements" value={activeTab} className="space-y-6">
        {/* Filters + Live Total Strip */}
        <div className="flex flex-col gap-4 rounded-lg border border-border/70 bg-secondary/40 p-3.5 sm:flex-row sm:items-center sm:justify-between sm:p-4">
          <div className="flex flex-1 flex-col gap-3 sm:flex-row sm:items-center">
            {activeTab === "expenses" ? (
              <>
                <Select
                  aria-label="Filtrar por categoría"
                  value={categoryFilter}
                  onChange={(event) => setCategoryFilter(event.target.value)}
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
                  onChange={setPaymentMethodFilter}
                  paymentMethods={paymentMethods}
                  className="sm:w-48"
                />
              </>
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
                value={activeSearchTerm}
                onChange={(event) => {
                  const next = event.target.value;
                  if (activeTab === "expenses") {
                    setExpenseSearchTerm(next);
                  } else {
                    setIncomeSearchTerm(next);
                  }
                }}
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
                    <p className="text-lg font-semibold tabular-nums text-income">
                      {formatCents(incomeTotals.arsCents, "ARS")}
                    </p>
                  </div>
                )}
                {incomeTotals.hasUsd && (
                  <div className="text-left sm:text-right">
                    <p className="text-xs text-muted-foreground">Total USD</p>
                    <p className="text-lg font-semibold tabular-nums text-income">
                      {formatCents(incomeTotals.usdCents, "USD")}
                    </p>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>

        {/* Movement List */}
        {activeTab === "expenses" ? (
          <ExpensesList
            expenses={filteredExpenses}
            categoryNameById={categoryNameById}
            paymentMethodLabelById={paymentMethodLabelById}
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
      </PageTabPanel>

      {/* Dialogs */}
      <ExpenseFormDialog
        open={expenseDialogOpen}
        onOpenChange={(open) =>
          setOpenDialog(open ? { kind: "expense", locationKey: location.key } : null)
        }
        expense={editingExpense}
        defaultDate={defaultNewMovementDate}
        categories={categories}
        isLoadingCategories={categoriesQuery.isLoading}
        paymentMethods={paymentMethods}
        isLoadingPaymentMethods={paymentMethodsQuery.isLoading}
      />

      <IncomeFormDialog
        open={incomeDialogOpen}
        onOpenChange={(open) =>
          setOpenDialog(open ? { kind: "income", locationKey: location.key } : null)
        }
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
