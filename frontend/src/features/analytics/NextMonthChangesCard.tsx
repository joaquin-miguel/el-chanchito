import { ArrowDownRight, ArrowUpRight, Info, Loader2 } from "lucide-react";

import type {
  ForecastInstallmentChangeGroup,
  NextMonthChangesSummary,
} from "@/features/analytics/analytics-forecast";
import { absBigInt } from "@/features/analytics/chart-format";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/shared/components/ui/card";
import { formatCents, type CurrencyCode } from "@/shared/lib/money";
import { cn } from "@/shared/lib/utils";

interface NextMonthChangesCardProps {
  changes: NextMonthChangesSummary;
  displayCurrency: CurrencyCode;
  currentMonthLabel: string;
  nextMonthLabel: string;
  isLoading: boolean;
  isError: boolean;
}

function formatGroupTotal(
  group: ForecastInstallmentChangeGroup,
  displayCurrency: CurrencyCode,
  sign: "+" | "-",
): string {
  if (group.items.length === 0) {
    return formatCents(0n, displayCurrency);
  }
  if (group.displayTotalCents !== null) {
    return `${sign}${formatCents(group.displayTotalCents, displayCurrency)}`;
  }
  const parts: string[] = [];
  if (group.arsCents > 0n) parts.push(`${sign}${formatCents(group.arsCents, "ARS")}`);
  if (group.usdCents > 0n) parts.push(`${sign}${formatCents(group.usdCents, "USD")}`);
  return parts.join(" · ") || formatCents(0n, displayCurrency);
}

function formatNetBadge(
  changes: NextMonthChangesSummary,
  displayCurrency: CurrencyCode,
): { label: string; toneClass: string } {
  if (changes.starting.items.length === 0 && changes.ending.items.length === 0) {
    return { label: "Sin cambios en cuotas", toneClass: "bg-secondary text-muted-foreground" };
  }
  if (changes.netDisplayCents !== null) {
    if (changes.netDisplayCents === 0n) {
      return {
        label: `Impacto neto ${formatCents(0n, displayCurrency)}`,
        toneClass: "bg-secondary text-muted-foreground",
      };
    }
    const sign = changes.netDisplayCents > 0n ? "+" : "-";
    return {
      label: `Neto cuotas ${sign}${formatCents(absBigInt(changes.netDisplayCents), displayCurrency)}`,
      toneClass:
        changes.netDisplayCents > 0n
          ? "bg-expense/12 text-expense"
          : "bg-income/12 text-income",
    };
  }
  const parts: string[] = [];
  if (changes.netArsCents !== 0n) {
    const sign = changes.netArsCents > 0n ? "+" : "-";
    parts.push(`${sign}${formatCents(absBigInt(changes.netArsCents), "ARS")}`);
  }
  if (changes.netUsdCents !== 0n) {
    const sign = changes.netUsdCents > 0n ? "+" : "-";
    parts.push(`${sign}${formatCents(absBigInt(changes.netUsdCents), "USD")}`);
  }
  return {
    label: parts.length > 0 ? `Neto cuotas ${parts.join(" · ")}` : "Sin cambio neto",
    toneClass: "bg-secondary text-foreground",
  };
}

function ChangesColumn({
  title,
  emptyMessage,
  group,
  sign,
  displayCurrency,
  tone,
}: {
  title: string;
  emptyMessage: string;
  group: ForecastInstallmentChangeGroup;
  sign: "+" | "-";
  displayCurrency: CurrencyCode;
  tone: "expense" | "income";
}) {
  const Icon = tone === "expense" ? ArrowUpRight : ArrowDownRight;
  const totalLabel = formatGroupTotal(group, displayCurrency, sign);

  return (
    <div className="flex flex-col rounded-lg border border-border bg-secondary/20 p-3.5">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2 border-b border-border/70 pb-2.5">
        <div className="flex items-center gap-1.5">
          <Icon
            className={cn("h-4 w-4 shrink-0", tone === "expense" ? "text-expense" : "text-income")}
            aria-hidden="true"
          />
          <h3 className="font-sans text-sm font-medium text-foreground">{title}</h3>
          <span className="text-xs tabular-nums text-muted-foreground">({group.items.length})</span>
        </div>
        <span
          className={cn(
            "text-sm font-semibold tabular-nums",
            group.items.length === 0
              ? "text-muted-foreground"
              : tone === "expense"
                ? "text-expense"
                : "text-income",
          )}
        >
          {totalLabel}
        </span>
      </div>

      {group.items.length === 0 ? (
        <p className="py-4 text-center text-xs text-muted-foreground">{emptyMessage}</p>
      ) : (
        <ul className="divide-y divide-border/70">
          {group.items.map((item) => (
            <li key={item.id} className="flex items-center justify-between gap-3 py-2 first:pt-0 last:pb-0">
              <div className="min-w-0 space-y-0.5">
                <p className="truncate text-sm font-medium text-foreground">{item.concepto}</p>
                <p className="text-xs text-muted-foreground">{item.badgeLabel}</p>
              </div>
              <div className="shrink-0 text-right tabular-nums">
                <p
                  className={cn(
                    "text-sm font-semibold",
                    tone === "expense" ? "text-expense" : "text-income",
                  )}
                >
                  {sign}
                  {formatCents(item.nativeCents, item.moneda)}
                </p>
                {item.moneda !== displayCurrency && item.displayCents !== null && (
                  <p className="text-[11px] text-muted-foreground">
                    ≈ {formatCents(item.displayCents, displayCurrency)}
                  </p>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export function NextMonthChangesCard({
  changes,
  displayCurrency,
  currentMonthLabel,
  nextMonthLabel,
  isLoading,
  isError,
}: NextMonthChangesCardProps) {
  const netBadge = formatNetBadge(changes, displayCurrency);
  const fixedDelta = changes.fixedDeltaDisplayCents;

  return (
    <Card>
      <CardHeader className="flex flex-col gap-2 space-y-0 pb-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="space-y-1">
          <CardTitle className="text-base">Qué cambia el mes que viene</CardTitle>
          <CardDescription>
            Altas y bajas de cuotas entre {currentMonthLabel} y {nextMonthLabel}.
          </CardDescription>
        </div>

        {!isLoading && !isError && (
          <span
            className={cn(
              "inline-flex shrink-0 items-center self-start rounded-full px-2.5 py-1 text-xs font-medium tabular-nums",
              netBadge.toneClass,
            )}
          >
            {netBadge.label}
          </span>
        )}
      </CardHeader>

      <CardContent className="space-y-3">
        {isLoading ? (
          <div className="flex items-center justify-center gap-2 py-8 text-sm text-muted-foreground">
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            <span>Analizando cuotas que arrancan y terminan…</span>
          </div>
        ) : isError ? (
          <p className="py-6 text-center text-sm text-destructive">
            No se pudo cargar el detalle de cuotas del próximo mes.
          </p>
        ) : (
          <>
            <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
              <ChangesColumn
                title={`Arrancan en ${nextMonthLabel}`}
                emptyMessage={`Sin compras en cuotas que arranquen en ${nextMonthLabel}.`}
                group={changes.starting}
                sign="+"
                displayCurrency={displayCurrency}
                tone="expense"
              />
              <ChangesColumn
                title={`Terminan en ${currentMonthLabel} y se liberan`}
                emptyMessage={`Ninguna compra en cuotas termina en ${currentMonthLabel}.`}
                group={changes.ending}
                sign="-"
                displayCurrency={displayCurrency}
                tone="income"
              />
            </div>

            {fixedDelta !== null && fixedDelta !== 0n && (
              <p className="flex items-start gap-1.5 text-xs text-muted-foreground">
                <Info className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                <span>
                  Además, los gastos fijos varían en{" "}
                  <strong
                    className={cn(
                      "font-medium tabular-nums",
                      fixedDelta > 0n ? "text-expense" : "text-income",
                    )}
                  >
                    {fixedDelta > 0n ? "+" : "-"}
                    {formatCents(absBigInt(fixedDelta), displayCurrency)}
                  </strong>{" "}
                  en {nextMonthLabel} por vigencias programadas.
                </span>
              </p>
            )}
          </>
        )}
      </CardContent>
    </Card>
  );
}
