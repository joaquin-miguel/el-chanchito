import { Banknote, CreditCard, Pencil } from "lucide-react";

import {
  formatStatementAmount,
  PAYMENT_METHOD_TYPE_LABELS,
  type PaymentMethodSummaryItem,
  type PaymentMethodType,
} from "@/features/payment-methods/api";
import { Button } from "@/shared/components/ui/button";
import { formatCents, formatPercentageDisplay, parseAmountToCents } from "@/shared/lib/money";
import { cn } from "@/shared/lib/utils";

const TYPE_ICON: Record<PaymentMethodType, typeof CreditCard> = {
  credito: CreditCard,
  debito: CreditCard,
  efectivo: Banknote,
};

const TYPE_ICON_BADGE_CLASS: Record<PaymentMethodType, string> = {
  credito: "bg-primary text-primary-foreground",
  debito: "bg-accent text-accent-foreground",
  efectivo: "bg-secondary text-secondary-foreground",
};

function BreakdownCell({
  label,
  count,
  ars,
  usd = "0",
}: {
  label: string;
  count: number;
  ars: string;
  usd?: string;
}) {
  const arsCents = parseAmountToCents(ars);
  const usdCents = parseAmountToCents(usd);

  return (
    <div className="min-w-0 space-y-0.5">
      <p className="truncate text-[11px] text-muted-foreground">
        {label}
        {count > 0 ? ` (${count})` : ""}
      </p>
      {arsCents === 0n && usdCents === 0n ? (
        <p className="truncate text-xs font-medium tabular-nums text-muted-foreground">$ 0,00</p>
      ) : arsCents > 0n ? (
        <>
          <p className="truncate text-xs font-medium tabular-nums text-foreground">
            {formatCents(arsCents, "ARS")}
          </p>
          {usdCents > 0n && (
            <p className="truncate text-[11px] font-medium tabular-nums text-primary">
              + {formatCents(usdCents, "USD")}
            </p>
          )}
        </>
      ) : (
        <p className="truncate text-xs font-medium tabular-nums text-primary">
          {formatCents(usdCents, "USD")}
        </p>
      )}
    </div>
  );
}

interface PaymentMethodSummaryCardProps {
  item: PaymentMethodSummaryItem;
  isSelected: boolean;
  hasActiveSelection: boolean;
  onToggleSelect: () => void;
  onEdit?: () => void;
}

export function PaymentMethodSummaryCard({
  item,
  isSelected,
  hasActiveSelection,
  onToggleSelect,
  onEdit,
}: PaymentMethodSummaryCardProps) {
  const Icon = TYPE_ICON[item.tipo];
  const billingParts: string[] = [];
  if (item.dia_cierre !== null) billingParts.push(`Cierre día ${item.dia_cierre}`);
  if (item.dia_vencimiento !== null) billingParts.push(`Vto. día ${item.dia_vencimiento}`);

  const amount = formatStatementAmount(item.total_ars, item.total_usd, item.total_ars_eq);
  const shareLabel = item.porcentaje !== null ? formatPercentageDisplay(item.porcentaje) : "—";
  const hasOnePayment =
    item.cantidad_variables > 0 || parseAmountToCents(item.gastos_variables_ars) > 0n;

  return (
    <div className="relative h-full">
      <button
        type="button"
        aria-pressed={isSelected}
        onClick={onToggleSelect}
        className={cn(
          "flex h-full w-full cursor-pointer flex-col justify-between gap-4 rounded-xl border bg-card p-4 text-left shadow-xs transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
          isSelected
            ? "border-ring bg-accent/25 ring-2 ring-ring/35"
            : "border-border hover:border-ring/50 hover:bg-secondary/20",
          hasActiveSelection && !isSelected && "opacity-65 hover:opacity-100",
        )}
      >
        <div className={cn("flex items-start gap-3", onEdit && "pr-9")}>
          <span
            className={cn(
              "mt-0.5 inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-lg",
              TYPE_ICON_BADGE_CLASS[item.tipo],
            )}
          >
            <Icon className="h-4 w-4" aria-hidden="true" />
          </span>
          <div className="min-w-0 flex-1 space-y-0.5">
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="block truncate font-display text-sm font-semibold text-foreground">
                {item.nombre}
              </span>
              {!item.activo && (
                <span className="rounded bg-secondary px-1.5 py-0.5 text-[10px] font-medium text-muted-foreground">
                  Inactivo
                </span>
              )}
            </div>
            <p className="truncate text-xs tabular-nums text-muted-foreground">
              {PAYMENT_METHOD_TYPE_LABELS[item.tipo]}
              {item.ultimos_digitos ? ` · •••• ${item.ultimos_digitos}` : ""}
            </p>
            {billingParts.length > 0 && (
              <p className="truncate text-[11px] tabular-nums text-muted-foreground">
                {billingParts.join(" · ")}
              </p>
            )}
          </div>
        </div>

        <div className="space-y-1">
          <div className="flex items-baseline justify-between gap-2">
            <p
              className={cn(
                "text-2xl font-semibold tracking-tight tabular-nums",
                amount.isUsdOnly ? "text-primary" : "text-foreground",
              )}
            >
              {amount.primary}
            </p>
            <span
              title={
                item.porcentaje !== null
                  ? "Participación en el total de egresos del mes"
                  : "No se puede calcular el porcentaje sin cotización USD"
              }
              className="shrink-0 rounded-full bg-secondary px-2 py-0.5 text-xs font-medium tabular-nums text-secondary-foreground"
            >
              {shareLabel}
            </span>
          </div>
          {amount.secondary && (
            <p className="truncate text-xs tabular-nums text-muted-foreground">
              {amount.secondary}
            </p>
          )}
        </div>

        {/* Credit cards show Fijos + Cuotas cleanly, surfacing "1 pago" only when variable charges exist. */}
        <div
          className={cn(
            "grid gap-2 rounded-lg bg-secondary/50 p-2.5",
            hasOnePayment ? "grid-cols-3" : "grid-cols-2",
          )}
        >
          <BreakdownCell
            label="Fijos"
            count={item.cantidad_fijos}
            ars={item.gastos_fijos_ars}
            usd={item.gastos_fijos_usd}
          />
          <BreakdownCell
            label="Cuotas"
            count={item.cantidad_cuotas}
            ars={item.cuotas_ars}
            usd={item.cuotas_usd}
          />
          {hasOnePayment && (
            <BreakdownCell
              label="1 pago"
              count={item.cantidad_variables}
              ars={item.gastos_variables_ars}
            />
          )}
        </div>
      </button>

      {onEdit && (
        <Button
          type="button"
          variant="ghost"
          size="icon"
          className="absolute top-3 right-3 z-10 h-8 w-8 text-muted-foreground hover:text-foreground"
          aria-label={`Editar ${item.nombre}`}
          title="Editar medio de pago"
          onClick={onEdit}
        >
          <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
        </Button>
      )}
    </div>
  );
}
