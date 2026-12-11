import { useMemo } from "react";
import { ArrowRight, CalendarDays, Loader2 } from "lucide-react";

import type { FutureCalendar } from "@/features/installments/api";
import { Button } from "@/shared/components/ui/button";
import { Card, CardContent } from "@/shared/components/ui/card";
import { formatIsoMonthLabel, parseIsoYearMonth, type YearMonth } from "@/shared/lib/dates";
import { formatCents, parseAmountToCents } from "@/shared/lib/money";

interface FutureCalendarCardProps {
  calendar: FutureCalendar | undefined;
  isLoading: boolean;
  isError: boolean;
  onSelectMonth: (month: YearMonth) => void;
}

export function FutureCalendarCard({
  calendar,
  isLoading,
  isError,
  onSelectMonth,
}: FutureCalendarCardProps) {
  const summary = useMemo(() => {
    const items = calendar?.items ?? [];
    let totalArsCents = 0n;
    let totalUsdCents = 0n;
    let maxArsCents = 0n;
    let maxUsdCents = 0n;
    let activeMonths = 0;

    for (const item of items) {
      const ars = parseAmountToCents(item.total_ars);
      const usd = parseAmountToCents(item.total_usd);
      totalArsCents += ars;
      totalUsdCents += usd;
      if (ars > maxArsCents) maxArsCents = ars;
      if (usd > maxUsdCents) maxUsdCents = usd;
      if (item.cantidad_cuotas > 0) activeMonths += 1;
    }

    return { items, totalArsCents, totalUsdCents, maxArsCents, maxUsdCents, activeMonths };
  }, [calendar]);

  if (isLoading) {
    return (
      <Card>
        <CardContent className="flex items-center justify-center gap-2 py-12 text-sm text-muted-foreground">
          <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
          <span>Calculando calendario futuro…</span>
        </CardContent>
      </Card>
    );
  }

  if (isError || !calendar) {
    return (
      <Card>
        <CardContent className="py-10 text-center text-sm text-destructive">
          No se pudo cargar el calendario futuro de cuotas.
        </CardContent>
      </Card>
    );
  }

  if (summary.activeMonths === 0) {
    return (
      <Card>
        <CardContent className="flex flex-col items-center justify-center gap-2 py-12 text-center text-muted-foreground">
          <CalendarDays className="h-8 w-8 opacity-40" aria-hidden="true" />
          <p className="text-sm">
            No tenés cuotas comprometidas en los próximos {calendar.months} meses desde{" "}
            {formatIsoMonthLabel(calendar.start_month)}.
          </p>
        </CardContent>
      </Card>
    );
  }

  const hasUsd = summary.totalUsdCents > 0n;

  return (
    <Card className="overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border bg-secondary/50 px-4 py-3 text-sm">
        <span className="text-muted-foreground">
          Comprometido ({calendar.months} meses · {summary.activeMonths} con cuotas)
        </span>
        <div className="flex flex-wrap items-baseline gap-4 font-semibold tabular-nums">
          <span className="text-foreground">{formatCents(summary.totalArsCents, "ARS")}</span>
          {hasUsd && (
            <span className="text-primary">{formatCents(summary.totalUsdCents, "USD")}</span>
          )}
        </div>
      </div>

      <div className="divide-y divide-border">
        {summary.items.map((row) => {
          const arsCents = parseAmountToCents(row.total_ars);
          const usdCents = parseAmountToCents(row.total_usd);
          const barPct =
            summary.maxArsCents > 0n
              ? Number((arsCents * 100n) / summary.maxArsCents)
              : summary.maxUsdCents > 0n
                ? Number((usdCents * 100n) / summary.maxUsdCents)
                : 0;
          const parsedMonth = parseIsoYearMonth(row.mes);

          return (
            <div
              key={row.mes}
              className="flex flex-col gap-2 px-4 py-3 transition-colors hover:bg-secondary/40 sm:flex-row sm:items-center sm:justify-between"
            >
              <div className="min-w-0 flex-1 space-y-1.5">
                <div className="flex items-center gap-2">
                  <span
                    className={`text-sm font-medium ${
                      row.cantidad_cuotas === 0 ? "text-muted-foreground" : "text-foreground"
                    }`}
                  >
                    {formatIsoMonthLabel(row.mes)}
                  </span>
                  <span className="rounded-md bg-secondary px-2 py-0.5 text-xs tabular-nums text-muted-foreground">
                    {row.cantidad_cuotas === 0
                      ? "Libre"
                      : `${row.cantidad_cuotas} ${row.cantidad_cuotas === 1 ? "cuota" : "cuotas"}`}
                  </span>
                </div>
                <div className="h-1.5 w-full max-w-md overflow-hidden rounded-full bg-secondary">
                  <div className="h-full rounded-full bg-primary" style={{ width: `${barPct}%` }} />
                </div>
              </div>

              <div className="flex items-center justify-between gap-3 sm:justify-end">
                <div className="flex items-baseline gap-3 text-sm font-semibold tabular-nums">
                  <span className={arsCents > 0n ? "text-foreground" : "text-muted-foreground"}>
                    {formatCents(arsCents, "ARS")}
                  </span>
                  {hasUsd && (
                    <span className={usdCents > 0n ? "text-primary" : "text-muted-foreground"}>
                      {formatCents(usdCents, "USD")}
                    </span>
                  )}
                </div>

                {parsedMonth && row.cantidad_cuotas > 0 && (
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    className="h-8 px-2 text-xs text-muted-foreground hover:text-foreground"
                    onClick={() => onSelectMonth(parsedMonth)}
                  >
                    Ver
                    <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                  </Button>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </Card>
  );
}
