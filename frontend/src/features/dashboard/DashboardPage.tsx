import { useMemo, useState } from "react";
import {
  AlertCircle,
  ArrowRight,
  CalendarClock,
  CreditCard,
  Loader2,
  PiggyBank,
  Plus,
  Receipt,
  TrendingUp,
  type LucideIcon,
} from "lucide-react";
import { Link } from "react-router-dom";

import { useCategoriesQuery } from "@/features/categories";
import { CategoryBreakdownCard } from "@/features/dashboard/CategoryBreakdownCard";
import { QuickExpenseDialog } from "@/features/dashboard/QuickExpenseDialog";
import { useMonthlyFixedExpensesQuery } from "@/features/fixed-expenses";
import { useExpensesQuery, useIncomesQuery } from "@/features/movements";
import { Button } from "@/shared/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/shared/components/ui/card";
import { useArtToday } from "@/shared/hooks/useArtToday";
import { formatMonthLabel, formatShortDisplayDate } from "@/shared/lib/dates";
import { formatCents, formatMoney, sumAmountsInCents } from "@/shared/lib/money";
import { cn } from "@/shared/lib/utils";

const RECENT_EXPENSES_LIMIT = 8;

interface KpiCardProps {
  label: string;
  value: string;
  hint: string;
  icon: LucideIcon;
  valueClassName?: string;
  muted?: boolean;
  className?: string;
}

function KpiCard({
  label,
  value,
  hint,
  icon: Icon,
  valueClassName,
  muted = false,
  className,
}: KpiCardProps) {
  return (
    <Card className={cn(muted && "bg-card/60", className)}>
      <CardContent className="flex flex-col justify-between gap-2 p-4">
        <div className="flex items-center justify-between gap-2">
          <span className="text-xs font-medium text-muted-foreground">{label}</span>
          <Icon className="h-4 w-4 shrink-0 text-muted-foreground" aria-hidden="true" />
        </div>
        <p
          className={cn(
            "text-xl font-semibold tracking-tight tabular-nums",
            muted ? "text-muted-foreground" : "text-foreground",
            valueClassName,
          )}
        >
          {value}
        </p>
        <p className="truncate text-xs text-muted-foreground">{hint}</p>
      </CardContent>
    </Card>
  );
}

export function DashboardPage() {
  const { todayIsoDate, currentMonth } = useArtToday();
  const monthLabel = formatMonthLabel(currentMonth);
  const [quickDialogOpen, setQuickDialogOpen] = useState(false);

  const categoriesQuery = useCategoriesQuery();
  const expensesQuery = useExpensesQuery(currentMonth);
  const incomesQuery = useIncomesQuery(currentMonth);
  const fixedExpensesQuery = useMonthlyFixedExpensesQuery(currentMonth);

  const categories = useMemo(() => categoriesQuery.data ?? [], [categoriesQuery.data]);
  const expenses = useMemo(() => expensesQuery.data ?? [], [expensesQuery.data]);
  const incomes = useMemo(() => incomesQuery.data ?? [], [incomesQuery.data]);
  const fixedExpenses = useMemo(() => fixedExpensesQuery.data ?? [], [fixedExpensesQuery.data]);

  const categoryNameById = useMemo(
    () => new Map(categories.map((category) => [category.id_categoria, category.nombre])),
    [categories],
  );

  const totalExpensesCents = useMemo(
    () => sumAmountsInCents(expenses.map((expense) => expense.monto)),
    [expenses],
  );

  const incomeTotals = useMemo(() => {
    const arsAmounts: string[] = [];
    const usdAmounts: string[] = [];
    for (const income of incomes) {
      if (income.moneda === "USD") {
        usdAmounts.push(income.monto);
      } else {
        arsAmounts.push(income.monto);
      }
    }
    return {
      arsCents: sumAmountsInCents(arsAmounts),
      usdCents: sumAmountsInCents(usdAmounts),
      hasUsd: usdAmounts.length > 0,
    };
  }, [incomes]);

  const fixedTotals = useMemo(() => {
    const arsAmounts: string[] = [];
    const usdAmounts: string[] = [];
    for (const fixedExpense of fixedExpenses) {
      if (fixedExpense.moneda === "USD") {
        usdAmounts.push(fixedExpense.monto);
      } else {
        arsAmounts.push(fixedExpense.monto);
      }
    }
    return {
      arsCents: sumAmountsInCents(arsAmounts),
      usdCents: sumAmountsInCents(usdAmounts),
      hasArs: arsAmounts.length > 0,
      hasUsd: usdAmounts.length > 0,
    };
  }, [fixedExpenses]);

  const partialBalanceCents = incomeTotals.arsCents - totalExpensesCents - fixedTotals.arsCents;
  const isLoadingKpis =
    expensesQuery.isLoading || incomesQuery.isLoading || fixedExpensesQuery.isLoading;
  const hasKpiError =
    expensesQuery.isError || incomesQuery.isError || fixedExpensesQuery.isError;
  const recentExpenses = expenses.slice(0, RECENT_EXPENSES_LIMIT);

  return (
    <section className="space-y-6">
      {/* Header + 1-click Quick Expense CTA */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-foreground">Inicio</h1>
          <p className="text-sm text-muted-foreground">Resumen visual de {monthLabel}.</p>
        </div>

        <Button type="button" variant="expense" onClick={() => setQuickDialogOpen(true)}>
          <Plus className="h-4 w-4" aria-hidden="true" />
          Carga rápida
        </Button>
      </div>

      {hasKpiError && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-md border border-destructive/30 bg-destructive/10 px-3 py-2.5 text-sm text-destructive"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>
            No se pudieron cargar todos los totales de {monthLabel}. Verificá que la API esté
            disponible e intentá nuevamente.
          </span>
        </div>
      )}

      {/* Monthly KPI Strip */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        <KpiCard
          label="Ingresos"
          value={
            incomesQuery.isLoading || incomesQuery.isError
              ? "—"
              : formatCents(incomeTotals.arsCents, "ARS")
          }
          hint={
            incomesQuery.isError
              ? "Error al cargar"
              : incomeTotals.hasUsd
                ? `+ ${formatCents(incomeTotals.usdCents, "USD")}`
                : incomes.length === 1
                  ? "1 ingreso en el mes"
                  : `${incomes.length} ingresos en el mes`
          }
          icon={TrendingUp}
          valueClassName={incomesQuery.isError ? "text-muted-foreground" : "text-primary"}
        />

        <KpiCard
          label="Gastos variables"
          value={
            expensesQuery.isLoading || expensesQuery.isError
              ? "—"
              : formatCents(totalExpensesCents, "ARS")
          }
          hint={
            expensesQuery.isError
              ? "Error al cargar"
              : expenses.length === 1
                ? "1 movimiento en el mes"
                : `${expenses.length} movimientos en el mes`
          }
          icon={Receipt}
          valueClassName={expensesQuery.isError ? "text-muted-foreground" : undefined}
        />

        <KpiCard
          label="Gastos fijos"
          value={
            fixedExpensesQuery.isLoading || fixedExpensesQuery.isError
              ? "—"
              : !fixedTotals.hasArs && fixedTotals.hasUsd
                ? formatCents(fixedTotals.usdCents, "USD")
                : formatCents(fixedTotals.arsCents, "ARS")
          }
          hint={
            fixedExpensesQuery.isError
              ? "Error al cargar"
              : fixedTotals.hasArs && fixedTotals.hasUsd
                ? `+ ${formatCents(fixedTotals.usdCents, "USD")}`
                : fixedExpenses.length === 1
                  ? "1 gasto fijo en el mes"
                  : `${fixedExpenses.length} gastos fijos en el mes`
          }
          icon={CalendarClock}
          valueClassName={fixedExpensesQuery.isError ? "text-muted-foreground" : undefined}
        />

        <KpiCard
          label="Cuotas del mes"
          value="—"
          hint="Se conecta en T3.2"
          icon={CreditCard}
          muted
        />

        <KpiCard
          label="Sobrante parcial"
          value={isLoadingKpis || hasKpiError ? "—" : formatCents(partialBalanceCents, "ARS")}
          hint={hasKpiError ? "Datos incompletos" : "Ingresos ARS − variables − fijos"}
          icon={PiggyBank}
          valueClassName={
            isLoadingKpis || hasKpiError
              ? "text-muted-foreground"
              : partialBalanceCents >= 0n
                ? "text-primary"
                : "text-destructive"
          }
          className="col-span-2 sm:col-span-1"
        />
      </div>

      {/* Visual Breakdown + Recent Expenses */}
      <div className="grid gap-6 lg:grid-cols-12 lg:items-start">
        <div className="lg:col-span-6">
          <CategoryBreakdownCard
            expenses={expenses}
            categoryNameById={categoryNameById}
            totalMonthCents={totalExpensesCents}
            monthLabel={monthLabel}
            isLoading={expensesQuery.isLoading}
            isError={expensesQuery.isError}
          />
        </div>

        <div className="lg:col-span-6">
          <Card>
            <CardHeader className="flex flex-row items-center justify-between gap-2 space-y-0">
              <div>
                <CardTitle className="text-base">Últimos gastos del mes</CardTitle>
                <CardDescription>Actualización automática al guardar.</CardDescription>
              </div>
              <Button variant="ghost" size="sm" asChild>
                <Link to="/movements">
                  Ver todos
                  <ArrowRight className="h-4 w-4" aria-hidden="true" />
                </Link>
              </Button>
            </CardHeader>
            <CardContent>
              {expensesQuery.isLoading ? (
                <div className="flex items-center justify-center gap-2 py-8 text-sm text-muted-foreground">
                  <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                  <span>Cargando gastos…</span>
                </div>
              ) : expensesQuery.isError ? (
                <p className="py-6 text-center text-sm text-destructive">
                  No se pudieron cargar los gastos del mes.
                </p>
              ) : recentExpenses.length === 0 ? (
                <div className="flex flex-col items-center justify-center gap-2 py-8 text-center text-muted-foreground">
                  <Receipt className="h-8 w-8 opacity-40" aria-hidden="true" />
                  <p className="text-sm">Todavía no cargaste gastos variables en {monthLabel}.</p>
                </div>
              ) : (
                <ul className="divide-y divide-border">
                  {recentExpenses.map((expense) => {
                    const categoryName =
                      categoryNameById.get(expense.categoria_id) ?? `#${expense.categoria_id}`;
                    return (
                      <li
                        key={expense.id_gasto_variable}
                        className="flex items-center justify-between gap-3 py-3 first:pt-0 last:pb-0"
                      >
                        <div className="min-w-0 space-y-0.5">
                          <div className="flex items-center gap-2">
                            <span className="inline-flex shrink-0 rounded-md bg-secondary px-2 py-0.5 text-xs font-medium text-secondary-foreground">
                              {categoryName}
                            </span>
                            <span className="text-xs text-muted-foreground">
                              {formatShortDisplayDate(expense.fecha)}
                            </span>
                          </div>
                          {expense.concepto && (
                            <p className="truncate text-sm text-foreground">{expense.concepto}</p>
                          )}
                        </div>
                        <span className="shrink-0 text-sm font-semibold tabular-nums text-foreground">
                          {formatMoney(expense.monto, "ARS")}
                        </span>
                      </li>
                    );
                  })}
                </ul>
              )}
            </CardContent>
          </Card>
        </div>
      </div>

      <QuickExpenseDialog
        open={quickDialogOpen}
        onOpenChange={setQuickDialogOpen}
        defaultDate={todayIsoDate}
      />
    </section>
  );
}
