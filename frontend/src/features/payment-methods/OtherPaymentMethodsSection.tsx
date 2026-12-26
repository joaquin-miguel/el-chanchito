import { useState } from "react";
import { Banknote, ChevronDown, CircleDashed, CreditCard, Pencil } from "lucide-react";

import {
  formatStatementAmount,
  PAYMENT_METHOD_TYPE_LABELS,
  type PaymentMethod,
  type PaymentMethodSummaryItem,
  type UnassignedPaymentSummary,
} from "@/features/payment-methods/api";
import { Button } from "@/shared/components/ui/button";
import { formatCents, parseAmountToCents } from "@/shared/lib/money";
import { cn } from "@/shared/lib/utils";

interface OtherPaymentMethodsSectionProps {
  items: readonly PaymentMethodSummaryItem[];
  unassigned: UnassignedPaymentSummary | null;
  monthLabel: string;
  onEdit: (method: PaymentMethod) => void;
}

type CompactBreakdownSource = Pick<
  UnassignedPaymentSummary,
  "gastos_variables_ars" | "gastos_fijos_ars" | "gastos_fijos_usd" | "cuotas_ars" | "cuotas_usd"
>;

function formatCompactPart(ars: string, usd = "0"): string | null {
  const arsCents = parseAmountToCents(ars);
  const usdCents = parseAmountToCents(usd);
  if (arsCents === 0n && usdCents === 0n) {
    return null;
  }
  if (arsCents > 0n && usdCents > 0n) {
    return `${formatCents(arsCents, "ARS")} + ${formatCents(usdCents, "USD")}`;
  }
  return usdCents > 0n ? formatCents(usdCents, "USD") : formatCents(arsCents, "ARS");
}

function buildCompactBreakdown(source: CompactBreakdownSource): string {
  const parts: string[] = [];
  const vars = formatCompactPart(source.gastos_variables_ars);
  if (vars) {
    parts.push(`Variables ${vars}`);
  }
  const fixed = formatCompactPart(source.gastos_fijos_ars, source.gastos_fijos_usd);
  if (fixed) {
    parts.push(`Fijos ${fixed}`);
  }
  const inst = formatCompactPart(source.cuotas_ars, source.cuotas_usd);
  if (inst) {
    parts.push(`Cuotas ${inst}`);
  }
  return parts.length > 0 ? parts.join(" · ") : "Sin consumos en este mes";
}

/**
 * Collapsible secondary section for debit, cash, and unassigned expenses so credit cards stay the
 * visual focus while keeping full catalog editing accessible in `/cards`.
 */
export function OtherPaymentMethodsSection({
  items,
  unassigned,
  monthLabel,
  onEdit,
}: OtherPaymentMethodsSectionProps) {
  const [isExpanded, setIsExpanded] = useState(false);

  if (items.length === 0 && unassigned === null) {
    return null;
  }

  const unassignedAmount = unassigned
    ? formatStatementAmount(unassigned.total_ars, unassigned.total_usd, unassigned.total_ars_eq)
    : null;

  const headerLabel =
    items.length > 0
      ? `Otros medios de pago (Débito y efectivo · ${items.length}${unassigned ? " + sin asignar" : ""})`
      : `Gastos sin medio asignado en ${monthLabel}`;

  return (
    <div className="rounded-lg border border-border/70 bg-secondary/35 px-3.5 py-1.5">
      <button
        type="button"
        aria-expanded={isExpanded}
        onClick={() => setIsExpanded((prev) => !prev)}
        className="flex min-h-11 w-full cursor-pointer items-center justify-between gap-2 text-left text-xs font-medium text-muted-foreground transition-colors hover:text-foreground sm:min-h-9"
      >
        <span>
          {headerLabel} — consultá sus totales o editalos sin salir de Tarjetas
        </span>
        <ChevronDown
          className={cn("h-4 w-4 shrink-0 transition-transform", isExpanded && "rotate-180")}
          aria-hidden="true"
        />
      </button>

      {isExpanded && (
        <ul
          className="mt-1.5 space-y-2 border-t border-border/70 pt-3 pb-2"
          aria-label="Otros medios de pago"
        >
          {items.map((item) => {
            const Icon = item.tipo === "efectivo" ? Banknote : CreditCard;
            const amount = formatStatementAmount(
              item.total_ars,
              item.total_usd,
              item.total_ars_eq,
            );
            const breakdownText = buildCompactBreakdown(item);

            return (
              <li
                key={item.id_medio_pago}
                className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-border/70 bg-card px-3 py-2.5"
              >
                <div className="flex min-w-0 flex-1 items-start gap-2.5">
                  <span
                    className={cn(
                      "mt-0.5 inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-md",
                      item.tipo === "debito"
                        ? "bg-accent text-accent-foreground"
                        : "bg-secondary text-secondary-foreground",
                    )}
                  >
                    <Icon className="h-3.5 w-3.5" aria-hidden="true" />
                  </span>
                  <div className="min-w-0 flex-1 space-y-0.5">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <p className="truncate text-sm font-medium text-foreground">{item.nombre}</p>
                      <span className="text-xs tabular-nums text-muted-foreground">
                        {PAYMENT_METHOD_TYPE_LABELS[item.tipo]}
                        {item.ultimos_digitos ? ` · •••• ${item.ultimos_digitos}` : ""}
                      </span>
                      {!item.activo && (
                        <span className="rounded bg-secondary px-1.5 py-0.5 text-[10px] font-medium text-muted-foreground">
                          Inactivo
                        </span>
                      )}
                    </div>
                    <p className="truncate text-xs tabular-nums text-muted-foreground">
                      {breakdownText}
                    </p>
                  </div>
                </div>

                <div className="flex shrink-0 items-center gap-2">
                  <div className="text-right tabular-nums">
                    <p
                      className={cn(
                        "text-sm font-semibold",
                        amount.isUsdOnly ? "text-primary" : "text-foreground",
                      )}
                    >
                      {amount.primary}
                    </p>
                    {amount.secondary && (
                      <p className="text-[11px] text-muted-foreground">{amount.secondary}</p>
                    )}
                  </div>
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    aria-label={`Editar ${item.nombre}`}
                    onClick={() => onEdit(item)}
                    className="min-h-11 min-w-11 px-2.5 text-xs text-muted-foreground hover:text-foreground sm:min-h-9 sm:min-w-0"
                  >
                    <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                    <span className="hidden sm:inline">Editar</span>
                  </Button>
                </div>
              </li>
            );
          })}

          {unassigned && unassignedAmount && (
            <li className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-dashed border-border/80 bg-card/70 px-3 py-2.5">
              <div className="flex min-w-0 flex-1 items-start gap-2.5">
                <span className="mt-0.5 inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-secondary text-muted-foreground">
                  <CircleDashed className="h-3.5 w-3.5" aria-hidden="true" />
                </span>
                <div className="min-w-0 flex-1 space-y-0.5">
                  <p className="truncate text-sm font-medium text-foreground">Sin medio asignado</p>
                  <p className="truncate text-xs tabular-nums text-muted-foreground">
                    {buildCompactBreakdown(unassigned)}
                  </p>
                </div>
              </div>

              <div className="text-right tabular-nums">
                <p
                  className={cn(
                    "text-sm font-semibold",
                    unassignedAmount.isUsdOnly ? "text-primary" : "text-foreground",
                  )}
                >
                  {unassignedAmount.primary}
                </p>
                {unassignedAmount.secondary && (
                  <p className="text-[11px] text-muted-foreground">{unassignedAmount.secondary}</p>
                )}
              </div>
            </li>
          )}
        </ul>
      )}
    </div>
  );
}
