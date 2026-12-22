import type { ReactNode } from "react";
import { Banknote, CircleDashed, CreditCard, Landmark, Pencil } from "lucide-react";

import {
  formatStatementAmount,
  PAYMENT_METHOD_TYPE_LABELS,
  type PaymentMethodSummaryItem,
  type PaymentMethodType,
  type UnassignedPaymentSummary,
} from "@/features/payment-methods/api";
import { Button } from "@/shared/components/ui/button";
import { formatCents, formatPercentageDisplay, parseAmountToCents } from "@/shared/lib/money";
import { cn } from "@/shared/lib/utils";

const TYPE_ICON: Record<PaymentMethodType, typeof CreditCard> = {
  credito: CreditCard,
  debito: CreditCard,
  transferencia: Landmark,
  efectivo: Banknote,
};

const TYPE_ICON_BADGE_CLASS: Record<PaymentMethodType, string> = {
  credito: "bg-primary text-primary-foreground",
  debito: "bg-accent text-accent-foreground",
  transferencia: "bg-secondary text-secondary-foreground",
  efectivo: "bg-secondary text-secondary-foreground",
};

type StatementBreakdown = Pick<
  UnassignedPaymentSummary,
  | "gastos_variables_ars"
  | "gastos_fijos_ars"
  | "gastos_fijos_usd"
  | "cuotas_ars"
  | "cuotas_usd"
  | "total_ars"
  | "total_usd"
  | "total_ars_eq"
  | "porcentaje"
  | "cantidad_variables"
  | "cantidad_fijos"
  | "cantidad_cuotas"
>;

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

interface StatementCardShellProps {
  header: ReactNode;
  breakdown: StatementBreakdown;
  isSelected: boolean;
  hasActiveSelection: boolean;
  dashed?: boolean;
  onToggleSelect: () => void;
}

function StatementCardShell({
  header,
  breakdown,
  isSelected,
  hasActiveSelection,
  dashed = false,
  onToggleSelect,
}: StatementCardShellProps) {
  const amount = formatStatementAmount(
    breakdown.total_ars,
    breakdown.total_usd,
    breakdown.total_ars_eq,
  );
  const shareLabel = breakdown.porcentaje !== null ? formatPercentageDisplay(breakdown.porcentaje) : "—";

  return (
    <button
      type="button"
      aria-pressed={isSelected}
      onClick={onToggleSelect}
      className={cn(
        "flex h-full w-full cursor-pointer flex-col justify-between gap-4 rounded-xl border bg-card p-4 text-left shadow-xs transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
        dashed && "border-dashed",
        isSelected
          ? "border-ring bg-accent/25 ring-2 ring-ring/35"
          : "border-border hover:border-ring/50 hover:bg-secondary/20",
        hasActiveSelection && !isSelected && "opacity-65 hover:opacity-100",
      )}
    >
      {header}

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
              breakdown.porcentaje !== null
                ? "Participación en el total de egresos del mes"
                : "No se puede calcular el porcentaje sin cotización USD"
            }
            className="shrink-0 rounded-full bg-secondary px-2 py-0.5 text-xs font-medium tabular-nums text-secondary-foreground"
          >
            {shareLabel}
          </span>
        </div>
        {amount.secondary && (
          <p className="truncate text-xs tabular-nums text-muted-foreground">{amount.secondary}</p>
        )}
      </div>

      <div className="grid grid-cols-3 gap-2 rounded-lg bg-secondary/50 p-2.5">
        <BreakdownCell
          label="Variables"
          count={breakdown.cantidad_variables}
          ars={breakdown.gastos_variables_ars}
        />
        <BreakdownCell
          label="Fijos"
          count={breakdown.cantidad_fijos}
          ars={breakdown.gastos_fijos_ars}
          usd={breakdown.gastos_fijos_usd}
        />
        <BreakdownCell
          label="Cuotas"
          count={breakdown.cantidad_cuotas}
          ars={breakdown.cuotas_ars}
          usd={breakdown.cuotas_usd}
        />
      </div>
    </button>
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

  return (
    <div className="relative h-full">
      <StatementCardShell
        breakdown={item}
        isSelected={isSelected}
        hasActiveSelection={hasActiveSelection}
        onToggleSelect={onToggleSelect}
        header={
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
        }
      />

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

interface UnassignedSummaryCardProps {
  summary: UnassignedPaymentSummary;
  isSelected: boolean;
  hasActiveSelection: boolean;
  onToggleSelect: () => void;
}

export function UnassignedSummaryCard({
  summary,
  isSelected,
  hasActiveSelection,
  onToggleSelect,
}: UnassignedSummaryCardProps) {
  return (
    <StatementCardShell
      breakdown={summary}
      isSelected={isSelected}
      hasActiveSelection={hasActiveSelection}
      dashed
      onToggleSelect={onToggleSelect}
      header={
        <div className="flex items-start gap-3">
          <span className="mt-0.5 inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-secondary text-muted-foreground">
            <CircleDashed className="h-4 w-4" aria-hidden="true" />
          </span>
          <div className="min-w-0 flex-1 space-y-0.5">
            <span className="block truncate font-display text-sm font-semibold text-foreground">
              Sin medio asignado
            </span>
            <p className="text-xs text-muted-foreground">
              Gastos sin tarjeta o cuenta etiquetada
            </p>
          </div>
        </div>
      }
    />
  );
}
