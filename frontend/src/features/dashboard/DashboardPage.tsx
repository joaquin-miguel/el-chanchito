import { useMemo, useState } from "react";
import {
  AlertCircle,
  ArrowRight,
  BarChart3,
  CalendarClock,
  CreditCard,
  Loader2,
  PiggyBank,
  Plus,
  Receipt,
  TrendingUp,
} from "lucide-react";
import { Link } from "react-router-dom";

import {
  REFERENCE_DOLLAR_LABELS,
  useAnalyticsCategoriesQuery,
  useAnalyticsSummaryQuery,
} from "@/features/analytics";
import { useCategoriesQuery } from "@/features/categories";
import { CategoryBreakdownCard } from "@/features/dashboard/CategoryBreakdownCard";
import { QuickExpenseDialog } from "@/features/dashboard/QuickExpenseDialog";
import { useExpensesQuery } from "@/features/movements";
import { KpiCard } from "@/shared/components/KpiCard";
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
import { formatMoney, formatRate, parseAmountToCents } from "@/shared/lib/money";

const RECENT_EXPENSES_LIMIT = 8;

function formatDualCurrencyCard(
  amountArs: string,
  amountUsd: string,
  emptyHint: string,
): { value: string; hint: string } {
  const arsCents = parseAmountToCents(amountArs);
  const usdCents = parseAmountToCents(amountUsd);

  if (arsCents === 0n && usdCents > 0n) {
    return { value: formatMoney(amountUsd, "USD"), hint: "Solo en USD" };
  }
  if (usdCents > 0n) {
    return { value: formatMoney(amountArs, "ARS"), hint: `+ ${formatMoney(amountUsd, "USD")}` };
  }
  return { value: formatMoney(amountArs, "ARS"), hint: emptyHint };
}

export function DashboardPage() {
  const { todayIsoDate, currentMonth } = useArtToday();
  const monthLabel = formatMonthLabel(currentMonth);
  const [quickDialogOpen, setQuickDialogOpen] = useState(false);

  const summaryQuery = useAnalyticsSummaryQuery(currentMonth);
  const categoriesBreakdownQuery = useAnalyticsCategoriesQuery(currentMonth);
  const categoriesQuery = useCategoriesQuery();
  const expensesQuery = useExpensesQuery(currentMonth);

  const categories = useMemo(() => categoriesQuery.data ?? [], [categoriesQuery.data]);
  const expenses = useMemo(() => expensesQuery.data ?? [], [expensesQuery.data]);
  const categoryNameById = useMemo(
    () => new Map(categories.map((category) => [category.id_categoria, category.nombre])),
    [categories],
  );

  const summary = summaryQuery.data;
  const kpiUnavailable = summaryQuery.isLoading || summaryQuery.isError || !summary;

  const incomeDisplay = summary
    ? formatDualCurrencyCard(summary.ingresos_ars, summary.ingresos_usd, "Ingresos del mes")
    : null;
  const fixedDisplay = summary
    ? formatDualCurrencyCard(
        summary.gastos_fijos_ars,
        summary.gastos_fijos_usd,
        "Vigentes en el mes",
      )
    : null;
  const installmentsDisplay = summary
    ? formatDualCurrencyCard(summary.cuotas_ars, summary.cuotas_usd, "Cuotas activas del mes")
    : null;

  const surplusArsAmount = summary ? (summary.sobrante_ars_eq ?? summary.sobrante_ars) : null;
  const surplusCents = surplusArsAmount !== null ? parseAmountToCents(surplusArsAmount) : 0n;
  const surplusHint = summary
    ? summary.sobrante_usd_eq !== null
      ? `≈ ${formatMoney(summary.sobrante_usd_eq, "USD")} (${REFERENCE_DOLLAR_LABELS[summary.dolar_referencia]})`
      : parseAmountToCents(summary.sobrante_usd) !== 0n
        ? `USD nativo: ${formatMoney(summary.sobrante_usd, "USD")}`
        : `Egresos: ${formatMoney(summary.total_egresos_ars, "ARS")}`
    : "Calculando…";

  const recentExpenses = expenses.slice(0, RECENT_EXPENSES_LIMIT);

  return (
    <section className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-foreground">Inicio</h1>
          <p className="text-sm text-muted-foreground">
            Resumen en vivo de {monthLabel}
            {summary?.cotizacion_usd
              ? ` · ${REFERENCE_DOLLAR_LABELS[summary.dolar_referencia]} ${formatRate(summary.cotizacion_usd)}`
              : ""}
            .
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button variant="outline" asChild>
            <Link to="/analytics">
              <BarChart3 className="h-4 w-4" aria-hidden="true" />
              Ver análisis
            </Link>
          </Button>
          <Button type="button" variant="expense" onClick={() => setQuickDialogOpen(true)}>
            <Plus className="h-4 w-4" aria-hidden="true" />
            Carga rápida
          </Button>
        </div>
      </div>

      {summaryQuery.isError && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-md border border-destructive/30 bg-destructive/10 px-3 py-2.5 text-sm text-destructive"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>
            No se pudo cargar el resumen en vivo de {monthLabel}. Verificá que la API esté
            disponible e intentá nuevamente.
          </span>
        </div>
      )}

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        <KpiCard
          label="Ingresos"
          value={kpiUnavailable || !incomeDisplay ? "—" : incomeDisplay.value}
          hint={summaryQuery.isError ? "Error al cargar" : (incomeDisplay?.hint ?? "Cargando…")}
          icon={TrendingUp}
          valueClassName={summaryQuery.isError ? "text-muted-foreground" : "text-primary"}
        />
        <KpiCard
          label="Gastos variables"
          value={kpiUnavailable ? "—" : formatMoney(summary.gastos_variables_ars, "ARS")}
          hint={
            summaryQuery.isError
              ? "Error al cargar"
              : expenses.length === 1
                ? "1 movimiento en el mes"
                : `${expenses.length} movimientos en el mes`
          }
          icon={Receipt}
          valueClassName={summaryQuery.isError ? "text-muted-foreground" : undefined}
        />
        <KpiCard
          label="Gastos fijos"
          value={kpiUnavailable || !fixedDisplay ? "—" : fixedDisplay.value}
          hint={summaryQuery.isError ? "Error al cargar" : (fixedDisplay?.hint ?? "Cargando…")}
          icon={CalendarClock}
          valueClassName={summaryQuery.isError ? "text-muted-foreground" : undefined}
        />
        <KpiCard
          label="Cuotas del mes"
          value={kpiUnavailable || !installmentsDisplay ? "—" : installmentsDisplay.value}
          hint={
            summaryQuery.isError ? "Error al cargar" : (installmentsDisplay?.hint ?? "Cargando…")
          }
          icon={CreditCard}
          valueClassName={summaryQuery.isError ? "text-muted-foreground" : undefined}
        />
        <KpiCard
          label="Sobrante del mes"
          value={kpiUnavailable || !surplusArsAmount ? "—" : formatMoney(surplusArsAmount, "ARS")}
          hint={summaryQuery.isError ? "Datos incompletos" : surplusHint}
          icon={PiggyBank}
          valueClassName={
            kpiUnavailable
              ? "text-muted-foreground"
              : surplusCents >= 0n
                ? "text-primary"
                : "text-expense"
          }
          className="col-span-2 sm:col-span-1"
        />
      </div>

      <div className="grid gap-6 lg:grid-cols-12 lg:items-start">
        <div className="lg:col-span-6">
          <CategoryBreakdownCard
            breakdown={categoriesBreakdownQuery.data}
            monthLabel={monthLabel}
            isLoading={categoriesBreakdownQuery.isLoading}
            isError={categoriesBreakdownQuery.isError}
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
