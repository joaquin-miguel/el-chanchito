import {
  AlertCircle,
  AlertTriangle,
  ArrowRight,
  CalendarClock,
  Loader2,
  SlidersHorizontal,
  Target,
  TrendingUp,
} from "lucide-react";
import { Link } from "react-router-dom";

import type {
  CategoryBudgetStatus,
  GlobalBudgetStatus,
  MonthlyBudgetStatus,
} from "@/features/budgets/api";
import {
  BUDGET_STATUS_VISUALS,
  clampPercentageToBarWidth,
  formatBudgetAmount,
  formatBudgetCapLabel,
  formatBudgetPercentBadge,
  formatBudgetRemaining,
  formatProjectionPercentBadge,
  getCategorySumExceedsGlobal,
} from "@/features/budgets/format";
import { getSettingsTabPath } from "@/features/settings";
import { Button } from "@/shared/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/shared/components/ui/card";
import type { CurrencyCode } from "@/shared/lib/money";
import { cn } from "@/shared/lib/utils";

const DASHBOARD_CATEGORIES_LIMIT = 4;

interface BudgetProgressCardProps {
  status: MonthlyBudgetStatus | undefined;
  monthLabel: string;
  variant: "dashboard" | "analytics";
  currency?: CurrencyCode;
  isLoading: boolean;
  isError: boolean;
  selectedCategoryId?: number | null;
  onSelectCategory?: (category: { id: number; name: string }) => void;
}

function ProgressBar({
  label,
  porcentajeUsado,
  proyeccionPorcentaje,
  proyeccionExcedeTope,
  barClass,
  compact = false,
}: {
  label: string;
  porcentajeUsado: string | null;
  proyeccionPorcentaje: string | null;
  proyeccionExcedeTope: boolean | null;
  barClass: string;
  compact?: boolean;
}) {
  const widthPct = clampPercentageToBarWidth(porcentajeUsado);
  const projectionMarkerPct =
    proyeccionPorcentaje !== null && !proyeccionExcedeTope
      ? clampPercentageToBarWidth(proyeccionPorcentaje)
      : null;

  return (
    <div
      role="progressbar"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={porcentajeUsado !== null ? Math.round(widthPct) : undefined}
      className={cn(
        "relative w-full overflow-hidden rounded-full bg-secondary",
        compact ? "h-2" : "h-2.5",
      )}
    >
      <div
        className={cn("h-full rounded-full transition-all duration-300", barClass)}
        style={{ width: `${widthPct}%` }}
      />
      {projectionMarkerPct !== null && projectionMarkerPct > widthPct && (
        <div
          aria-hidden="true"
          title="Proyección estimada al cierre del mes"
          className={cn(
            "absolute inset-y-0 w-0.5 bg-foreground/65",
            projectionMarkerPct >= 100 ? "-translate-x-full" : "-translate-x-1/2",
          )}
          style={{ left: `${projectionMarkerPct}%` }}
        />
      )}
    </div>
  );
}

function GlobalBudgetSection({
  globalStatus,
  currency,
  cotizacionUsd,
  esMesActual,
  diasRestantes,
}: {
  globalStatus: GlobalBudgetStatus;
  currency: CurrencyCode;
  cotizacionUsd: string | null;
  esMesActual: boolean;
  diasRestantes: number;
}) {
  const visual = BUDGET_STATUS_VISUALS[globalStatus.estado];
  const pctBadge = formatBudgetPercentBadge(globalStatus.porcentaje_usado, globalStatus.estado);
  const spentDisplay = formatBudgetAmount(globalStatus.gastado_ars_eq, currency, cotizacionUsd);
  const capDisplay = formatBudgetCapLabel(globalStatus, currency);
  const remaining = formatBudgetRemaining(globalStatus.restante_ars_eq, currency, cotizacionUsd);
  const projectionDisplay = formatBudgetAmount(
    globalStatus.proyeccion_cierre_ars_eq,
    currency,
    cotizacionUsd,
  );
  const dailyMarginDisplay = formatBudgetAmount(
    globalStatus.margen_diario_ars_eq,
    currency,
    cotizacionUsd,
  );

  return (
    <div className="space-y-3 rounded-lg border border-border bg-secondary/20 p-3.5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="text-sm font-semibold text-foreground">Tope global mensual</span>
          <span
            className={cn(
              "inline-flex items-center rounded-full px-2 py-0.5 text-[11px] font-medium",
              visual.badgeClass,
            )}
          >
            {visual.label}
          </span>
        </div>
        <span className={cn("text-sm font-semibold tabular-nums", visual.textClass)}>
          {pctBadge}
        </span>
      </div>

      <ProgressBar
        label="Consumo del tope global mensual"
        porcentajeUsado={globalStatus.porcentaje_usado}
        proyeccionPorcentaje={globalStatus.proyeccion_porcentaje}
        proyeccionExcedeTope={globalStatus.proyeccion_excede_tope}
        barClass={visual.barClass}
      />

      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 text-xs tabular-nums">
        <span className="text-foreground">
          {spentDisplay !== null ? (
            <>
              <strong>{spentDisplay}</strong> de{" "}
              <span className="text-muted-foreground">{capDisplay}</span>
            </>
          ) : (
            <span className="text-muted-foreground">
              Sin cotización USD disponible para valuar en {currency} ({capDisplay}).
            </span>
          )}
        </span>
        {remaining && (
          <span
            className={cn(
              "font-medium",
              remaining.exceeded ? "text-expense" : "text-muted-foreground",
            )}
          >
            {remaining.text}
          </span>
        )}
      </div>

      {esMesActual && projectionDisplay !== null && (
        <div className="grid gap-2 border-t border-border/70 pt-2.5 text-xs sm:grid-cols-2">
          <div
            className="flex items-start gap-2"
            title="Comprometido (fijos + cuotas ya cerrados) + proyección lineal del ritmo diario de variables."
          >
            <TrendingUp
              className={cn(
                "mt-0.5 h-3.5 w-3.5 shrink-0",
                globalStatus.proyeccion_excede_tope ? "text-expense" : "text-muted-foreground",
              )}
              aria-hidden="true"
            />
            <div className="min-w-0">
              <p className="text-muted-foreground">Proyección de cierre</p>
              <p
                className={cn(
                  "font-semibold tabular-nums",
                  globalStatus.proyeccion_excede_tope ? "text-expense" : "text-foreground",
                )}
              >
                {projectionDisplay}
                {globalStatus.proyeccion_porcentaje !== null
                  ? ` (${formatProjectionPercentBadge(
                      globalStatus.proyeccion_porcentaje,
                      globalStatus.proyeccion_excede_tope,
                    )})`
                  : ""}
              </p>
            </div>
          </div>

          {dailyMarginDisplay !== null && (
            <div className="flex items-start gap-2">
              <CalendarClock
                className="mt-0.5 h-3.5 w-3.5 shrink-0 text-muted-foreground"
                aria-hidden="true"
              />
              <div className="min-w-0">
                <p className="text-muted-foreground">
                  Margen diario ({diasRestantes} {diasRestantes === 1 ? "día" : "días"})
                </p>
                <p className="font-semibold tabular-nums text-foreground">
                  {dailyMarginDisplay} / día
                </p>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function CategoryBudgetRow({
  item,
  currency,
  cotizacionUsd,
  esMesActual,
  isSelected,
  onSelect,
}: {
  item: CategoryBudgetStatus;
  currency: CurrencyCode;
  cotizacionUsd: string | null;
  esMesActual: boolean;
  isSelected: boolean;
  onSelect?: () => void;
}) {
  const visual = BUDGET_STATUS_VISUALS[item.estado];
  const pctBadge = formatBudgetPercentBadge(item.porcentaje_usado, item.estado);
  const spentDisplay = formatBudgetAmount(item.gastado_ars_eq, currency, cotizacionUsd);
  const capDisplay = formatBudgetCapLabel(item, currency);
  const remaining = formatBudgetRemaining(item.restante_ars_eq, currency, cotizacionUsd);
  const projectionDisplay = formatBudgetAmount(
    item.proyeccion_cierre_ars_eq,
    currency,
    cotizacionUsd,
  );

  const content = (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between gap-2">
        <div className="flex min-w-0 items-center gap-1.5">
          <span className="truncate text-xs font-semibold text-foreground">
            {item.categoria_nombre}
          </span>
          {!item.categoria_activa && (
            <span className="shrink-0 rounded-full bg-secondary px-1.5 py-0.5 text-[10px] text-muted-foreground">
              Inactiva
            </span>
          )}
        </div>
        <div className="flex shrink-0 items-center gap-1.5 tabular-nums">
          {esMesActual && item.proyeccion_excede_tope && item.estado !== "exceeded" && (
            <span
              title={projectionDisplay ? `Proyección de cierre: ${projectionDisplay}` : undefined}
              className="inline-flex items-center gap-0.5 rounded-full bg-warning/15 px-1.5 py-0.5 text-[10px] font-medium text-warning"
            >
              <TrendingUp className="h-2.5 w-2.5" aria-hidden="true" /> Proy. &gt;100%
            </span>
          )}
          <span className={cn("text-xs font-semibold", visual.textClass)}>{pctBadge}</span>
        </div>
      </div>

      <ProgressBar
        label={`Consumo del presupuesto de ${item.categoria_nombre}`}
        porcentajeUsado={item.porcentaje_usado}
        proyeccionPorcentaje={item.proyeccion_porcentaje}
        proyeccionExcedeTope={item.proyeccion_excede_tope}
        barClass={visual.barClass}
        compact
      />

      <div className="flex flex-wrap items-center justify-between gap-x-2 text-[11px] tabular-nums text-muted-foreground">
        <span>
          {spentDisplay !== null
            ? `${spentDisplay} / ${capDisplay}`
            : `Sin cotización (${capDisplay})`}
        </span>
        {remaining?.exceeded && (
          <span className="font-medium text-expense">{remaining.text}</span>
        )}
      </div>
    </div>
  );

  if (onSelect) {
    return (
      <button
        type="button"
        onClick={onSelect}
        className={cn(
          "w-full cursor-pointer rounded-lg border p-3 text-left transition-colors",
          isSelected
            ? "border-ring bg-accent/45"
            : "border-border bg-card hover:border-ring/40 hover:bg-secondary/35",
        )}
      >
        {content}
      </button>
    );
  }

  return <div className="rounded-lg border border-border bg-card p-3">{content}</div>;
}

export function BudgetProgressCard({
  status,
  monthLabel,
  variant,
  currency = "ARS",
  isLoading,
  isError,
  selectedCategoryId = null,
  onSelectCategory,
}: BudgetProgressCardProps) {
  if (isLoading) {
    return (
      <Card>
        <CardContent className="flex items-center gap-2 py-5 text-sm text-muted-foreground">
          <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
          Cargando presupuestos de {monthLabel}…
        </CardContent>
      </Card>
    );
  }

  if (isError) {
    return (
      <Card>
        <CardContent className="flex items-center gap-2 py-4 text-sm text-destructive">
          <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
          No se pudo cargar el estado de presupuestos de {monthLabel}.
        </CardContent>
      </Card>
    );
  }

  const globalStatus = status?.global_status ?? null;
  const categories = status?.categories ?? [];
  const hasAnyBudget = globalStatus !== null || categories.length > 0;

  if (!hasAnyBudget) {
    return (
      <Card className="border-dashed">
        <CardContent className="flex flex-wrap items-center justify-between gap-3 py-4">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-accent text-accent-foreground">
              <Target className="h-4 w-4" aria-hidden="true" />
            </div>
            <div className="min-w-0">
              <p className="text-sm font-semibold text-foreground">
                Sin tope de gasto ni presupuestos activos
              </p>
              <p className="text-xs text-muted-foreground">
                Definí un tope global mensual o por categoría para seguir tu progreso y proyección
                de cierre.
              </p>
            </div>
          </div>
          <Button variant="outline" size="sm" asChild>
            <Link to={getSettingsTabPath("budgets")}>
              <SlidersHorizontal className="h-3.5 w-3.5" aria-hidden="true" />
              Configurar topes
            </Link>
          </Button>
        </CardContent>
      </Card>
    );
  }

  const esMesActual = status?.es_mes_actual ?? false;
  const diasMes = status?.dias_mes ?? 0;
  const diasTranscurridos = status?.dias_transcurridos ?? 0;
  const diasRestantes = status?.dias_restantes ?? 0;
  const cotizacionUsd = status?.cotizacion_usd ?? null;

  const visibleCategories =
    variant === "dashboard" ? categories.slice(0, DASHBOARD_CATEGORIES_LIMIT) : categories;
  const hiddenCategoriesCount = categories.length - visibleCategories.length;
  const coherenceWarning = getCategorySumExceedsGlobal(status);
  const warningSumDisplay = coherenceWarning
    ? formatBudgetAmount(coherenceWarning.categorySumArs, currency, cotizacionUsd)
    : null;
  const warningGlobalDisplay = coherenceWarning
    ? formatBudgetAmount(coherenceWarning.globalCapArs, currency, cotizacionUsd)
    : null;

  const periodMeta = esMesActual
    ? `Día ${diasTranscurridos} de ${diasMes} · proyección activa`
    : diasTranscurridos === diasMes
      ? "Mes cerrado · valores reales"
      : "Mes futuro · gastos comprometidos";

  return (
    <Card>
      <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2 pb-3">
        <div>
          <CardTitle className="flex items-center gap-2 text-base">
            <Target className="h-4 w-4 text-muted-foreground" aria-hidden="true" />
            Presupuestos de {monthLabel}
          </CardTitle>
          <CardDescription>
            {periodMeta}
            {variant === "analytics" && categories.length > 0
              ? " · Hacé clic en una categoría para filtrar el tablero."
              : ""}
          </CardDescription>
        </div>

        <div className="flex items-center gap-2">
          {variant === "dashboard" && hiddenCategoriesCount > 0 && (
            <Button variant="ghost" size="sm" asChild>
              <Link to="/analytics">
                Ver los {categories.length}
                <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </Link>
            </Button>
          )}
          <Button variant="outline" size="sm" asChild>
            <Link to={getSettingsTabPath("budgets")}>
              <SlidersHorizontal className="h-3.5 w-3.5" aria-hidden="true" />
              Configurar
            </Link>
          </Button>
        </div>
      </CardHeader>

      <CardContent className="space-y-4">
        {globalStatus && (
          <GlobalBudgetSection
            globalStatus={globalStatus}
            currency={currency}
            cotizacionUsd={cotizacionUsd}
            esMesActual={esMesActual}
            diasRestantes={diasRestantes}
          />
        )}

        {warningSumDisplay && warningGlobalDisplay && (
          <p className="flex items-center gap-1.5 text-xs text-warning">
            <AlertTriangle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span>
              Tus presupuestos por categoría suman{" "}
              <strong className="tabular-nums">{warningSumDisplay}</strong> vs. tope global de{" "}
              <strong className="tabular-nums">{warningGlobalDisplay}</strong>.
            </span>
          </p>
        )}

        {visibleCategories.length > 0 && (
          <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
            {visibleCategories.map((item) => (
              <CategoryBudgetRow
                key={item.id_presupuesto}
                item={item}
                currency={currency}
                cotizacionUsd={cotizacionUsd}
                esMesActual={esMesActual}
                isSelected={selectedCategoryId === item.categoria_id}
                onSelect={
                  onSelectCategory
                    ? () =>
                        onSelectCategory({
                          id: item.categoria_id,
                          name: item.categoria_nombre,
                        })
                    : undefined
                }
              />
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
