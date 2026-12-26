import { useMemo, useState } from "react";
import {
  AlertCircle,
  ArrowRight,
  CalendarClock,
  CreditCard,
  Filter,
  Loader2,
  Plus,
  Repeat,
  X,
} from "lucide-react";

import {
  computeExactSharePercentage,
  filterProjectionToCreditCards,
  formatPaymentMethodLabel,
  formatStatementCents,
  hasProjectionCommitments,
  partitionPaymentMethodsByCredit,
  type PaymentMethod,
  type PaymentMethodsSummary,
  type PaymentMethodSummaryItem,
  type UnassignedPaymentSummary,
} from "@/features/payment-methods/api";
import { InactivePaymentMethodsSection } from "@/features/payment-methods/InactivePaymentMethodsSection";
import { OtherPaymentMethodsSection } from "@/features/payment-methods/OtherPaymentMethodsSection";
import { PaymentMethodFormDialog } from "@/features/payment-methods/PaymentMethodFormDialog";
import {
  PaymentMethodsProjectionCard,
  type ProjectionFilterMode,
} from "@/features/payment-methods/PaymentMethodsProjectionCard";
import { PaymentMethodSummaryCard } from "@/features/payment-methods/PaymentMethodSummaryCard";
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

export type { ProjectionFilterMode };

function hasUnassignedActivity(unassigned: UnassignedPaymentSummary): boolean {
  return (
    unassigned.cantidad_variables + unassigned.cantidad_fijos + unassigned.cantidad_cuotas > 0 ||
    parseAmountToCents(unassigned.total_ars) > 0n ||
    parseAmountToCents(unassigned.total_usd) > 0n
  );
}

function buildCreditKpis(
  summary: PaymentMethodsSummary | undefined,
  creditItems: readonly PaymentMethodSummaryItem[],
) {
  if (!summary) return null;

  let totalArsCents = 0n;
  let totalUsdCents = 0n;
  let totalArsEqCents = 0n;
  let allCreditValued = true;
  let fixedArsCents = 0n;
  let fixedUsdCents = 0n;
  let instArsCents = 0n;
  let instUsdCents = 0n;
  let onePaymentArsCents = 0n;
  let fixedCount = 0;
  let instCount = 0;
  let onePaymentCount = 0;

  for (const item of creditItems) {
    totalArsCents += parseAmountToCents(item.total_ars);
    totalUsdCents += parseAmountToCents(item.total_usd);
    if (item.total_ars_eq === null) {
      allCreditValued = false;
    } else {
      totalArsEqCents += parseAmountToCents(item.total_ars_eq);
    }

    fixedArsCents += parseAmountToCents(item.gastos_fijos_ars);
    fixedUsdCents += parseAmountToCents(item.gastos_fijos_usd);
    instArsCents += parseAmountToCents(item.cuotas_ars);
    instUsdCents += parseAmountToCents(item.cuotas_usd);
    onePaymentArsCents += parseAmountToCents(item.gastos_variables_ars);
    fixedCount += item.cantidad_fijos;
    instCount += item.cantidad_cuotas;
    onePaymentCount += item.cantidad_variables;
  }

  const resolvedTotalArsEq = allCreditValued ? totalArsEqCents : null;
  const totalAmount = formatStatementCents(totalArsCents, totalUsdCents, resolvedTotalArsEq);

  const sharePct = computeExactSharePercentage(
    resolvedTotalArsEq,
    totalUsdCents,
    parseAmountToCents(summary.total_ars),
    parseAmountToCents(summary.total_usd),
    summary.total_ars_eq !== null ? parseAmountToCents(summary.total_ars_eq) : null,
  );

  const instUsdEq = convertUsdCentsToArsCents(instUsdCents, summary.cotizacion_usd);
  const rawInstEqCents = instUsdEq !== null ? instArsCents + instUsdEq : null;
  const fixedUsdEq = convertUsdCentsToArsCents(fixedUsdCents, summary.cotizacion_usd);
  const rawFixedEqCents = fixedUsdEq !== null ? fixedArsCents + fixedUsdEq : null;

  // Keep `Cuotas + Fijos (+ 1 pago)` closing to the exact cent of `Total en tarjetas` under 4-decimal FX.
  const hasInst = instArsCents > 0n || instUsdCents > 0n;
  const hasFixed = fixedArsCents > 0n || fixedUsdCents > 0n;
  let instEqCents = rawInstEqCents;
  let fixedEqCents = rawFixedEqCents;
  if (resolvedTotalArsEq !== null && rawInstEqCents !== null && rawFixedEqCents !== null) {
    const committedTotalEq = resolvedTotalArsEq - onePaymentArsCents;
    if (!hasFixed && !hasInst) {
      instEqCents = 0n;
      fixedEqCents = 0n;
    } else if (!hasFixed) {
      instEqCents = committedTotalEq;
      fixedEqCents = 0n;
    } else if (!hasInst) {
      instEqCents = 0n;
      fixedEqCents = committedTotalEq;
    } else {
      instEqCents = rawInstEqCents > committedTotalEq ? committedTotalEq : rawInstEqCents;
      fixedEqCents = committedTotalEq - instEqCents;
    }
  }

  const instAmount = formatStatementCents(instArsCents, instUsdCents, instEqCents);
  const fixedAmount = formatStatementCents(fixedArsCents, fixedUsdCents, fixedEqCents);

  const totalCountParts: string[] = [];
  if (fixedCount > 0) totalCountParts.push(`${fixedCount} ${fixedCount === 1 ? "fijo" : "fijos"}`);
  if (instCount > 0) totalCountParts.push(`${instCount} ${instCount === 1 ? "cuota" : "cuotas"}`);
  if (onePaymentCount > 0) totalCountParts.push(`${onePaymentCount} en 1 pago`);

  const unassignedInstCount = summary.sin_asignar.cantidad_cuotas;
  const unassignedInstArsCents = parseAmountToCents(summary.sin_asignar.cuotas_ars);
  const unassignedInstUsdCents = parseAmountToCents(summary.sin_asignar.cuotas_usd);
  const unassignedInstUsdEq = convertUsdCentsToArsCents(
    unassignedInstUsdCents,
    summary.cotizacion_usd,
  );
  const unassignedInstAmount =
    unassignedInstCount > 0
      ? formatStatementCents(
          unassignedInstArsCents,
          unassignedInstUsdCents,
          unassignedInstUsdEq !== null ? unassignedInstArsCents + unassignedInstUsdEq : null,
        )
      : null;

  return {
    totalValue: totalAmount.primary,
    totalHint:
      totalAmount.secondary ??
      (totalCountParts.length > 0 ? totalCountParts.join(" · ") : "Sin consumos en tarjetas"),
    totalIsUsdOnly: totalAmount.isUsdOnly,
    totalShareBadge: sharePct !== null ? formatPercentageDisplay(sharePct) : undefined,
    instValue: instAmount.primary,
    instHint:
      instAmount.secondary ??
      (instCount > 0
        ? `${instCount} ${instCount === 1 ? "compra activa" : "compras activas"}`
        : "Sin cuotas activas"),
    instIsUsdOnly: instAmount.isUsdOnly,
    fixedValue: fixedAmount.primary,
    fixedHint:
      fixedAmount.secondary ??
      (fixedCount > 0
        ? `${fixedCount} ${fixedCount === 1 ? "fijo vigente" : "fijos vigentes"}`
        : "Sin fijos en tarjetas"),
    fixedIsUsdOnly: fixedAmount.isUsdOnly,
    unassignedInstCount,
    unassignedInstLabel: unassignedInstAmount
      ? unassignedInstAmount.secondary
        ? `${unassignedInstAmount.primary} (${unassignedInstAmount.secondary})`
        : unassignedInstAmount.primary
      : null,
  };
}

export interface PaymentMethodsPanelProps {
  selectedMonth: YearMonth;
  projectionStartMonth: YearMonth;
  projectionMonths: number;
  projectionScopeMode: ProjectionFilterMode;
  selectedScope: ProjectionScope;
  onSelectMonthFromProjection: (month: YearMonth) => void;
  onChangeProjectionMonths: (months: number) => void;
  onChangeProjectionScopeMode: (mode: ProjectionFilterMode) => void;
  onChangeScope: (scope: ProjectionScope) => void;
  onInspectUnassignedInstallments?: () => void;
  createDialogOpen: boolean;
  onCreateDialogOpenChange: (open: boolean) => void;
}

export function PaymentMethodsPanel({
  selectedMonth,
  projectionStartMonth,
  projectionMonths,
  projectionScopeMode,
  selectedScope,
  onSelectMonthFromProjection,
  onChangeProjectionMonths,
  onChangeProjectionScopeMode,
  onChangeScope,
  onInspectUnassignedInstallments,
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
  const { credit: creditItems, other: otherItems } = useMemo(
    () => partitionPaymentMethodsByCredit(summary?.items ?? []),
    [summary],
  );
  const inactiveMethods = useMemo(
    () => (methodsCatalogQuery.data ?? []).filter((method) => !method.activo),
    [methodsCatalogQuery.data],
  );
  const hasInactiveCreditCards = useMemo(
    () => inactiveMethods.some((method) => method.tipo === "credito"),
    [inactiveMethods],
  );
  const monthLabel = formatMonthLabel(selectedMonth);
  const selectedMonthIso = formatYearMonthStartIso(selectedMonth);
  const rateLabel = summary ? REFERENCE_DOLLAR_LABELS[summary.dolar_referencia] : "MEP";
  const kpis = useMemo(() => buildCreditKpis(summary, creditItems), [summary, creditItems]);
  const unassignedForOtherSection =
    summary && hasUnassignedActivity(summary.sin_asignar) ? summary.sin_asignar : null;
  const formDialogOpen = createDialogOpen || editingMethod !== null;

  const isSingleScopeFiltered = selectedScope.kind !== "all";
  const displayedProjection = useMemo(() => {
    const raw = projectionQuery.data;
    if (!raw || isSingleScopeFiltered || projectionScopeMode === "all") {
      return raw;
    }
    return filterProjectionToCreditCards(raw);
  }, [projectionQuery.data, isSingleScopeFiltered, projectionScopeMode]);

  const hasCommitmentsInAll = useMemo(
    () => !isSingleScopeFiltered && hasProjectionCommitments(projectionQuery.data),
    [isSingleScopeFiltered, projectionQuery.data],
  );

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
          <span>No se pudo cargar el resumen de tarjetas de {monthLabel}.</span>
        </div>
      )}

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <KpiCard
          label={`Total en tarjetas (${monthLabel})`}
          value={summaryQuery.isError || !kpis ? "—" : kpis.totalValue}
          hint={summaryQuery.isError ? "Error al cargar" : (kpis?.totalHint ?? "Cargando…")}
          icon={CreditCard}
          badge={kpis?.totalShareBadge}
          badgeTitle="Participación de tus tarjetas de crédito en el total de egresos del mes"
          valueClassName={
            summaryQuery.isError || !kpis
              ? "text-muted-foreground"
              : kpis.totalIsUsdOnly
                ? "text-primary"
                : undefined
          }
        />
        <KpiCard
          label="Cuotas en tarjetas"
          value={summaryQuery.isError || !kpis ? "—" : kpis.instValue}
          hint={summaryQuery.isError ? "Error al cargar" : (kpis?.instHint ?? "Cargando…")}
          icon={CalendarClock}
          valueClassName={
            summaryQuery.isError || !kpis
              ? "text-muted-foreground"
              : kpis.instIsUsdOnly
                ? "text-primary"
                : undefined
          }
        />
        <KpiCard
          label="Fijos en tarjetas"
          value={summaryQuery.isError || !kpis ? "—" : kpis.fixedValue}
          hint={summaryQuery.isError ? "Error al cargar" : (kpis?.fixedHint ?? "Cargando…")}
          icon={Repeat}
          valueClassName={
            summaryQuery.isError || !kpis
              ? "text-muted-foreground"
              : kpis.fixedIsUsdOnly
                ? "text-primary"
                : undefined
          }
        />
      </div>

      {kpis && kpis.unassignedInstCount > 0 && kpis.unassignedInstLabel && (
        <div
          role="status"
          className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-warning/35 bg-warning/10 px-3.5 py-2.5 text-xs text-foreground"
        >
          <span className="inline-flex items-center gap-2">
            <AlertCircle className="h-4 w-4 shrink-0 text-warning" aria-hidden="true" />
            <span>
              Tenés{" "}
              <strong>
                {kpis.unassignedInstCount}{" "}
                {kpis.unassignedInstCount === 1 ? "compra en cuotas" : "compras en cuotas"}
              </strong>{" "}
              sin tarjeta asignada (<span className="tabular-nums">{kpis.unassignedInstLabel}</span>
              ).
            </span>
          </span>
          {onInspectUnassignedInstallments && (
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={onInspectUnassignedInstallments}
              className="h-8 px-2.5 text-xs text-foreground hover:bg-warning/15"
            >
              Ver en Cuotas
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </Button>
          )}
        </div>
      )}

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

      <div className="space-y-3">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <div className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
            <h2 className="text-sm font-semibold text-foreground">Tarjetas de crédito</h2>
            {summary && (
              <span className="text-xs text-muted-foreground">
                {summary.cotizacion_usd
                  ? `· ${rateLabel} ${formatRate(summary.cotizacion_usd)}`
                  : "· Sin cotización USD registrada"}
              </span>
            )}
          </div>
          {summary && creditItems.length > 0 && (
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
          creditItems.length === 0 ? (
            <Card>
              <CardContent className="flex flex-col items-center justify-center gap-3 py-10 text-center">
                <CreditCard
                  className="h-8 w-8 text-muted-foreground opacity-50"
                  aria-hidden="true"
                />
                <div className="space-y-1">
                  <p className="text-sm font-medium text-foreground">
                    No hay tarjetas de crédito activas en este mes
                  </p>
                  <p className="max-w-md text-xs text-muted-foreground">
                    {hasInactiveCreditCards
                      ? "Agregá una tarjeta de crédito nueva o reactivá una desactivada más abajo para seguir tus resúmenes y cuotas."
                      : "Agregá tus tarjetas de crédito para seguir cuánto viene en cada resumen y proyectar tus vencimientos."}
                  </p>
                </div>
                <Button type="button" size="sm" onClick={() => onCreateDialogOpenChange(true)}>
                  <Plus className="h-4 w-4" aria-hidden="true" />
                  Nueva tarjeta de crédito
                </Button>
              </CardContent>
            </Card>
          ) : (
            <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
              {creditItems.map((item) => (
                <PaymentMethodSummaryCard
                  key={item.id_medio_pago}
                  item={item}
                  isSelected={
                    selectedScope.kind === "method" && selectedScope.id === item.id_medio_pago
                  }
                  hasActiveSelection={isSingleScopeFiltered}
                  onToggleSelect={() => handleToggleMethod(item)}
                  onEdit={() => openEditDialog(item)}
                />
              ))}
            </div>
          )
        ) : null}

        <div className="space-y-2">
          {summary && (
            <OtherPaymentMethodsSection
              items={otherItems}
              unassigned={unassignedForOtherSection}
              monthLabel={monthLabel}
              onEdit={openEditDialog}
            />
          )}

          <InactivePaymentMethodsSection
            inactiveMethods={inactiveMethods}
            isCatalogError={methodsCatalogQuery.isError}
            onEdit={openEditDialog}
          />
        </div>
      </div>

      <PaymentMethodsProjectionCard
        projection={displayedProjection}
        months={projectionMonths}
        selectedMonthIso={selectedMonthIso}
        filterLabel={activeFilterLabel}
        isSingleScopeFiltered={isSingleScopeFiltered}
        scopeMode={projectionScopeMode}
        hasCommitmentsInAll={hasCommitmentsInAll}
        isLoading={projectionQuery.isLoading}
        isError={projectionQuery.isError}
        onChangeMonths={onChangeProjectionMonths}
        onChangeScopeMode={onChangeProjectionScopeMode}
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
