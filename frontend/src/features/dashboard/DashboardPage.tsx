import { lazy, Suspense, useMemo, useState, type ReactNode } from "react";
import {
  AlertCircle,
  ArrowRight,
  BarChart3,
  ChevronRight,
  CreditCard,
  Eye,
  EyeOff,
  Loader2,
  PiggyBank,
  Receipt,
  Repeat,
  TrendingUp,
  type LucideIcon,
} from "lucide-react";
import { Link } from "react-router-dom";

import {
  REFERENCE_DOLLAR_LABELS,
  toConsolidatedArsCents,
  useAnalyticsSummaryQuery,
  type MonthlySummary,
} from "@/features/analytics";
import { BudgetProgressCard, useBudgetStatusQuery } from "@/features/budgets";
import { useCategoriesQuery } from "@/features/categories";
import { IncomeVsExpensesCard } from "@/features/dashboard/IncomeVsExpensesCard";
import {
  formatMaskedCents,
  formatMaskedMoney,
  formatSharePercent,
  resolveDashboardFlow,
  type ResolvedDashboardFlow,
} from "@/features/dashboard/summary-flow";
import { useInstallmentsQuery, type Installment } from "@/features/installments";
import {
  useDeleteExpenseMutation,
  useExpensesQuery,
  type VariableExpense,
} from "@/features/movements";
import { usePaymentMethodsQuery } from "@/features/payment-methods";
import { DEFAULT_BUDGET_RULES, useSettingsQuery, type BudgetRules } from "@/features/settings";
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
import { formatDisplayDate, formatMonthLabel, formatShortDisplayDate } from "@/shared/lib/dates";
import { formatMoney, formatRate, parseAmountToCents } from "@/shared/lib/money";
import { getCardsTabPath } from "@/shared/lib/routes";
import { cn } from "@/shared/lib/utils";

const RECENT_EXPENSES_LIMIT = 8;
const ACTIVE_INSTALLMENTS_LIMIT = 8;
const KPI_PRIVACY_STORAGE_KEY = "el-chanchito:dashboard-kpi-privacy";

function readStoredKpiPrivacy(): boolean {
  try {
    return window.localStorage.getItem(KPI_PRIVACY_STORAGE_KEY) === "1";
  } catch {
    return false;
  }
}

// Load row-detail dialogs on demand so initial `/` PWA entry stays lean.
const ExpenseFormDialog = lazy(() =>
  import("@/features/movements/ExpenseFormDialog").then((mod) => ({
    default: mod.ExpenseFormDialog,
  })),
);
const InstallmentScheduleDialog = lazy(() =>
  import("@/features/installments/InstallmentScheduleDialog").then((mod) => ({
    default: mod.InstallmentScheduleDialog,
  })),
);
const ConfirmDeleteDialog = lazy(() =>
  import("@/shared/components/ConfirmDeleteDialog").then((mod) => ({
    default: mod.ConfirmDeleteDialog,
  })),
);

interface KpiDisplay {
  value: string;
  hint: string;
}

interface DashboardThresholdStatus {
  fixedBadge: string | null;
  fixedTitle: string | null;
  variableBadge: string | null;
  variableTitle: string | null;
  savingsBadge: string | null;
  savingsTitle: string | null;
  fixedExceeded: boolean;
  variableExceeded: boolean;
  savingsMetGoal: boolean;
  savingsNegative: boolean;
}

/** Evaluate user-configured % thresholds strictly in `bigint` cents (zero floating-point). */
function evaluateDashboardThresholds(
  flow: ResolvedDashboardFlow,
  rules: Readonly<BudgetRules> | null,
): DashboardThresholdStatus {
  const hasArsComparableFlow = flow.mode === "consolidated_ars" || flow.mode === "native_ars";
  const surplusCents = hasArsComparableFlow
    ? flow.surplusCents
    : flow.mode === "unvalued_mixed"
      ? flow.surplusCents
      : 0n;
  const savingsNegative = surplusCents < 0n;

  // Wait for persisted rules before coloring thresholds so custom limits never flash stale 40/40/20 colors.
  if (rules === null || !hasArsComparableFlow || flow.incomeCents <= 0n) {
    return {
      fixedBadge: null,
      fixedTitle: null,
      variableBadge: null,
      variableTitle: null,
      savingsBadge: null,
      savingsTitle: null,
      fixedExceeded: false,
      variableExceeded: false,
      savingsMetGoal: false,
      savingsNegative,
    };
  }

  const { incomeCents, fixedCommittedCents, variableCents } = flow;

  // Exact cross-multiplication avoids float drift at boundary percentages (e.g. exact 20% or 40%).
  const fixedLimit = BigInt(rules.regla_fijos_pct);
  const variableLimit = BigInt(rules.regla_variables_pct);
  const savingsGoal = BigInt(rules.regla_ahorro_pct);

  const fixedExceeded = fixedCommittedCents * 100n > incomeCents * fixedLimit;
  const variableExceeded = variableCents * 100n > incomeCents * variableLimit;
  const savingsMetGoal = !savingsNegative && surplusCents * 100n >= incomeCents * savingsGoal;

  const fixedBadge = formatSharePercent(
    fixedCommittedCents,
    incomeCents,
    fixedExceeded ? { limitPct: rules.regla_fijos_pct, kind: "exceeded" } : undefined,
  );
  const variableBadge = formatSharePercent(
    variableCents,
    incomeCents,
    variableExceeded ? { limitPct: rules.regla_variables_pct, kind: "exceeded" } : undefined,
  );
  const savingsBadge = formatSharePercent(
    surplusCents,
    incomeCents,
    !savingsNegative && !savingsMetGoal
      ? { limitPct: rules.regla_ahorro_pct, kind: "below_goal" }
      : undefined,
  );

  return {
    fixedBadge,
    fixedTitle: `${fixedBadge} del ingreso (límite ${rules.regla_fijos_pct}%)`,
    variableBadge,
    variableTitle: `${variableBadge} del ingreso (límite ${rules.regla_variables_pct}%)`,
    savingsBadge,
    savingsTitle: `${savingsBadge} del ingreso (objetivo ≥ ${rules.regla_ahorro_pct}%)`,
    fixedExceeded,
    variableExceeded,
    savingsMetGoal,
    savingsNegative,
  };
}

/** Build consolidated ARS value when FX exists so `Ingresos - Gasto fijo - Gasto variable = Sobrante` holds. */
function buildConsolidatedCard(
  amountArs: string,
  amountUsd: string,
  rate: string | null,
  defaultHint: string,
  masked: boolean,
): KpiDisplay {
  const arsCents = parseAmountToCents(amountArs);
  const usdCents = parseAmountToCents(amountUsd);

  if (rate !== null) {
    const consolidatedCents = toConsolidatedArsCents(amountArs, amountUsd, rate);
    return {
      value: formatMaskedCents(consolidatedCents, "ARS", masked),
      hint: usdCents > 0n ? `Incluye ${formatMaskedCents(usdCents, "USD", masked)}` : defaultHint,
    };
  }
  if (arsCents === 0n && usdCents > 0n) {
    return { value: formatMaskedMoney(amountUsd, "USD", masked), hint: "Solo en USD" };
  }
  if (usdCents > 0n) {
    return {
      value: formatMaskedMoney(amountArs, "ARS", masked),
      hint: `+ ${formatMaskedMoney(amountUsd, "USD", masked)}`,
    };
  }
  return { value: formatMaskedMoney(amountArs, "ARS", masked), hint: defaultHint };
}

/** Combine fixed expenses + active installments strictly in `bigint` cents. */
function buildFixedPlusInstallmentsCard(
  summary: MonthlySummary,
  flow: ResolvedDashboardFlow,
  masked: boolean,
): KpiDisplay {
  if (flow.mode === "consolidated_ars" || flow.mode === "native_ars") {
    return {
      value: formatMaskedCents(flow.fixedCommittedCents, "ARS", masked),
      hint: `Fijos ${formatMaskedCents(flow.fixedPartCents, "ARS", masked)} · Cuotas ${formatMaskedCents(flow.installmentsPartCents, "ARS", masked)}`,
    };
  }
  if (flow.mode === "native_usd") {
    return { value: formatMaskedCents(flow.fixedCommittedCents, "USD", masked), hint: "Solo en USD" };
  }

  const fixedArsCents = parseAmountToCents(summary.gastos_fijos_ars);
  const fixedUsdCents = parseAmountToCents(summary.gastos_fijos_usd);
  const installmentsArsCents = parseAmountToCents(summary.cuotas_ars);
  const installmentsUsdCents = parseAmountToCents(summary.cuotas_usd);
  const totalArsCents = fixedArsCents + installmentsArsCents;
  const totalUsdCents = fixedUsdCents + installmentsUsdCents;
  if (totalArsCents === 0n && totalUsdCents > 0n) {
    return { value: formatMaskedCents(totalUsdCents, "USD", masked), hint: "Solo en USD" };
  }
  if (totalUsdCents > 0n) {
    return {
      value: formatMaskedCents(totalArsCents, "ARS", masked),
      hint: `+ ${formatMaskedCents(totalUsdCents, "USD", masked)}`,
    };
  }
  return {
    value: formatMaskedCents(totalArsCents, "ARS", masked),
    hint: `Fijos ${formatMaskedCents(fixedArsCents, "ARS", masked)} · Cuotas ${formatMaskedCents(installmentsArsCents, "ARS", masked)}`,
  };
}

interface DashboardFeedCardProps {
  title: string;
  description: string;
  linkTo: string;
  linkLabel: string;
  isLoading: boolean;
  loadingLabel: string;
  isError: boolean;
  errorMessage: string;
  isEmpty: boolean;
  emptyIcon: LucideIcon;
  emptyMessage: string;
  children: ReactNode;
}

function DashboardFeedCard({
  title,
  description,
  linkTo,
  linkLabel,
  isLoading,
  loadingLabel,
  isError,
  errorMessage,
  isEmpty,
  emptyIcon: EmptyIcon,
  emptyMessage,
  children,
}: DashboardFeedCardProps) {
  return (
    <Card>
      <CardHeader className="flex flex-row items-center justify-between gap-2 space-y-0">
        <div>
          <CardTitle className="text-base">{title}</CardTitle>
          <CardDescription>{description}</CardDescription>
        </div>
        <Button variant="ghost" size="sm" asChild>
          <Link to={linkTo}>
            {linkLabel}
            <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </Link>
        </Button>
      </CardHeader>
      <CardContent>
        {isLoading ? (
          <div className="flex items-center justify-center gap-2 py-8 text-sm text-muted-foreground">
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            <span>{loadingLabel}</span>
          </div>
        ) : isError ? (
          <p className="py-6 text-center text-sm text-destructive">{errorMessage}</p>
        ) : isEmpty ? (
          <div className="flex flex-col items-center justify-center gap-2 py-8 text-center text-muted-foreground">
            <EmptyIcon className="h-8 w-8 opacity-40" aria-hidden="true" />
            <p className="text-sm">{emptyMessage}</p>
          </div>
        ) : (
          children
        )}
      </CardContent>
    </Card>
  );
}

export function DashboardPage() {
  const { currentMonth } = useArtToday();
  const monthLabel = formatMonthLabel(currentMonth);
  const [isKpiPrivate, setIsKpiPrivate] = useState<boolean>(readStoredKpiPrivacy);
  const [editingExpense, setEditingExpense] = useState<VariableExpense | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<VariableExpense | null>(null);
  const [scheduleTarget, setScheduleTarget] = useState<Installment | null>(null);

  function handleToggleKpiPrivacy(): void {
    const next = !isKpiPrivate;
    setIsKpiPrivate(next);
    try {
      window.localStorage.setItem(KPI_PRIVACY_STORAGE_KEY, next ? "1" : "0");
    } catch {
      // Ignore storage errors (e.g. restricted private mode); in-memory state still toggles.
    }
  }

  const summaryQuery = useAnalyticsSummaryQuery(currentMonth);
  const budgetStatusQuery = useBudgetStatusQuery(currentMonth);
  const settingsQuery = useSettingsQuery();
  const categoriesQuery = useCategoriesQuery();
  const paymentMethodsQuery = usePaymentMethodsQuery({ enabled: editingExpense !== null });
  const expensesQuery = useExpensesQuery(currentMonth);
  const activeInstallmentsQuery = useInstallmentsQuery({
    year: currentMonth.year,
    month: currentMonth.month,
    includeAll: false,
  });
  const deleteExpenseMutation = useDeleteExpenseMutation();

  const categories = useMemo(() => categoriesQuery.data ?? [], [categoriesQuery.data]);
  const paymentMethods = useMemo(
    () => paymentMethodsQuery.data ?? [],
    [paymentMethodsQuery.data],
  );
  const expenses = useMemo(() => expensesQuery.data ?? [], [expensesQuery.data]);
  const activeInstallments = useMemo(
    () => activeInstallmentsQuery.data ?? [],
    [activeInstallmentsQuery.data],
  );
  const categoryNameById = useMemo(
    () => new Map(categories.map((category) => [category.id_categoria, category.nombre])),
    [categories],
  );

  const summary = summaryQuery.data;
  const dashboardFlow = useMemo(
    () => (summary ? resolveDashboardFlow(summary) : null),
    [summary],
  );
  const kpiUnavailable = summaryQuery.isLoading || summaryQuery.isError || !summary || !dashboardFlow;

  const incomeDisplay = summary
    ? buildConsolidatedCard(
        summary.ingresos_ars,
        summary.ingresos_usd,
        summary.cotizacion_usd,
        "Ingresos del mes",
        isKpiPrivate,
      )
    : null;
  const fixedExpenseDisplay =
    summary && dashboardFlow
      ? buildFixedPlusInstallmentsCard(summary, dashboardFlow, isKpiPrivate)
      : null;
  const variableExpenseHint = expensesQuery.isLoading
    ? "Cargando…"
    : expensesQuery.isError
      ? "Gastos variables del mes"
      : expenses.length === 1
        ? "1 movimiento en el mes"
        : `${expenses.length} movimientos en el mes`;

  const budgetRules: Readonly<BudgetRules> | null =
    settingsQuery.data ?? (settingsQuery.isError ? DEFAULT_BUDGET_RULES : null);
  const thresholds = dashboardFlow
    ? evaluateDashboardThresholds(dashboardFlow, budgetRules)
    : null;

  const surplusArsAmount = summary ? (summary.sobrante_ars_eq ?? summary.sobrante_ars) : null;
  const surplusHint = summary
    ? summary.sobrante_usd_eq !== null
      ? `≈ ${formatMaskedMoney(summary.sobrante_usd_eq, "USD", isKpiPrivate)} (${REFERENCE_DOLLAR_LABELS[summary.dolar_referencia]})`
      : parseAmountToCents(summary.sobrante_usd) !== 0n
        ? `USD nativo: ${formatMaskedMoney(summary.sobrante_usd, "USD", isKpiPrivate)}`
        : `Egresos totales: ${formatMaskedMoney(summary.total_egresos_ars, "ARS", isKpiPrivate)}`
    : "Calculando…";

  const recentExpenses = expenses.slice(0, RECENT_EXPENSES_LIMIT);
  const visibleInstallments = activeInstallments.slice(0, ACTIVE_INSTALLMENTS_LIMIT);
  const hiddenInstallmentsCount = Math.max(0, activeInstallments.length - visibleInstallments.length);

  const deleteDialogDescription = useMemo(() => {
    if (!deleteTarget) return "";
    const label =
      deleteTarget.concepto ??
      categoryNameById.get(deleteTarget.categoria_id) ??
      "Gasto variable";
    return `¿Seguro que querés eliminar "${label}" por ${formatMoney(deleteTarget.monto, "ARS")} del ${formatDisplayDate(deleteTarget.fecha)}? Esta acción no se puede deshacer.`;
  }, [deleteTarget, categoryNameById]);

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

        <div className="flex items-center gap-2">
          <Button
            type="button"
            variant="outline"
            size="icon"
            aria-pressed={isKpiPrivate}
            aria-label="Ocultar montos de KPIs y barras"
            title={
              isKpiPrivate
                ? "Mostrar montos de KPIs y barras"
                : "Ocultar montos de KPIs y barras"
            }
            onClick={handleToggleKpiPrivacy}
            className={cn(
              isKpiPrivate && "border-ring/40 bg-accent text-accent-foreground hover:bg-accent/80",
            )}
          >
            {isKpiPrivate ? (
              <EyeOff className="h-4 w-4" aria-hidden="true" />
            ) : (
              <Eye className="h-4 w-4" aria-hidden="true" />
            )}
          </Button>
          <Button variant="outline" asChild>
            <Link to="/analytics">
              <BarChart3 className="h-4 w-4" aria-hidden="true" />
              Ver análisis
            </Link>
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

      <div className="space-y-2.5 sm:space-y-3">
        <div className="grid grid-cols-2 gap-2.5 sm:gap-3 lg:grid-cols-4">
          <KpiCard
            label="Ingresos"
            value={kpiUnavailable || !incomeDisplay ? "—" : incomeDisplay.value}
            hint={summaryQuery.isError ? "Error al cargar" : (incomeDisplay?.hint ?? "Cargando…")}
            icon={TrendingUp}
            masked={!kpiUnavailable && Boolean(incomeDisplay) && isKpiPrivate}
            valueClassName={kpiUnavailable ? "text-muted-foreground" : "text-income"}
          />
          <KpiCard
            label="Gasto fijo"
            value={kpiUnavailable || !fixedExpenseDisplay ? "—" : fixedExpenseDisplay.value}
            hint={
              summaryQuery.isError ? "Error al cargar" : (fixedExpenseDisplay?.hint ?? "Cargando…")
            }
            icon={Repeat}
            masked={!kpiUnavailable && Boolean(fixedExpenseDisplay) && isKpiPrivate}
            badge={!kpiUnavailable ? (thresholds?.fixedBadge ?? undefined) : undefined}
            badgeTitle={!kpiUnavailable ? (thresholds?.fixedTitle ?? undefined) : undefined}
            badgeClassName={
              thresholds?.fixedExceeded ? "bg-expense/15 text-expense" : undefined
            }
            valueClassName={
              kpiUnavailable
                ? "text-muted-foreground"
                : thresholds?.fixedExceeded
                  ? "text-expense"
                  : undefined
            }
            className={
              !kpiUnavailable && thresholds?.fixedExceeded
                ? "border-expense/35 bg-expense/[0.04]"
                : undefined
            }
          />
          <KpiCard
            label="Gasto variable"
            value={
              kpiUnavailable
                ? "—"
                : formatMaskedMoney(summary.gastos_variables_ars, "ARS", isKpiPrivate)
            }
            hint={summaryQuery.isError ? "Error al cargar" : variableExpenseHint}
            icon={Receipt}
            masked={!kpiUnavailable && isKpiPrivate}
            badge={!kpiUnavailable ? (thresholds?.variableBadge ?? undefined) : undefined}
            badgeTitle={!kpiUnavailable ? (thresholds?.variableTitle ?? undefined) : undefined}
            badgeClassName={
              thresholds?.variableExceeded ? "bg-expense/15 text-expense" : undefined
            }
            valueClassName={
              kpiUnavailable
                ? "text-muted-foreground"
                : thresholds?.variableExceeded
                  ? "text-expense"
                  : undefined
            }
            className={
              !kpiUnavailable && thresholds?.variableExceeded
                ? "border-expense/35 bg-expense/[0.04]"
                : undefined
            }
          />
          <KpiCard
            label="Sobrante / Ahorro"
            value={
              kpiUnavailable || !surplusArsAmount
                ? "—"
                : formatMaskedMoney(surplusArsAmount, "ARS", isKpiPrivate)
            }
            hint={summaryQuery.isError ? "Datos incompletos" : surplusHint}
            icon={PiggyBank}
            masked={!kpiUnavailable && Boolean(surplusArsAmount) && isKpiPrivate}
            badge={!kpiUnavailable ? (thresholds?.savingsBadge ?? undefined) : undefined}
            badgeTitle={!kpiUnavailable ? (thresholds?.savingsTitle ?? undefined) : undefined}
            badgeClassName={
              thresholds?.savingsNegative
                ? "bg-expense/15 text-expense"
                : thresholds?.savingsMetGoal
                  ? "bg-income/15 text-income"
                  : undefined
            }
            valueClassName={
              kpiUnavailable
                ? "text-muted-foreground"
                : thresholds?.savingsNegative
                  ? "text-expense"
                  : thresholds?.savingsMetGoal
                    ? "text-income"
                    : undefined
            }
            className={
              !kpiUnavailable && thresholds?.savingsNegative
                ? "border-expense/35 bg-expense/[0.04]"
                : undefined
            }
          />
        </div>

        <IncomeVsExpensesCard
          flow={dashboardFlow}
          monthLabel={monthLabel}
          isLoading={summaryQuery.isLoading}
          isError={summaryQuery.isError}
          masked={isKpiPrivate}
        />
      </div>

      <BudgetProgressCard
        status={budgetStatusQuery.data}
        monthLabel={monthLabel}
        variant="dashboard"
        isLoading={budgetStatusQuery.isLoading}
        isError={budgetStatusQuery.isError}
      />

      <div className="grid gap-6 lg:grid-cols-12 lg:items-start">
        <div className="lg:col-span-6">
          <DashboardFeedCard
            title="Últimos gastos del mes"
            description="Tocá un gasto para editarlo o eliminarlo."
            linkTo="/movements"
            linkLabel="Ver todos"
            isLoading={expensesQuery.isLoading}
            loadingLabel="Cargando gastos…"
            isError={expensesQuery.isError}
            errorMessage="No se pudieron cargar los gastos del mes."
            isEmpty={recentExpenses.length === 0}
            emptyIcon={Receipt}
            emptyMessage={`Todavía no cargaste gastos variables en ${monthLabel}.`}
          >
            <ul className="divide-y divide-border">
              {recentExpenses.map((expense) => {
                const categoryName =
                  categoryNameById.get(expense.categoria_id) ?? `#${expense.categoria_id}`;
                return (
                  <li key={expense.id_gasto_variable}>
                    <button
                      type="button"
                      onClick={() => setEditingExpense(expense)}
                      className="group -mx-2 flex min-h-11 w-[calc(100%+1rem)] cursor-pointer items-center justify-between gap-3 rounded-lg px-2 py-2.5 text-left transition-colors hover:bg-secondary/60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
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
                      <div className="flex shrink-0 items-center gap-1.5">
                        <span className="text-sm font-semibold tabular-nums text-foreground">
                          {formatMoney(expense.monto, "ARS")}
                        </span>
                        <ChevronRight
                          className="h-4 w-4 text-muted-foreground/60 transition-transform group-hover:translate-x-0.5 group-hover:text-foreground"
                          aria-hidden="true"
                        />
                      </div>
                    </button>
                  </li>
                );
              })}
            </ul>
          </DashboardFeedCard>
        </div>

        <div className="lg:col-span-6">
          <DashboardFeedCard
            title="Cuotas activas del mes"
            description={
              activeInstallmentsQuery.data
                ? activeInstallments.length === 1
                  ? `1 compra en curso · Tocá para ver cronograma.`
                  : `${activeInstallments.length} compras en curso · Tocá para ver cronograma.`
                : `Compras en curso en ${monthLabel}.`
            }
            linkTo={getCardsTabPath("installments")}
            linkLabel="Ver todas"
            isLoading={activeInstallmentsQuery.isLoading}
            loadingLabel="Cargando cuotas…"
            isError={activeInstallmentsQuery.isError}
            errorMessage="No se pudieron cargar las cuotas activas del mes."
            isEmpty={visibleInstallments.length === 0}
            emptyIcon={CreditCard}
            emptyMessage={`No tenés cuotas activas en ${monthLabel}.`}
          >
            <>
              <ul className="divide-y divide-border">
                {visibleInstallments.map((installment) => {
                  const categoryName =
                    categoryNameById.get(installment.categoria_id) ??
                    `#${installment.categoria_id}`;
                  return (
                    <li key={installment.id_cuota}>
                      <button
                        type="button"
                        onClick={() => setScheduleTarget(installment)}
                        className="group -mx-2 flex min-h-11 w-[calc(100%+1rem)] cursor-pointer items-center justify-between gap-3 rounded-lg px-2 py-2.5 text-left transition-colors hover:bg-secondary/60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                      >
                        <div className="min-w-0 space-y-0.5">
                          <div className="flex items-center gap-2">
                            <span className="inline-flex shrink-0 rounded-md bg-secondary px-2 py-0.5 text-xs font-medium text-secondary-foreground">
                              {categoryName}
                            </span>
                            {installment.cuota_actual !== null && (
                              <span className="text-xs tabular-nums text-muted-foreground">
                                Cuota {installment.cuota_actual}/{installment.cant_cuotas}
                              </span>
                            )}
                          </div>
                          <p className="truncate text-sm text-foreground">{installment.concepto}</p>
                        </div>
                        <div className="flex shrink-0 items-center gap-1.5">
                          <span
                            className={cn(
                              "text-sm font-semibold tabular-nums",
                              installment.moneda === "USD" ? "text-primary" : "text-foreground",
                            )}
                          >
                            {installment.monto_cuota_actual !== null
                              ? formatMoney(installment.monto_cuota_actual, installment.moneda)
                              : "—"}
                          </span>
                          <ChevronRight
                            className="h-4 w-4 text-muted-foreground/60 transition-transform group-hover:translate-x-0.5 group-hover:text-foreground"
                            aria-hidden="true"
                          />
                        </div>
                      </button>
                    </li>
                  );
                })}
              </ul>
              {hiddenInstallmentsCount > 0 && (
                <div className="mt-3 border-t border-border pt-2.5 text-center">
                  <Link
                    to={getCardsTabPath("installments")}
                    className="text-xs font-medium text-muted-foreground transition-colors hover:text-foreground"
                  >
                    +{hiddenInstallmentsCount}{" "}
                    {hiddenInstallmentsCount === 1 ? "compra más" : "compras más"} en Tarjetas y fijos
                  </Link>
                </div>
              )}
            </>
          </DashboardFeedCard>
        </div>
      </div>

      {editingExpense !== null && (
        <Suspense fallback={null}>
          <ExpenseFormDialog
            open
            onOpenChange={(open) => {
              if (!open) setEditingExpense(null);
            }}
            expense={editingExpense}
            categories={categories}
            isLoadingCategories={categoriesQuery.isLoading}
            paymentMethods={paymentMethods}
            isLoadingPaymentMethods={paymentMethodsQuery.isLoading}
            onDelete={(expense) => {
              setEditingExpense(null);
              setDeleteTarget(expense);
            }}
          />
        </Suspense>
      )}

      {scheduleTarget !== null && (
        <Suspense fallback={null}>
          <InstallmentScheduleDialog
            open
            onOpenChange={(open) => {
              if (!open) setScheduleTarget(null);
            }}
            installment={scheduleTarget}
            referenceMonth={currentMonth}
            categoryName={
              categoryNameById.get(scheduleTarget.categoria_id) ??
              `#${scheduleTarget.categoria_id}`
            }
          />
        </Suspense>
      )}

      {deleteTarget !== null && (
        <Suspense fallback={null}>
          <ConfirmDeleteDialog
            open
            onOpenChange={(open) => {
              if (!open) setDeleteTarget(null);
            }}
            title="Eliminar gasto variable"
            description={deleteDialogDescription}
            onConfirm={async () => {
              await deleteExpenseMutation.mutateAsync(deleteTarget.id_gasto_variable);
            }}
          />
        </Suspense>
      )}
    </section>
  );
}
