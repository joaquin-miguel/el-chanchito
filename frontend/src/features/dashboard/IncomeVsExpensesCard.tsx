import { Loader2 } from "lucide-react";

import {
  formatSharePercent,
  type DashboardThresholdStatus,
  type ResolvedDashboardFlow,
} from "@/features/dashboard/summary-flow";
import { Card, CardContent } from "@/shared/components/ui/card";
import { formatCents } from "@/shared/lib/money";
import { cn } from "@/shared/lib/utils";

interface IncomeVsExpensesCardProps {
  flow: ResolvedDashboardFlow | null;
  thresholds: DashboardThresholdStatus | null;
  monthLabel: string;
  isLoading: boolean;
  isError: boolean;
  masked: boolean;
}

interface DistributionItem {
  key: "fixed" | "variable" | "savings";
  label: string;
  flexWeight: number;
  sharePct: string;
  barTooltip: string;
  legendTooltip?: string;
  publicTooltip?: string;
  barClass: string;
  dotClass: string;
  pctClass: string;
}

type PreparedDistribution =
  | { kind: "unvalued" }
  | { kind: "empty" }
  | {
      kind: "ready";
      items: readonly DistributionItem[];
      barSegments: readonly DistributionItem[];
      summaryLabel: string;
      summaryToneClass: string;
    };

const FLEX_SCALE = 10_000n;

/** Scale `value / total` into an integer `1..10000` flex weight strictly in `bigint`. */
function computeFlexWeight(valueCents: bigint, totalCents: bigint): number {
  if (valueCents <= 0n || totalCents <= 0n) {
    return 0;
  }
  const scaled = (valueCents * FLEX_SCALE + totalCents / 2n) / totalCents;
  const clamped = scaled < 1n ? 1n : scaled > FLEX_SCALE ? FLEX_SCALE : scaled;
  return Number(clamped);
}

function buildHeaderSummary(
  incomeCents: bigint,
  expensesCents: bigint,
  surplusCents: bigint,
): { label: string; toneClass: string } {
  if (incomeCents <= 0n) {
    return { label: "Sin ingresos en el mes", toneClass: "text-muted-foreground" };
  }

  const exceeded = surplusCents < 0n;
  const pct = formatSharePercent(
    expensesCents,
    incomeCents,
    exceeded ? { limitPct: 100, kind: "exceeded" } : undefined,
  );
  return {
    label: `Gasto total ${pct} del ingreso`,
    toneClass: exceeded ? "font-medium text-expense" : "text-muted-foreground",
  };
}

function prepareDistribution(
  flow: ResolvedDashboardFlow,
  thresholds: DashboardThresholdStatus | null,
): PreparedDistribution {
  if (flow.mode === "unvalued_mixed") {
    return { kind: "unvalued" };
  }

  const expensesCents = flow.fixedCommittedCents + flow.variableCents;
  if (flow.incomeCents <= 0n && expensesCents <= 0n) {
    return { kind: "empty" };
  }

  const hasIncome = flow.incomeCents > 0n;
  const isDeficit = flow.surplusCents < 0n;
  // In surplus, segments sum to exact `incomeCents`; in deficit, bar splits total expenses only.
  const barTotalCents = !isDeficit && hasIncome ? flow.incomeCents : expensesCents;
  const shareBaseCents = hasIncome ? flow.incomeCents : expensesCents;
  const headerSummary = buildHeaderSummary(flow.incomeCents, expensesCents, flow.surplusCents);

  const fixedPct =
    thresholds?.fixedBadge ?? formatSharePercent(flow.fixedCommittedCents, shareBaseCents);
  const variablePct =
    thresholds?.variableBadge ?? formatSharePercent(flow.variableCents, shareBaseCents);
  const fixedAmount = formatCents(flow.fixedCommittedCents, flow.currency);
  const fixedBreakdown = `Fijos ${formatCents(flow.fixedPartCents, flow.currency)} · Cuotas ${formatCents(flow.installmentsPartCents, flow.currency)}`;
  // Variable expenses are ARS-only in the domain model, so keep `$` even in USD-only fallback.
  const variableAmount = formatCents(flow.variableCents, "ARS");

  const items: DistributionItem[] = [
    {
      key: "fixed",
      label: "Fijos y cuotas",
      flexWeight: computeFlexWeight(flow.fixedCommittedCents, barTotalCents),
      sharePct: fixedPct,
      barTooltip: `Fijos y cuotas: ${fixedAmount} (${fixedPct}) · ${fixedBreakdown}`,
      legendTooltip: thresholds?.fixedTitle
        ? `${thresholds.fixedTitle} · ${fixedBreakdown}`
        : fixedBreakdown,
      publicTooltip: thresholds?.fixedTitle ?? undefined,
      barClass: "bg-expense",
      dotClass: "bg-expense",
      pctClass: thresholds?.fixedExceeded ? "text-expense" : "text-foreground",
    },
    {
      key: "variable",
      label: "Gasto variable",
      flexWeight: computeFlexWeight(flow.variableCents, barTotalCents),
      sharePct: variablePct,
      barTooltip: `Gasto variable: ${variableAmount} (${variablePct})`,
      legendTooltip: thresholds?.variableTitle ?? undefined,
      publicTooltip: thresholds?.variableTitle ?? undefined,
      barClass: "bg-expense/45",
      dotClass: "bg-expense/45",
      pctClass: thresholds?.variableExceeded ? "text-expense" : "text-foreground",
    },
  ];

  // Include Ahorro/Déficit % only when income exists (without income, the deficit amount lives in the KPI above).
  if (hasIncome) {
    const savingsPct =
      thresholds?.savingsBadge ?? formatSharePercent(flow.surplusCents, flow.incomeCents);
    const savingsAmount = formatCents(flow.surplusCents, flow.currency);
    const savingsLabel = isDeficit ? "Déficit" : "Ahorro";
    items.push({
      key: "savings",
      label: savingsLabel,
      // Never draw a positive bar segment for a negative deficit.
      flexWeight: isDeficit ? 0 : computeFlexWeight(flow.surplusCents, barTotalCents),
      sharePct: savingsPct,
      barTooltip: `${savingsLabel}: ${savingsAmount} (${savingsPct})`,
      legendTooltip: thresholds?.savingsTitle ?? undefined,
      publicTooltip: thresholds?.savingsTitle ?? undefined,
      barClass: "bg-income",
      dotClass: isDeficit ? "border border-expense bg-expense/15" : "bg-income",
      pctClass: isDeficit
        ? "text-expense"
        : thresholds?.savingsMetGoal
          ? "text-income"
          : "text-foreground",
    });
  }

  const barSegments = items.filter((item) => item.flexWeight > 0);

  return {
    kind: "ready",
    items,
    barSegments,
    summaryLabel: headerSummary.label,
    summaryToneClass: headerSummary.toneClass,
  };
}

export function IncomeVsExpensesCard({
  flow,
  thresholds,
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
          <span>Cargando distribución de {monthLabel}…</span>
        </CardContent>
      </Card>
    );
  }

  // `DashboardPage` already renders a top alert banner when `summaryQuery.isError`.
  if (isError || !flow) {
    return null;
  }

  const distribution = prepareDistribution(flow, thresholds);

  return (
    <Card>
      <CardContent className="space-y-2.5 p-3 sm:px-4 sm:py-3.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-sans text-xs font-medium text-muted-foreground">
            Distribución del mes
          </h2>
          {distribution.kind === "ready" && (
            <span className={cn("text-xs tabular-nums", distribution.summaryToneClass)}>
              {distribution.summaryLabel}
            </span>
          )}
        </div>

        {distribution.kind === "unvalued" ? (
          <p className="text-xs text-muted-foreground">
            Sin cotización USD disponible para comparar ARS y USD en {monthLabel}.
          </p>
        ) : distribution.kind === "empty" ? (
          <p className="text-xs text-muted-foreground">
            Sin ingresos ni egresos registrados en {monthLabel}.
          </p>
        ) : (
          <div className="space-y-2.5">
            <div
              aria-hidden="true"
              className="flex h-3 w-full gap-0.5 overflow-hidden rounded-full bg-secondary"
            >
              {distribution.barSegments.map((segment) => (
                <div
                  key={segment.key}
                  title={masked ? segment.publicTooltip : segment.barTooltip}
                  className={cn(
                    "h-full min-w-1 transition-all duration-300 first:rounded-l-full last:rounded-r-full",
                    segment.barClass,
                  )}
                  style={{ flexGrow: segment.flexWeight, flexBasis: 0 }}
                />
              ))}
            </div>

            <ul
              aria-label={`Distribución porcentual de ${monthLabel}`}
              className="flex flex-wrap items-center gap-x-5 gap-y-1.5 text-xs"
            >
              {distribution.items.map((item) => (
                <li
                  key={item.key}
                  title={masked ? item.publicTooltip : item.legendTooltip}
                  className="inline-flex items-center gap-1.5"
                >
                  <span
                    className={cn("h-2 w-2 shrink-0 rounded-full", item.dotClass)}
                    aria-hidden="true"
                  />
                  <span className="text-muted-foreground">{item.label}</span>
                  <span className={cn("font-semibold tabular-nums", item.pctClass)}>
                    {item.sharePct}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
