import { useMemo } from "react";
import { CalendarRange, Loader2 } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import type {
  PaymentMethodProjectionBreakdown,
  PaymentMethodProjectionMonth,
  PaymentMethodsProjection,
} from "@/features/payment-methods/api";
import { SegmentedToggle } from "@/shared/components/SegmentedToggle";
import { Button } from "@/shared/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/shared/components/ui/card";
import {
  formatIsoMonthLabel,
  formatShortIsoMonthLabel,
  parseIsoYearMonth,
  type YearMonth,
} from "@/shared/lib/dates";
import {
  convertUsdCentsToArsCents,
  formatCents,
  formatCompactMoneyTick,
  formatMoney,
  formatRate,
  parseAmountToCents,
  REFERENCE_DOLLAR_LABELS,
} from "@/shared/lib/money";
import { cn } from "@/shared/lib/utils";

export type ProjectionFilterMode = "credit" | "all";

const SCOPE_MODE_OPTIONS = [
  { value: "credit" as const, label: "Solo tarjetas" },
  { value: "all" as const, label: "Todos" },
] as const;

const HORIZON_OPTIONS = [
  { value: 6, label: "6m" },
  { value: 12, label: "12m" },
] as const;
const MAX_TOOLTIP_METHODS = 4;

interface PaymentMethodsProjectionCardProps {
  projection: PaymentMethodsProjection | undefined;
  months: number;
  selectedMonthIso: string;
  filterLabel: string | null;
  isSingleScopeFiltered: boolean;
  scopeMode: ProjectionFilterMode;
  hasCommitmentsInAll: boolean;
  isLoading: boolean;
  isError: boolean;
  onChangeMonths: (months: number) => void;
  onChangeScopeMode: (mode: ProjectionFilterMode) => void;
  onSelectMonth: (month: YearMonth) => void;
}

interface ProjectionDatum {
  mes: string;
  shortLabel: string;
  hasUnvaluedUsd: boolean;
  fijos: number;
  cuotas: number;
  raw: PaymentMethodProjectionMonth;
}

function buildProjectionDatum(point: PaymentMethodProjectionMonth): ProjectionDatum {
  const fixedArsCents = parseAmountToCents(point.gastos_fijos_ars);
  const instArsCents = parseAmountToCents(point.cuotas_ars);
  const hasUnvaluedUsd = parseAmountToCents(point.total_usd) > 0n && point.total_ars_eq === null;

  let fixedEqCents = fixedArsCents;
  let installmentsEqCents = instArsCents;

  if (point.total_ars_eq !== null) {
    // Keep stacked segments summing strictly to backend `total_ars_eq` with zero rounding drift.
    const totalEqCents = parseAmountToCents(point.total_ars_eq);
    const fixedUsdEq =
      convertUsdCentsToArsCents(parseAmountToCents(point.gastos_fijos_usd), point.cotizacion_usd) ??
      0n;
    const rawFixedEq = fixedArsCents + fixedUsdEq;
    fixedEqCents = rawFixedEq > totalEqCents ? totalEqCents : rawFixedEq;
    installmentsEqCents = totalEqCents - fixedEqCents;
  }

  return {
    mes: point.mes,
    shortLabel: formatShortIsoMonthLabel(point.mes),
    hasUnvaluedUsd,
    fijos: Number(fixedEqCents) / 100,
    cuotas: Number(installmentsEqCents) / 100,
    raw: point,
  };
}

function formatDualAmount(ars: string, usd: string): string {
  const arsCents = parseAmountToCents(ars);
  const usdCents = parseAmountToCents(usd);
  if (arsCents > 0n && usdCents > 0n) {
    return `${formatCents(arsCents, "ARS")} + ${formatCents(usdCents, "USD")}`;
  }
  return usdCents > 0n ? formatCents(usdCents, "USD") : formatCents(arsCents, "ARS");
}

function formatBreakdownName(entry: PaymentMethodProjectionBreakdown): string {
  if (entry.medio_pago_id === null || !entry.nombre) {
    return "Sin medio asignado";
  }
  return entry.ultimos_digitos ? `${entry.nombre} ·••${entry.ultimos_digitos}` : entry.nombre;
}

function ProjectionTooltip({
  datum,
  rateLabel,
  showMethodBreakdown,
  breakdownHeading,
}: {
  datum: ProjectionDatum;
  rateLabel: string;
  showMethodBreakdown: boolean;
  breakdownHeading: string;
}) {
  const { raw } = datum;
  const visibleMethods = showMethodBreakdown ? raw.por_medio.slice(0, MAX_TOOLTIP_METHODS) : [];
  const hiddenCount = showMethodBreakdown ? Math.max(0, raw.por_medio.length - visibleMethods.length) : 0;

  return (
    <div className="min-w-56 rounded-lg border border-border bg-card p-3 text-xs shadow-md">
      <p className="mb-2 font-semibold text-foreground">{formatIsoMonthLabel(raw.mes)}</p>
      <dl className="space-y-1 tabular-nums">
        <div className="flex items-center justify-between gap-4">
          <dt className="text-muted-foreground">
            Gastos fijos{raw.cantidad_fijos > 0 ? ` (${raw.cantidad_fijos})` : ""}
          </dt>
          <dd className="font-medium text-foreground">
            {formatDualAmount(raw.gastos_fijos_ars, raw.gastos_fijos_usd)}
          </dd>
        </div>
        <div className="flex items-center justify-between gap-4">
          <dt className="text-muted-foreground">
            Cuotas{raw.cantidad_cuotas > 0 ? ` (${raw.cantidad_cuotas})` : ""}
          </dt>
          <dd className="font-medium text-foreground">
            {formatDualAmount(raw.cuotas_ars, raw.cuotas_usd)}
          </dd>
        </div>
        <div className="mt-1.5 flex items-center justify-between gap-4 border-t border-border pt-1.5">
          <dt className="font-medium text-foreground">
            {raw.total_ars_eq !== null ? "Total estimado (ARS eq.)" : "Total nativo"}
          </dt>
          <dd className="font-semibold text-foreground">
            {raw.total_ars_eq !== null
              ? formatMoney(raw.total_ars_eq, "ARS")
              : formatDualAmount(raw.total_ars, raw.total_usd)}
          </dd>
        </div>
      </dl>

      {visibleMethods.length > 0 && (
        <div className="mt-2 space-y-1 border-t border-border pt-2 tabular-nums">
          <p className="text-[11px] font-medium text-muted-foreground">{breakdownHeading}</p>
          {visibleMethods.map((entry) => (
            <div key={entry.medio_pago_id ?? "unassigned"} className="flex items-center justify-between gap-3 text-[11px]">
              <span className="truncate text-muted-foreground">{formatBreakdownName(entry)}</span>
              <span className="shrink-0 font-medium text-foreground">
                {entry.total_ars_eq !== null
                  ? formatMoney(entry.total_ars_eq, "ARS")
                  : formatDualAmount(entry.total_ars, entry.total_usd)}
              </span>
            </div>
          ))}
          {hiddenCount > 0 && <p className="text-[11px] text-muted-foreground">+{hiddenCount} más</p>}
        </div>
      )}

      <p className="mt-2 border-t border-border pt-1.5 text-[11px] text-muted-foreground">
        {raw.cotizacion_usd !== null
          ? `${rateLabel}: ${formatRate(raw.cotizacion_usd)}`
          : datum.hasUnvaluedUsd
            ? "Sin cotización USD: la barra muestra solo ARS nativos"
            : "Sin snapshot de cotización en ese mes"}
      </p>
    </div>
  );
}

export function PaymentMethodsProjectionCard({
  projection,
  months,
  selectedMonthIso,
  filterLabel,
  isSingleScopeFiltered,
  scopeMode,
  hasCommitmentsInAll,
  isLoading,
  isError,
  onChangeMonths,
  onChangeScopeMode,
  onSelectMonth,
}: PaymentMethodsProjectionCardProps) {
  const rateLabel = projection ? REFERENCE_DOLLAR_LABELS[projection.dolar_referencia] : "MEP";
  const isCreditOnlyMode = !isSingleScopeFiltered && scopeMode === "credit";

  const { chartData, totalArsCents, totalUsdCents, unvaluedUsdMonths, hasPlottedArs, isEmpty } =
    useMemo(() => {
      const data = (projection?.items ?? []).map(buildProjectionDatum);
      let arsSum = 0n;
      let usdSum = 0n;
      let unvalued = 0;
      let plotted = false;

      for (const point of data) {
        arsSum += parseAmountToCents(point.raw.total_ars);
        usdSum += parseAmountToCents(point.raw.total_usd);
        if (point.hasUnvaluedUsd) unvalued += 1;
        if (point.fijos > 0 || point.cuotas > 0) plotted = true;
      }

      return {
        chartData: data,
        totalArsCents: arsSum,
        totalUsdCents: usdSum,
        unvaluedUsdMonths: unvalued,
        hasPlottedArs: plotted,
        isEmpty: arsSum === 0n && usdSum === 0n,
      };
    }, [projection]);

  function handleChartClick(index: number | string | null | undefined): void {
    const resolved =
      typeof index === "number" && Number.isInteger(index) && index >= 0
        ? index
        : typeof index === "string" && /^\d+$/.test(index)
          ? Number(index)
          : null;
    const clicked = resolved !== null ? chartData[resolved] : undefined;
    const parsed = clicked ? parseIsoYearMonth(clicked.mes) : null;
    if (parsed) onSelectMonth(parsed);
  }

  return (
    <Card>
      <CardHeader className="flex flex-col gap-3 space-y-0 pb-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="space-y-1">
          <CardTitle className="text-base">
            {filterLabel
              ? `Proyección de resúmenes futuros · ${filterLabel}`
              : isCreditOnlyMode
                ? "Proyección de resúmenes de tarjetas"
                : "Proyección de compromisos futuros"}
          </CardTitle>
          <CardDescription>
            {isCreditOnlyMode
              ? "Gastos fijos vigentes y cuotas activas en tarjetas de crédito · Hacé clic en un mes para inspeccionar tus tarjetas."
              : "Compromisos de gastos fijos vigentes y cuotas activas · Hacé clic en un mes para inspeccionar."}
          </CardDescription>
        </div>

        <div className="flex flex-wrap items-center gap-2 self-start">
          {!isSingleScopeFiltered && (
            <SegmentedToggle
              value={scopeMode}
              options={SCOPE_MODE_OPTIONS}
              ariaLabel="Alcance de proyección"
              onChange={onChangeScopeMode}
            />
          )}
          <SegmentedToggle
            value={months}
            options={HORIZON_OPTIONS}
            ariaLabel="Horizonte de proyección"
            onChange={onChangeMonths}
          />
        </div>
      </CardHeader>

      <CardContent>
        {isLoading ? (
          <div className="flex h-64 items-center justify-center gap-2 text-sm text-muted-foreground">
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            <span>Calculando proyección de resúmenes…</span>
          </div>
        ) : isError ? (
          <p className="py-10 text-center text-sm text-destructive">
            No se pudo cargar la proyección de resúmenes futuros.
          </p>
        ) : isEmpty ? (
          <div className="flex h-56 flex-col items-center justify-center gap-2.5 text-center text-muted-foreground">
            <CalendarRange className="h-8 w-8 opacity-40" aria-hidden="true" />
            <p className="max-w-md text-sm">
              {filterLabel
                ? `Sin gastos fijos ni cuotas proyectadas para ${filterLabel} en los próximos ${months} meses.`
                : isCreditOnlyMode
                  ? `Sin gastos fijos ni cuotas proyectadas en tarjetas de crédito en los próximos ${months} meses.`
                  : `Sin gastos fijos ni cuotas proyectadas en los próximos ${months} meses.`}
            </p>
            {isCreditOnlyMode && hasCommitmentsInAll && (
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => onChangeScopeMode("all")}
              >
                Ver todos los compromisos
              </Button>
            )}
          </div>
        ) : (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-secondary/45 px-3.5 py-2.5 text-xs">
              <span className="text-muted-foreground">Total comprometido ({months} meses)</span>
              <div className="flex flex-wrap items-baseline gap-3 font-semibold tabular-nums">
                {(totalArsCents > 0n || totalUsdCents === 0n) && (
                  <span className="text-foreground">{formatCents(totalArsCents, "ARS")}</span>
                )}
                {totalUsdCents > 0n && (
                  <span className="text-primary">{formatCents(totalUsdCents, "USD")}</span>
                )}
              </div>
            </div>

            {!hasPlottedArs ? (
              <div className="space-y-2.5">
                <p className="text-xs text-warning">
                  Compromisos exclusivamente en USD sin cotización registrada para graficar en ARS.
                  Hacé clic en un mes para inspeccionar su detalle.
                </p>
                <div className="divide-y divide-border overflow-hidden rounded-lg border border-border">
                  {chartData.map((point) => {
                    const usdCents = parseAmountToCents(point.raw.total_usd);
                    const parsed = parseIsoYearMonth(point.mes);
                    const isSelected = point.mes === selectedMonthIso;
                    return (
                      <button
                        key={point.mes}
                        type="button"
                        onClick={() => parsed && onSelectMonth(parsed)}
                        className={cn(
                          "flex w-full cursor-pointer items-center justify-between gap-3 px-3.5 py-2.5 text-left text-xs transition-colors hover:bg-secondary/50",
                          isSelected && "bg-accent/35 font-medium",
                        )}
                      >
                        <span className="text-foreground">{formatIsoMonthLabel(point.mes)}</span>
                        <span className="text-muted-foreground tabular-nums">
                          {point.raw.cantidad_fijos} fijos · {point.raw.cantidad_cuotas} cuotas
                        </span>
                        <span className="font-semibold tabular-nums text-primary">
                          {formatCents(usdCents, "USD")}
                        </span>
                      </button>
                    );
                  })}
                </div>
              </div>
            ) : (
              <>
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={chartData}
                      margin={{ top: 8, right: 12, left: 4, bottom: 0 }}
                      className="cursor-pointer"
                      onClick={(state) => {
                        if (state.isTooltipActive) handleChartClick(state.activeTooltipIndex);
                      }}
                    >
                      <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" vertical={false} />
                      <XAxis
                        dataKey="shortLabel"
                        tick={{ fontSize: 11, fill: "var(--muted-foreground)" }}
                        axisLine={false}
                        tickLine={false}
                      />
                      <YAxis
                        width={64}
                        tick={{ fontSize: 11, fill: "var(--muted-foreground)" }}
                        axisLine={false}
                        tickLine={false}
                        tickFormatter={(value: number) => formatCompactMoneyTick(value, "ARS")}
                      />
                      <Tooltip
                        cursor={{ fill: "var(--secondary)", fillOpacity: 0.5 }}
                        content={({ active, payload }) => {
                          const datum = payload?.[0]?.payload as ProjectionDatum | undefined;
                          if (!active || !datum) return null;
                          return (
                            <ProjectionTooltip
                              datum={datum}
                              rateLabel={rateLabel}
                              showMethodBreakdown={!isSingleScopeFiltered}
                              breakdownHeading={isCreditOnlyMode ? "Por tarjeta" : "Por medio"}
                            />
                          );
                        }}
                      />
                      <Bar dataKey="fijos" stackId="statement" maxBarSize={36}>
                        {chartData.map((entry) => (
                          <Cell
                            key={`fixed-${entry.mes}`}
                            fill="var(--chart-1)"
                            fillOpacity={entry.mes === selectedMonthIso ? 1 : 0.62}
                          />
                        ))}
                      </Bar>
                      <Bar dataKey="cuotas" stackId="statement" radius={[4, 4, 0, 0]} maxBarSize={36}>
                        {chartData.map((entry) => (
                          <Cell
                            key={`inst-${entry.mes}`}
                            fill="var(--ring)"
                            fillOpacity={entry.mes === selectedMonthIso ? 1 : 0.65}
                          />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>

                <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted-foreground">
                  <div className="flex flex-wrap items-center gap-4">
                    <span className="inline-flex items-center gap-1.5">
                      <span className="h-2.5 w-2.5 rounded-xs bg-[var(--chart-1)]" />
                      Gastos fijos
                    </span>
                    <span className="inline-flex items-center gap-1.5">
                      <span className="h-2.5 w-2.5 rounded-xs bg-ring" />
                      Cuotas
                    </span>
                  </div>
                  {unvaluedUsdMonths > 0 && (
                    <span className="text-warning">
                      {unvaluedUsdMonths === 1
                        ? "1 mes con USD sin cotización (la barra muestra solo ARS nativos)."
                        : `${unvaluedUsdMonths} meses con USD sin cotización (las barras muestran solo ARS nativos).`}
                    </span>
                  )}
                </div>
              </>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
