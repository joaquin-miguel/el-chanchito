import { useMemo, useState } from "react";
import {
  AlertCircle,
  CircleDashed,
  CreditCard,
  Filter,
  Loader2,
  Plus,
  Repeat,
  X,
} from "lucide-react";

import {
  formatPaymentMethodLabel,
  formatStatementAmount,
  formatStatementCents,
  type PaymentMethod,
  type PaymentMethodsSummary,
  type PaymentMethodSummaryItem,
  type UnassignedPaymentSummary,
} from "@/features/payment-methods/api";
import { InactivePaymentMethodsSection } from "@/features/payment-methods/InactivePaymentMethodsSection";
import { PaymentMethodFormDialog } from "@/features/payment-methods/PaymentMethodFormDialog";
import { PaymentMethodsProjectionCard } from "@/features/payment-methods/PaymentMethodsProjectionCard";
import {
  PaymentMethodSummaryCard,
  UnassignedSummaryCard,
} from "@/features/payment-methods/PaymentMethodSummaryCard";
import {
  usePaymentMethodsProjectionQuery,
  usePaymentMethodsQuery,
  usePaymentMethodsSummaryQuery,
} from "@/features/payment-methods/queries";
import { KpiCard } from "@/shared/components/KpiCard";
import { Button } from "@/shared/components/ui/button";
import { Card, CardContent } from "@/shared/components/ui/card";
import {
  formatMonthLabel,
  formatYearMonthStartIso,
  type YearMonth,
} from "@/shared/lib/dates";
import {
  convertUsdCentsToArsCents,
  formatPercentageDisplay,
  formatRate,
  parseAmountToCents,
  REFERENCE_DOLLAR_LABELS,
} from "@/shared/lib/money";

export type ProjectionScope =
  | { kind: "all" }
  | { kind: "method"; id: number; fallbackLabel: string }
  | { kind: "unassigned" };

function hasUnassignedActivity(unassigned: UnassignedPaymentSummary): boolean {
  return (
    unassigned.cantidad_variables + unassigned.cantidad_fijos + unassigned.cantidad_cuotas > 0 ||
    parseAmountToCents(unassigned.total_ars) > 0n ||
    parseAmountToCents(unassigned.total_usd) > 0n
  );
}

function buildSummaryKpis(summary: PaymentMethodsSummary | undefined) {
  if (!summary) return null;

  let vars = 0;
  let fixed = 0;
  let inst = 0;
  let committedArsCents = 0n;
  let committedUsdCents = 0n;

  for (const bucket of [...summary.items, summary.sin_asignar]) {
    vars += bucket.cantidad_variables;
    fixed += bucket.cantidad_fijos;
    inst += bucket.cantidad_cuotas;
    committedArsCents +=
      parseAmountToCents(bucket.gastos_fijos_ars) + parseAmountToCents(bucket.cuotas_ars);
    committedUsdCents +=
      parseAmountToCents(bucket.gastos_fijos_usd) + parseAmountToCents(bucket.cuotas_usd);
  }

  const totalAmount = formatStatementAmount(
    summary.total_ars,
    summary.total_usd,
    summary.total_ars_eq,
  );
  const committedUsdEq = convertUsdCentsToArsCents(committedUsdCents, summary.cotizacion_usd);
  const committedAmount = formatStatementCents(
    committedArsCents,
    committedUsdCents,
    committedUsdEq !== null ? committedArsCents + committedUsdEq : null,
  );
  const unassignedActive = hasUnassignedActivity(summary.sin_asignar);
  const unassignedCount =
    summary.sin_asignar.cantidad_variables +
    summary.sin_asignar.cantidad_fijos +
    summary.sin_asignar.cantidad_cuotas;
  const unassignedAmount = formatStatementAmount(
    summary.sin_asignar.total_ars,
    summary.sin_asignar.total_usd,
    summary.sin_asignar.total_ars_eq,
  );

  return {
    totalValue: totalAmount.primary,
    totalHint: totalAmount.secondary ?? `${vars} var. · ${fixed} fijos · ${inst} cuotas`,
    totalIsUsdOnly: totalAmount.isUsdOnly,
    committedValue: committedAmount.primary,
    committedHint: committedAmount.secondary ?? `${fixed} fijos · ${inst} cuotas activas`,
    committedIsUsdOnly: committedAmount.isUsdOnly,
    unassignedActive,
    unassignedValue: unassignedActive ? unassignedAmount.primary : "$ 0,00",
    unassignedHint: unassignedActive
      ? (unassignedAmount.secondary ??
        `${unassignedCount} ${unassignedCount === 1 ? "gasto" : "gastos"} sin etiquetar`)
      : "Todos los gastos tienen medio asignado",
    unassignedBadge:
      unassignedActive && summary.sin_asignar.porcentaje !== null
        ? formatPercentageDisplay(summary.sin_asignar.porcentaje)
        : undefined,
  };
}

export interface PaymentMethodsPanelProps {
  selectedMonth: YearMonth;
  projectionStartMonth: YearMonth;
  projectionMonths: number;
  selectedScope: ProjectionScope;
  onSelectMonthFromProjection: (month: YearMonth) => void;
  onChangeProjectionMonths: (months: number) => void;
  onChangeScope: (scope: ProjectionScope) => void;
  createDialogOpen: boolean;
  onCreateDialogOpenChange: (open: boolean) => void;
}

export function PaymentMethodsPanel({
  selectedMonth,
  projectionStartMonth,
  projectionMonths,
  selectedScope,
  onSelectMonthFromProjection,
  onChangeProjectionMonths,
  onChangeScope,
  createDialogOpen,
  onCreateDialogOpenChange,
}: PaymentMethodsPanelProps) {
  const [editingMethod, setEditingMethod] = useState<PaymentMethod | null>(null);

  const summaryQuery = usePaymentMethodsSummaryQuery(selectedMonth);
  const methodsCatalogQuery = usePaymentMethodsQuery();
  const projectionQuery = usePaymentMethodsProjectionQuery({
    year: projectionStartMonth.year,
    month: projectionStartMonth.month,
    months: projectionMonths,
    medioPagoId: selectedScope.kind === "method" ? selectedScope.id : undefined,
    sinMedioPago: selectedScope.kind === "unassigned" ? true : undefined,
  });

  const summary = summaryQuery.data;
  const inactiveMethods = useMemo(
    () => (methodsCatalogQuery.data ?? []).filter((method) => !method.activo),
    [methodsCatalogQuery.data],
  );
  const monthLabel = formatMonthLabel(selectedMonth);
  const selectedMonthIso = formatYearMonthStartIso(selectedMonth);
  const rateLabel = summary ? REFERENCE_DOLLAR_LABELS[summary.dolar_referencia] : "MEP";
  const kpis = useMemo(() => buildSummaryKpis(summary), [summary]);
  const showUnassignedCard = summary ? hasUnassignedActivity(summary.sin_asignar) : false;
  const formDialogOpen = createDialogOpen || editingMethod !== null;

  const activeFilterLabel = useMemo(() => {
    if (selectedScope.kind === "all") return null;
    if (selectedScope.kind === "unassigned") return "Sin medio asignado";
    const live = summary?.items.find((item) => item.id_medio_pago === selectedScope.id);
    return live ? formatPaymentMethodLabel(live) : selectedScope.fallbackLabel;
  }, [selectedScope, summary]);

  function handleToggleMethod(item: PaymentMethodSummaryItem): void {
    onChangeScope(
      selectedScope.kind === "method" && selectedScope.id === item.id_medio_pago
        ? { kind: "all" }
        : {
            kind: "method",
            id: item.id_medio_pago,
            fallbackLabel: formatPaymentMethodLabel(item),
          },
    );
  }

  function handleToggleUnassigned(): void {
    onChangeScope(selectedScope.kind === "unassigned" ? { kind: "all" } : { kind: "unassigned" });
  }

  function openEditDialog(method: PaymentMethod): void {
    onCreateDialogOpenChange(false);
    setEditingMethod({
      id_medio_pago: method.id_medio_pago,
      nombre: method.nombre,
      tipo: method.tipo,
      ultimos_digitos: method.ultimos_digitos,
      dia_cierre: method.dia_cierre,
      dia_vencimiento: method.dia_vencimiento,
      activo: method.activo,
    });
  }

  function handleFormOpenChange(open: boolean): void {
    if (!open) {
      onCreateDialogOpenChange(false);
      setEditingMethod(null);
    }
  }

  return (
    <div className="space-y-6">
      {summaryQuery.isError && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-md border border-destructive/30 bg-destructive/10 px-3 py-2.5 text-sm text-destructive"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>No se pudo cargar el resumen por medio de pago de {monthLabel}.</span>
        </div>
      )}

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <KpiCard
          label={`Egresos de ${monthLabel}`}
          value={summaryQuery.isError || !kpis ? "—" : kpis.totalValue}
          hint={summaryQuery.isError ? "Error al cargar" : (kpis?.totalHint ?? "Cargando…")}
          icon={CreditCard}
          valueClassName={
            summaryQuery.isError || !kpis
              ? "text-muted-foreground"
              : kpis.totalIsUsdOnly
                ? "text-primary"
                : undefined
          }
        />
        <KpiCard
          label="Fijos + cuotas del mes"
          value={summaryQuery.isError || !kpis ? "—" : kpis.committedValue}
          hint={summaryQuery.isError ? "Error al cargar" : (kpis?.committedHint ?? "Cargando…")}
          icon={Repeat}
          valueClassName={
            summaryQuery.isError || !kpis
              ? "text-muted-foreground"
              : kpis.committedIsUsdOnly
                ? "text-primary"
                : undefined
          }
        />
        <KpiCard
          label="Sin medio asignado"
          value={summaryQuery.isError || !kpis ? "—" : kpis.unassignedValue}
          hint={summaryQuery.isError ? "Error al cargar" : (kpis?.unassignedHint ?? "Cargando…")}
          icon={CircleDashed}
          badge={kpis?.unassignedBadge}
          valueClassName={
            summaryQuery.isError || !kpis
              ? "text-muted-foreground"
              : kpis.unassignedActive
                ? "text-warning"
                : "text-income"
          }
        />
      </div>

      {activeFilterLabel && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-ring/30 bg-accent/50 px-3 py-2 text-sm text-accent-foreground">
          <span className="inline-flex items-center gap-2 font-medium">
            <Filter className="h-4 w-4 shrink-0" aria-hidden="true" />
            Proyección filtrada por: <strong>{activeFilterLabel}</strong>
          </span>
          <button
            type="button"
            onClick={() => onChangeScope({ kind: "all" })}
            className="inline-flex cursor-pointer items-center gap-1 rounded-md border border-ring/30 bg-card px-2.5 py-1 text-xs font-medium text-foreground transition-colors hover:bg-secondary"
          >
            Quitar filtro
            <X className="h-3.5 w-3.5" aria-hidden="true" />
          </button>
        </div>
      )}

      <div className="space-y-2.5">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <div className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
            <h2 className="text-sm font-semibold text-foreground">Resúmenes por medio de pago</h2>
            {summary && (
              <span className="text-xs text-muted-foreground">
                {summary.cotizacion_usd
                  ? `· ${rateLabel} ${formatRate(summary.cotizacion_usd)}`
                  : "· Sin cotización USD registrada"}
              </span>
            )}
          </div>
          {summary && (summary.items.length > 0 || showUnassignedCard) && (
            <p className="text-xs text-muted-foreground">
              Hacé clic en una tarjeta para filtrar la proyección futura.
            </p>
          )}
        </div>

        {summaryQuery.isLoading ? (
          <Card>
            <CardContent className="flex items-center justify-center gap-2 py-12 text-sm text-muted-foreground">
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              <span>Calculando resúmenes de {monthLabel}…</span>
            </CardContent>
          </Card>
        ) : summary ? (
          <div className="space-y-4">
            {summary.items.length === 0 && (
              <Card>
                <CardContent className="flex flex-col items-center justify-center gap-3 py-10 text-center">
                  <CreditCard
                    className="h-8 w-8 text-muted-foreground opacity-50"
                    aria-hidden="true"
                  />
                  <div className="space-y-1">
                    <p className="text-sm font-medium text-foreground">
                      No hay medios de pago activos en este mes
                    </p>
                    <p className="max-w-md text-xs text-muted-foreground">
                      {inactiveMethods.length > 0
                        ? "Agregá una tarjeta, cuenta o efectivo nuevo, o reactivá un medio desactivado más abajo para seguir tus resúmenes y vencimientos."
                        : "Agregá tus tarjetas de crédito, débito, cuentas o efectivo para seguir tus resúmenes y vencimientos."}
                    </p>
                  </div>
                  <Button
                    type="button"
                    size="sm"
                    onClick={() => onCreateDialogOpenChange(true)}
                  >
                    <Plus className="h-4 w-4" aria-hidden="true" />
                    Nuevo medio de pago
                  </Button>
                </CardContent>
              </Card>
            )}

            {(summary.items.length > 0 || showUnassignedCard) && (
              <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
                {summary.items.map((item) => (
                  <PaymentMethodSummaryCard
                    key={item.id_medio_pago}
                    item={item}
                    isSelected={
                      selectedScope.kind === "method" && selectedScope.id === item.id_medio_pago
                    }
                    hasActiveSelection={selectedScope.kind !== "all"}
                    onToggleSelect={() => handleToggleMethod(item)}
                    onEdit={() => openEditDialog(item)}
                  />
                ))}
                {showUnassignedCard && (
                  <UnassignedSummaryCard
                    summary={summary.sin_asignar}
                    isSelected={selectedScope.kind === "unassigned"}
                    hasActiveSelection={selectedScope.kind !== "all"}
                    onToggleSelect={handleToggleUnassigned}
                  />
                )}
              </div>
            )}
          </div>
        ) : null}

        <InactivePaymentMethodsSection
          inactiveMethods={inactiveMethods}
          isCatalogError={methodsCatalogQuery.isError}
          onEdit={openEditDialog}
        />
      </div>

      <PaymentMethodsProjectionCard
        projection={projectionQuery.data}
        months={projectionMonths}
        selectedMonthIso={selectedMonthIso}
        filterLabel={activeFilterLabel}
        isSingleScopeFiltered={selectedScope.kind !== "all"}
        isLoading={projectionQuery.isLoading}
        isError={projectionQuery.isError}
        onChangeMonths={onChangeProjectionMonths}
        onSelectMonth={onSelectMonthFromProjection}
      />

      <PaymentMethodFormDialog
        open={formDialogOpen}
        onOpenChange={handleFormOpenChange}
        paymentMethod={editingMethod}
      />
    </div>
  );
}
