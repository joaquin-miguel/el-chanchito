import { Loader2 } from "lucide-react";

import {
  formatSharePercent,
  MASKED_AMOUNT,
  type ResolvedDashboardFlow,
} from "@/features/dashboard/summary-flow";
import { Card, CardContent } from "@/shared/components/ui/card";
import { formatCents } from "@/shared/lib/money";
import { cn } from "@/shared/lib/utils";

interface IncomeVsExpensesCardProps {
  flow: ResolvedDashboardFlow | null;
  monthLabel: string;
  isLoading: boolean;
  isError: boolean;
  masked: boolean;
}

interface BarRowData {
  key: "income" | "fixed" | "variable";
  label: string;
  valueCents: bigint;
  widthPct: number;
  formattedAmount: string;
  maskedAmount: string;
  tooltip?: string;
  barClass: string;
  amountClass: string;
}

type PreparedComparison =
  | { kind: "unvalued" }
  | { kind: "empty" }
  | {
      kind: "ready";
      rows: readonly BarRowData[];
      ratioLabel: string;
      ratioToneClass: string;
    };

/** Scale `value / max * 100` to tenths of a percent strictly in `bigint`. */
function computeBarWidthPct(valueCents: bigint, maxCents: bigint): number {
  if (valueCents <= 0n || maxCents <= 0n) {
    return 0;
  }
  const tenths = (valueCents * 1000n + maxCents / 2n) / maxCents;
  const clamped = tenths > 1000n ? 1000n : tenths;
  return Number(clamped) / 10;
}

function buildExpenseRatio(expensesCents: bigint, incomeCents: bigint): {
  label: string;
  toneClass: string;
} {
  if (incomeCents <= 0n) {
    return { label: "Sin ingresos en el mes", toneClass: "text-muted-foreground" };
  }

  const exceeded = expensesCents > incomeCents;
  const pct = formatSharePercent(
    expensesCents,
    incomeCents,
    exceeded ? { limitPct: 100, kind: "exceeded" } : undefined,
  );

  return {
    label: `Egresos ${pct} del ingreso`,
    toneClass: exceeded ? "font-medium text-expense" : "text-muted-foreground",
  };
}

function prepareComparison(flow: ResolvedDashboardFlow): PreparedComparison {
  if (flow.mode === "unvalued_mixed") {
    return { kind: "unvalued" };
  }

  let maxCents = flow.incomeCents;
  if (flow.fixedCommittedCents > maxCents) maxCents = flow.fixedCommittedCents;
  if (flow.variableCents > maxCents) maxCents = flow.variableCents;

  if (maxCents <= 0n) {
    return { kind: "empty" };
  }

  const ratio = buildExpenseRatio(flow.fixedCommittedCents + flow.variableCents, flow.incomeCents);
  const maskedFlowAmount = MASKED_AMOUNT[flow.currency];
  const fixedBreakdownTooltip = `Fijos ${formatCents(flow.fixedPartCents, flow.currency)} · Cuotas ${formatCents(flow.installmentsPartCents, flow.currency)}`;

  const rows: readonly BarRowData[] = [
    {
      key: "income",
      label: "Ingresos",
      valueCents: flow.incomeCents,
      widthPct: computeBarWidthPct(flow.incomeCents, maxCents),
      formattedAmount: formatCents(flow.incomeCents, flow.currency),
      maskedAmount: maskedFlowAmount,
      barClass: "bg-income",
      amountClass: "text-income",
    },
    {
      key: "fixed",
      label: "Fijos y cuotas",
      valueCents: flow.fixedCommittedCents,
      widthPct: computeBarWidthPct(flow.fixedCommittedCents, maxCents),
      formattedAmount: formatCents(flow.fixedCommittedCents, flow.currency),
      maskedAmount: maskedFlowAmount,
      tooltip: fixedBreakdownTooltip,
      barClass: "bg-expense",
      amountClass: "text-foreground",
    },
    {
      key: "variable",
      label: "Gasto variable",
      valueCents: flow.variableCents,
      widthPct: computeBarWidthPct(flow.variableCents, maxCents),
      // Variable expenses are ARS-only in the domain model, so keep `$` even in USD-only fallback.
      formattedAmount: formatCents(flow.variableCents, "ARS"),
      maskedAmount: MASKED_AMOUNT.ARS,
      barClass: "bg-expense/55",
      amountClass: "text-foreground",
    },
  ];

  return {
    kind: "ready",
    rows,
    ratioLabel: ratio.label,
    ratioToneClass: ratio.toneClass,
  };
}

export function IncomeVsExpensesCard({
  flow,
  monthLabel,
  isLoading,
  isError,
  masked,
}: IncomeVsExpensesCardProps) {
  if (isLoading) {
    return (
      <Card>
        <CardContent className="flex items-center gap-2 px-3 py-3 text-xs text-muted-foreground sm:px-4">
          <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
          <span>Cargando comparación de {monthLabel}…</span>
        </CardContent>
      </Card>
    );
  }

  // `DashboardPage` already renders a top alert banner when `summaryQuery.isError`.
  if (isError || !flow) {
    return null;
  }

  const comparison = prepareComparison(flow);

  return (
    <Card>
      <CardContent className="space-y-2.5 p-3 sm:px-4 sm:py-3.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-sans text-xs font-medium text-muted-foreground">
            Ingresos vs egresos
          </h2>
          {comparison.kind === "ready" && (
            <span className={cn("text-xs tabular-nums", comparison.ratioToneClass)}>
              {comparison.ratioLabel}
            </span>
          )}
        </div>

        {comparison.kind === "unvalued" ? (
          <p className="text-xs text-muted-foreground">
            Sin cotización USD disponible para comparar ARS y USD en {monthLabel}.
          </p>
        ) : comparison.kind === "empty" ? (
          <p className="text-xs text-muted-foreground">
            Sin ingresos ni egresos registrados en {monthLabel}.
          </p>
        ) : (
          <ul
            aria-label={`Resumen visual de ingresos y egresos de ${monthLabel}`}
            className="space-y-2 sm:grid sm:grid-cols-[auto_1fr_auto] sm:items-center sm:gap-x-3 sm:gap-y-2 sm:space-y-0"
          >
            {comparison.rows.map((row) => (
              <li
                key={row.key}
                title={masked ? undefined : row.tooltip}
                className="grid grid-cols-[1fr_auto] items-center gap-x-3 gap-y-1 sm:col-span-3 sm:grid-cols-subgrid"
              >
                <span className="flex min-w-0 items-center gap-1.5 text-xs font-medium text-foreground sm:col-start-1 sm:row-start-1">
                  <span
                    className={cn("h-2 w-2 shrink-0 rounded-full", row.barClass)}
                    aria-hidden="true"
                  />
                  <span className="truncate">{row.label}</span>
                </span>

                <div
                  aria-hidden="true"
                  className="col-span-2 h-2 w-full overflow-hidden rounded-full bg-secondary sm:col-span-1 sm:col-start-2 sm:row-start-1"
                >
                  {row.valueCents > 0n && (
                    <div
                      className={cn(
                        "h-full rounded-full transition-all duration-300",
                        row.barClass,
                        row.widthPct < 1.5 && "min-w-1.5",
                      )}
                      style={{ width: `${row.widthPct}%` }}
                    />
                  )}
                </div>

                <span
                  className={cn(
                    "col-start-2 row-start-1 whitespace-nowrap text-right text-xs font-medium tabular-nums sm:col-start-3",
                    row.amountClass,
                  )}
                >
                  {masked ? (
                    <>
                      <span aria-hidden="true">{row.maskedAmount}</span>
                      <span className="sr-only">Monto oculto</span>
                    </>
                  ) : (
                    row.formattedAmount
                  )}
                </span>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}
