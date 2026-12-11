import { useMemo } from "react";
import { BarChart3, Loader2 } from "lucide-react";

import type { VariableExpense } from "@/features/movements";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/shared/components/ui/card";
import { formatCents, parseAmountToCents } from "@/shared/lib/money";

interface CategoryBreakdownCardProps {
  expenses: readonly VariableExpense[];
  categoryNameById: ReadonlyMap<number, string>;
  totalMonthCents: bigint;
  monthLabel: string;
  isLoading: boolean;
  isError: boolean;
}

interface CategorySlice {
  categoryId: number;
  name: string;
  cents: bigint;
  percentage: number;
  barWidthPct: number;
}

/** Compute an integer percentage (0..100) from bigint cents without floating-point money math. */
function computeRoundedPercent(partCents: bigint, totalCents: bigint): number {
  if (totalCents <= 0n || partCents <= 0n) {
    return 0;
  }
  const rounded = (partCents * 100n + totalCents / 2n) / totalCents;
  return Number(rounded > 100n ? 100n : rounded);
}

export function CategoryBreakdownCard({
  expenses,
  categoryNameById,
  totalMonthCents,
  monthLabel,
  isLoading,
  isError,
}: CategoryBreakdownCardProps) {
  const slices = useMemo<CategorySlice[]>(() => {
    if (expenses.length === 0 || totalMonthCents <= 0n) {
      return [];
    }

    const totalsByCategory = new Map<number, bigint>();
    for (const expense of expenses) {
      const current = totalsByCategory.get(expense.categoria_id) ?? 0n;
      totalsByCategory.set(expense.categoria_id, current + parseAmountToCents(expense.monto));
    }

    const sorted = Array.from(totalsByCategory.entries()).sort((a, b) =>
      b[1] > a[1] ? 1 : b[1] < a[1] ? -1 : 0,
    );
    const maxCents = sorted[0]?.[1] ?? 1n;

    return sorted.map(([categoryId, cents]) => ({
      categoryId,
      name: categoryNameById.get(categoryId) ?? `#${categoryId}`,
      cents,
      percentage: computeRoundedPercent(cents, totalMonthCents),
      barWidthPct: Math.max(4, computeRoundedPercent(cents, maxCents)),
    }));
  }, [expenses, categoryNameById, totalMonthCents]);

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">Gastos variables por categoría</CardTitle>
        <CardDescription>Distribución visual de {monthLabel}.</CardDescription>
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
        ) : slices.length === 0 ? (
          <div className="flex flex-col items-center justify-center gap-2 py-8 text-center text-muted-foreground">
            <BarChart3 className="h-8 w-8 opacity-40" aria-hidden="true" />
            <p className="text-sm">Cargá tu primer gasto de {monthLabel} para ver el gráfico.</p>
          </div>
        ) : (
          <ul className="space-y-3.5" aria-label="Distribución de gastos por categoría">
            {slices.map((slice) => (
              <li key={slice.categoryId} className="space-y-1.5">
                <div className="flex items-baseline justify-between gap-2 text-sm">
                  <span className="truncate font-medium text-foreground">{slice.name}</span>
                  <div className="flex shrink-0 items-baseline gap-2 tabular-nums">
                    <span className="text-xs text-muted-foreground">{slice.percentage}%</span>
                    <span className="font-semibold text-foreground">
                      {formatCents(slice.cents, "ARS")}
                    </span>
                  </div>
                </div>
                <div className="h-2 w-full overflow-hidden rounded-full bg-secondary">
                  <div
                    className="h-full rounded-full bg-primary transition-[width] duration-300"
                    style={{ width: `${slice.barWidthPct}%` }}
                  />
                </div>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}
