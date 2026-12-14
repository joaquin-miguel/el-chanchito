import { ArrowRight, BarChart3, Loader2 } from "lucide-react";
import { Link } from "react-router-dom";

import type { CategoryBreakdown, CategoryExpenseItem } from "@/features/analytics";
import { Button } from "@/shared/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/shared/components/ui/card";
import { formatMoney, formatPercentageDisplay, parseAmountToCents } from "@/shared/lib/money";

interface CategoryBreakdownCardProps {
  breakdown: CategoryBreakdown | undefined;
  monthLabel: string;
  isLoading: boolean;
  isError: boolean;
}

function getItemBarCents(item: CategoryExpenseItem, useUsdFallback: boolean): bigint {
  return parseAmountToCents(useUsdFallback ? item.total_usd : (item.total_ars_eq ?? item.total_ars));
}

function formatCategoryAmount(item: CategoryExpenseItem, useUsdFallback: boolean): string {
  if (useUsdFallback) {
    return formatMoney(item.total_usd, "USD");
  }
  if (item.total_ars_eq !== null) {
    return formatMoney(item.total_ars_eq, "ARS");
  }
  return parseAmountToCents(item.total_ars) === 0n && parseAmountToCents(item.total_usd) > 0n
    ? formatMoney(item.total_usd, "USD")
    : formatMoney(item.total_ars, "ARS");
}

export function CategoryBreakdownCard({
  breakdown,
  monthLabel,
  isLoading,
  isError,
}: CategoryBreakdownCardProps) {
  const items = breakdown?.items ?? [];
  const useUsdFallback =
    breakdown !== undefined &&
    breakdown.total_ars_eq === null &&
    parseAmountToCents(breakdown.total_ars) === 0n &&
    parseAmountToCents(breakdown.total_usd) > 0n;

  const maxCents = items.length > 0 ? getItemBarCents(items[0], useUsdFallback) : 0n;

  return (
    <Card>
      <CardHeader className="flex flex-row items-center justify-between gap-2 space-y-0">
        <div>
          <CardTitle className="text-base">Gastos por categoría</CardTitle>
          <CardDescription>Variables, fijos y cuotas de {monthLabel}.</CardDescription>
        </div>
        <Button variant="ghost" size="sm" asChild>
          <Link to="/analytics">
            Análisis
            <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </Link>
        </Button>
      </CardHeader>
      <CardContent>
        {isLoading ? (
          <div className="flex items-center justify-center gap-2 py-8 text-sm text-muted-foreground">
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            <span>Calculando distribución…</span>
          </div>
        ) : isError ? (
          <p className="py-6 text-center text-sm text-destructive">
            No se pudo cargar la distribución por categoría.
          </p>
        ) : items.length === 0 ? (
          <div className="flex flex-col items-center justify-center gap-2 py-8 text-center text-muted-foreground">
            <BarChart3 className="h-8 w-8 opacity-40" aria-hidden="true" />
            <p className="text-sm">Sin gastos registrados en {monthLabel}.</p>
          </div>
        ) : (
          <ul className="space-y-3.5" aria-label="Distribución de gastos por categoría">
            {items.map((item) => {
              const hasUsd = parseAmountToCents(item.total_usd) > 0n;
              const valueCents = getItemBarCents(item, useUsdFallback);
              const barWidthPct =
                maxCents > 0n && valueCents > 0n
                  ? Math.max(4, Math.min(100, Number((valueCents * 100n) / maxCents)))
                  : 4;
              return (
                <li key={item.categoria_id} className="space-y-1.5">
                  <div className="flex items-baseline justify-between gap-2 text-sm">
                    <span className="truncate font-medium text-foreground">
                      {item.categoria_nombre}
                    </span>
                    <div className="flex shrink-0 items-baseline gap-2 tabular-nums">
                      <span className="text-xs text-muted-foreground">
                        {formatPercentageDisplay(item.porcentaje)}
                      </span>
                      <span className="font-semibold text-foreground">
                        {formatCategoryAmount(item, useUsdFallback)}
                      </span>
                    </div>
                  </div>
                  <div className="h-2 w-full overflow-hidden rounded-full bg-secondary">
                    <div
                      className="h-full rounded-full bg-primary transition-[width] duration-300"
                      style={{ width: `${barWidthPct}%` }}
                    />
                  </div>
                  {hasUsd && item.total_ars_eq !== null && (
                    <p className="text-[11px] tabular-nums text-muted-foreground">
                      Incluye {formatMoney(item.total_usd, "USD")} valuados a dólar de referencia
                    </p>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}
