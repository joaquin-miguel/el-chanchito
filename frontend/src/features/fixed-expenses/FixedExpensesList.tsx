import {
  CalendarClock,
  History,
  Loader2,
  Pencil,
  Repeat,
  Trash2,
  TrendingUp,
} from "lucide-react";

import {
  getVigenciaStatus,
  type FixedExpense,
  type VigenciaStatus,
} from "@/features/fixed-expenses/api";
import { PaymentMethodBadge } from "@/features/payment-methods";
import { Button } from "@/shared/components/ui/button";
import { Card, CardContent } from "@/shared/components/ui/card";
import { formatDisplayDate } from "@/shared/lib/dates";
import { formatMoney } from "@/shared/lib/money";

interface FixedExpensesListProps {
  items: readonly FixedExpense[];
  categoryNameById: ReadonlyMap<number, string>;
  paymentMethodLabelById: ReadonlyMap<number, string>;
  todayIso: string;
  isLoading: boolean;
  isError: boolean;
  mode: "monthly" | "all";
  monthLabel: string;
  hasActiveFilters: boolean;
  onUpdateAmount: (fixedExpense: FixedExpense) => void;
  onViewHistory?: (fixedExpense: FixedExpense) => void;
  onEdit: (fixedExpense: FixedExpense) => void;
  onDelete: (fixedExpense: FixedExpense) => void;
}

function formatVigenciaLabel(item: FixedExpense): string {
  if (item.vigente_hasta === null) {
    return `Desde ${formatDisplayDate(item.vigente_desde)}`;
  }
  return `${formatDisplayDate(item.vigente_desde)} – ${formatDisplayDate(item.vigente_hasta)}`;
}

function VigenciaStatusBadge({ status }: { status: VigenciaStatus }) {
  if (status === "active") {
    return (
      <span className="inline-flex rounded-md bg-accent px-2 py-0.5 text-xs font-medium text-accent-foreground">
        Vigente
      </span>
    );
  }
  if (status === "scheduled") {
    return (
      <span className="inline-flex rounded-md border border-primary/30 bg-primary/10 px-2 py-0.5 text-xs font-medium text-primary">
        Programado
      </span>
    );
  }
  return (
    <span className="inline-flex rounded-md bg-secondary px-2 py-0.5 text-xs font-medium text-muted-foreground">
      Finalizado
    </span>
  );
}

export function FixedExpensesList({
  items,
  categoryNameById,
  paymentMethodLabelById,
  todayIso,
  isLoading,
  isError,
  mode,
  monthLabel,
  hasActiveFilters,
  onUpdateAmount,
  onViewHistory,
  onEdit,
  onDelete,
}: FixedExpensesListProps) {
  if (isLoading) {
    return (
      <Card>
        <CardContent className="flex items-center justify-center gap-2 py-12 text-sm text-muted-foreground">
          <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
          <span>Cargando gastos fijos…</span>
        </CardContent>
      </Card>
    );
  }

  if (isError) {
    return (
      <Card>
        <CardContent className="py-10 text-center text-sm text-destructive">
          {mode === "monthly"
            ? `No se pudieron cargar los gastos fijos vigentes en ${monthLabel}.`
            : "No se pudieron cargar las vigencias registradas."}
        </CardContent>
      </Card>
    );
  }

  if (items.length === 0) {
    return (
      <Card>
        <CardContent className="flex flex-col items-center justify-center gap-2 py-12 text-center text-muted-foreground">
          {mode === "monthly" ? (
            <Repeat className="h-8 w-8 opacity-40" aria-hidden="true" />
          ) : (
            <CalendarClock className="h-8 w-8 opacity-40" aria-hidden="true" />
          )}
          <p className="text-sm">
            {hasActiveFilters
              ? "No hay gastos fijos que coincidan con los filtros aplicados."
              : mode === "monthly"
                ? `No hay gastos fijos vigentes en ${monthLabel}.`
                : "Todavía no registraste ningún gasto fijo."}
          </p>
        </CardContent>
      </Card>
    );
  }

  return (
    <>
      {/* Desktop table */}
      <Card className="hidden overflow-hidden md:block">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-border bg-secondary/60 text-xs font-medium text-muted-foreground">
              <tr>
                <th className="px-4 py-3">Concepto</th>
                <th className="px-4 py-3">Categoría</th>
                <th className="px-4 py-3">Vigencia</th>
                <th className="px-4 py-3">Estado</th>
                <th className="px-4 py-3 text-right">Monto</th>
                <th className="px-4 py-3 text-right">Acciones</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {items.map((item) => {
                const categoryName =
                  categoryNameById.get(item.categoria_id) ?? `#${item.categoria_id}`;
                const status = getVigenciaStatus(item, todayIso);
                // SCD2 amount versioning applies only to open-ended rows (`vigente_hasta === null`).
                const canUpdateAmount = item.vigente_hasta === null;

                return (
                  <tr
                    key={item.id_gasto_fijo}
                    className="transition-colors hover:bg-secondary/40"
                  >
                    <td className="max-w-xs truncate px-4 py-3 font-medium text-foreground">
                      {item.concepto}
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
                    <td className="whitespace-nowrap px-4 py-3 tabular-nums text-muted-foreground">
                      {formatVigenciaLabel(item)}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3">
                      <VigenciaStatusBadge status={status} />
                    </td>
                    <td
                      className={`whitespace-nowrap px-4 py-3 text-right font-semibold tabular-nums ${
                        item.moneda === "USD" ? "text-primary" : "text-foreground"
                      }`}
                    >
                      {formatMoney(item.monto, item.moneda)}
                    </td>
                    <td className="whitespace-nowrap px-4 py-2 text-right">
                      <div className="inline-flex items-center gap-1">
                        {canUpdateAmount && (
                          <Button
                            type="button"
                            variant="outline"
                            size="sm"
                            className="h-8 px-2.5 text-xs"
                            title="Actualizar monto (nueva vigencia)"
                            onClick={() => onUpdateAmount(item)}
                          >
                            <TrendingUp className="h-3.5 w-3.5" aria-hidden="true" />
                            <span>Actualizar monto</span>
                          </Button>
                        )}
                        {onViewHistory && (
                          <Button
                            type="button"
                            variant="ghost"
                            size="icon"
                            className="h-8 w-8 text-muted-foreground hover:text-foreground"
                            aria-label={`Ver historial de ${item.concepto}`}
                            title="Ver historial de precios"
                            onClick={() => onViewHistory(item)}
                          >
                            <History className="h-4 w-4" aria-hidden="true" />
                          </Button>
                        )}
                        <Button
                          type="button"
                          variant="ghost"
                          size="icon"
                          className="h-8 w-8"
                          aria-label="Editar gasto fijo"
                          title="Editar o dar de baja"
                          onClick={() => onEdit(item)}
                        >
                          <Pencil className="h-4 w-4" aria-hidden="true" />
                        </Button>
                        <Button
                          type="button"
                          variant="ghost"
                          size="icon"
                          className="h-8 w-8 text-muted-foreground hover:text-destructive"
                          aria-label="Eliminar gasto fijo"
                          title="Eliminar versión"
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

      {/* Mobile cards */}
      <div className="space-y-3 md:hidden">
        {items.map((item) => {
          const categoryName =
            categoryNameById.get(item.categoria_id) ?? `#${item.categoria_id}`;
          const status = getVigenciaStatus(item, todayIso);
          const canUpdateAmount = item.vigente_hasta === null;

          return (
            <Card key={item.id_gasto_fijo}>
              <CardContent className="p-4">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0 space-y-1.5">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="inline-flex rounded-md bg-secondary px-2 py-0.5 text-xs font-medium text-secondary-foreground">
                        {categoryName}
                      </span>
                      <PaymentMethodBadge
                        paymentMethodId={item.medio_pago_id}
                        labelById={paymentMethodLabelById}
                      />
                      <VigenciaStatusBadge status={status} />
                    </div>
                    <p className="truncate text-sm font-medium text-foreground">{item.concepto}</p>
                    <p className="text-xs tabular-nums text-muted-foreground">
                      {formatVigenciaLabel(item)}
                    </p>
                  </div>
                  <span
                    className={`shrink-0 text-base font-semibold tabular-nums ${
                      item.moneda === "USD" ? "text-primary" : "text-foreground"
                    }`}
                  >
                    {formatMoney(item.monto, item.moneda)}
                  </span>
                </div>

                <div className="mt-3 flex flex-wrap justify-end gap-2 border-t border-border pt-2.5">
                  {canUpdateAmount && (
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => onUpdateAmount(item)}
                    >
                      <TrendingUp className="h-3.5 w-3.5" aria-hidden="true" />
                      Actualizar monto
                    </Button>
                  )}
                  {onViewHistory && (
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      onClick={() => onViewHistory(item)}
                    >
                      <History className="h-3.5 w-3.5" aria-hidden="true" />
                      Historial
                    </Button>
                  )}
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
