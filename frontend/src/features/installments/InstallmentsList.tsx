import { CalendarRange, CreditCard, Loader2, Pencil, Trash2 } from "lucide-react";

import {
  FINANCING_MODE_LABELS,
  INSTALLMENT_STATUS_LABELS,
  type Installment,
  type InstallmentStatus,
} from "@/features/installments/api";
import { PaymentMethodBadge } from "@/features/payment-methods";
import { Button } from "@/shared/components/ui/button";
import { Card, CardContent } from "@/shared/components/ui/card";
import { formatShortIsoMonthLabel } from "@/shared/lib/dates";
import { formatMoney, formatPercentageDisplay } from "@/shared/lib/money";

interface InstallmentsListProps {
  items: readonly Installment[];
  categoryNameById: ReadonlyMap<number, string>;
  paymentMethodLabelById: ReadonlyMap<number, string>;
  isLoading: boolean;
  isError: boolean;
  mode: "active" | "all";
  monthLabel: string;
  hasActiveFilters: boolean;
  onViewSchedule: (installment: Installment) => void;
  onEdit: (installment: Installment) => void;
  onDelete: (installment: Installment) => void;
}

const STATUS_BADGE_CLASSES: Record<InstallmentStatus, string> = {
  active: "bg-accent text-accent-foreground",
  scheduled: "border border-primary/30 bg-primary/10 text-primary",
  finished: "bg-secondary text-muted-foreground",
};

function formatMeta(item: Installment): string {
  const mode =
    item.financing_mode === "interest_rate"
      ? `${FINANCING_MODE_LABELS[item.financing_mode]} (${formatPercentageDisplay(item.tasa_interes_pct)})`
      : FINANCING_MODE_LABELS[item.financing_mode];
  const first = formatShortIsoMonthLabel(item.mes_primera_cuota);
  const last = formatShortIsoMonthLabel(item.mes_ultima_cuota);
  const range = first === last ? first : `${first} – ${last}`;
  return `${mode} · ${range}`;
}

function ProgressCell({ item }: { item: Installment }) {
  const pct = Math.round((item.cuotas_pagadas / item.cant_cuotas) * 100);
  const label =
    item.cuota_actual !== null
      ? `Cuota ${item.cuota_actual}/${item.cant_cuotas}`
      : `${item.cuotas_pagadas}/${item.cant_cuotas}`;

  return (
    <div className="min-w-28 space-y-1">
      <div className="flex items-center justify-between gap-2 text-xs tabular-nums">
        <span className="font-medium text-foreground">{label}</span>
        <span className="text-muted-foreground">{pct}%</span>
      </div>
      <div className="h-1.5 w-full overflow-hidden rounded-full bg-secondary">
        <div className="h-full rounded-full bg-primary" style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

export function InstallmentsList({
  items,
  categoryNameById,
  paymentMethodLabelById,
  isLoading,
  isError,
  mode,
  monthLabel,
  hasActiveFilters,
  onViewSchedule,
  onEdit,
  onDelete,
}: InstallmentsListProps) {
  if (isLoading) {
    return (
      <Card>
        <CardContent className="flex items-center justify-center gap-2 py-12 text-sm text-muted-foreground">
          <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
          <span>Cargando compras en cuotas…</span>
        </CardContent>
      </Card>
    );
  }

  if (isError) {
    return (
      <Card>
        <CardContent className="py-10 text-center text-sm text-destructive">
          No se pudieron cargar las compras en cuotas.
        </CardContent>
      </Card>
    );
  }

  if (items.length === 0) {
    return (
      <Card>
        <CardContent className="flex flex-col items-center justify-center gap-2 py-12 text-center text-muted-foreground">
          <CreditCard className="h-8 w-8 opacity-40" aria-hidden="true" />
          <p className="text-sm">
            {hasActiveFilters
              ? "No hay compras que coincidan con los filtros."
              : mode === "active"
                ? `No tenés cuotas activas en ${monthLabel}.`
                : "Todavía no registraste ninguna compra en cuotas."}
          </p>
        </CardContent>
      </Card>
    );
  }

  return (
    <>
      <Card className="hidden overflow-hidden md:block">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-border bg-secondary/60 text-xs font-medium text-muted-foreground">
              <tr>
                <th className="px-4 py-3">Concepto</th>
                <th className="px-4 py-3">Categoría</th>
                <th className="px-4 py-3">Progreso</th>
                <th className="px-4 py-3">Estado</th>
                <th className="px-4 py-3 text-right">Cuota mes</th>
                <th className="px-4 py-3 text-right">Restante / Total</th>
                <th className="px-4 py-3 text-right">Acciones</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {items.map((item) => {
                const categoryName =
                  categoryNameById.get(item.categoria_id) ?? `#${item.categoria_id}`;
                return (
                  <tr key={item.id_cuota} className="transition-colors hover:bg-secondary/40">
                    <td className="max-w-xs px-4 py-3">
                      <p className="truncate font-medium text-foreground">{item.concepto}</p>
                      <p className="text-xs text-muted-foreground">{formatMeta(item)}</p>
                    </td>
                    <td className="whitespace-nowrap px-4 py-3">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="inline-flex rounded-md bg-secondary px-2 py-0.5 text-xs font-medium text-secondary-foreground">
                          {categoryName}
                        </span>
                        <PaymentMethodBadge
                          paymentMethodId={item.medio_pago_id}
                          labelById={paymentMethodLabelById}
                        />
                      </div>
                    </td>
                    <td className="px-4 py-3">
                      <ProgressCell item={item} />
                    </td>
                    <td className="whitespace-nowrap px-4 py-3">
                      <span
                        className={`inline-flex rounded-md px-2 py-0.5 text-xs font-medium ${STATUS_BADGE_CLASSES[item.status]}`}
                      >
                        {INSTALLMENT_STATUS_LABELS[item.status]}
                      </span>
                    </td>
                    <td
                      className={`whitespace-nowrap px-4 py-3 text-right font-semibold tabular-nums ${
                        item.moneda === "USD" ? "text-primary" : "text-foreground"
                      }`}
                    >
                      {item.monto_cuota_actual !== null
                        ? formatMoney(item.monto_cuota_actual, item.moneda)
                        : "—"}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-right tabular-nums">
                      <p className="font-medium text-foreground">
                        {formatMoney(item.monto_restante, item.moneda)}
                      </p>
                      <p className="text-xs text-muted-foreground">
                        de {formatMoney(item.total_financiado, item.moneda)}
                      </p>
                    </td>
                    <td className="whitespace-nowrap px-4 py-2 text-right">
                      <div className="inline-flex items-center gap-1">
                        <Button
                          type="button"
                          variant="ghost"
                          size="icon"
                          className="h-8 w-8 text-muted-foreground hover:text-foreground"
                          aria-label={`Ver cronograma de ${item.concepto}`}
                          onClick={() => onViewSchedule(item)}
                        >
                          <CalendarRange className="h-4 w-4" aria-hidden="true" />
                        </Button>
                        <Button
                          type="button"
                          variant="ghost"
                          size="icon"
                          className="h-8 w-8"
                          aria-label={`Editar ${item.concepto}`}
                          onClick={() => onEdit(item)}
                        >
                          <Pencil className="h-4 w-4" aria-hidden="true" />
                        </Button>
                        <Button
                          type="button"
                          variant="ghost"
                          size="icon"
                          className="h-8 w-8 text-muted-foreground hover:text-destructive"
                          aria-label={`Eliminar ${item.concepto}`}
                          onClick={() => onDelete(item)}
                        >
                          <Trash2 className="h-4 w-4" aria-hidden="true" />
                        </Button>
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Card>

      <div className="space-y-3 md:hidden">
        {items.map((item) => {
          const categoryName =
            categoryNameById.get(item.categoria_id) ?? `#${item.categoria_id}`;
          return (
            <Card key={item.id_cuota}>
              <CardContent className="space-y-3 p-4">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0 space-y-1">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="inline-flex rounded-md bg-secondary px-2 py-0.5 text-xs font-medium text-secondary-foreground">
                        {categoryName}
                      </span>
                      <PaymentMethodBadge
                        paymentMethodId={item.medio_pago_id}
                        labelById={paymentMethodLabelById}
                      />
                      <span
                        className={`inline-flex rounded-md px-2 py-0.5 text-xs font-medium ${STATUS_BADGE_CLASSES[item.status]}`}
                      >
                        {INSTALLMENT_STATUS_LABELS[item.status]}
                      </span>
                    </div>
                    <p className="truncate text-sm font-medium text-foreground">{item.concepto}</p>
                    <p className="text-xs text-muted-foreground">{formatMeta(item)}</p>
                  </div>
                  <span
                    className={`shrink-0 text-base font-semibold tabular-nums ${
                      item.moneda === "USD" ? "text-primary" : "text-foreground"
                    }`}
                  >
                    {item.monto_cuota_actual !== null
                      ? formatMoney(item.monto_cuota_actual, item.moneda)
                      : "—"}
                  </span>
                </div>

                <ProgressCell item={item} />

                <div className="flex items-center justify-between text-xs tabular-nums text-muted-foreground">
                  <span>Restante: {formatMoney(item.monto_restante, item.moneda)}</span>
                  <span>Total: {formatMoney(item.total_financiado, item.moneda)}</span>
                </div>

                <div className="flex justify-end gap-2 border-t border-border pt-2.5">
                  <Button type="button" variant="outline" size="sm" onClick={() => onViewSchedule(item)}>
                    <CalendarRange className="h-3.5 w-3.5" aria-hidden="true" />
                    Cronograma
                  </Button>
                  <Button type="button" variant="ghost" size="sm" onClick={() => onEdit(item)}>
                    <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                    Editar
                  </Button>
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    className="text-muted-foreground hover:text-destructive"
                    onClick={() => onDelete(item)}
                  >
                    <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                    Eliminar
                  </Button>
                </div>
              </CardContent>
            </Card>
          );
        })}
      </div>
    </>
  );
}
