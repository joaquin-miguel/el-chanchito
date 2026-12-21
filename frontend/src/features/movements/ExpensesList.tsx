import { Loader2, Pencil, Receipt, Trash2 } from "lucide-react";

import type { VariableExpense } from "@/features/movements/api";
import { PaymentMethodBadge } from "@/features/payment-methods";
import { Button } from "@/shared/components/ui/button";
import { Card, CardContent } from "@/shared/components/ui/card";
import { formatDisplayDate, formatShortDisplayDate } from "@/shared/lib/dates";
import { formatMoney } from "@/shared/lib/money";

interface ExpensesListProps {
  expenses: readonly VariableExpense[];
  categoryNameById: ReadonlyMap<number, string>;
  paymentMethodLabelById: ReadonlyMap<number, string>;
  isLoading: boolean;
  isError: boolean;
  monthLabel: string;
  hasActiveFilters: boolean;
  onEdit: (expense: VariableExpense) => void;
  onDelete: (expense: VariableExpense) => void;
}

export function ExpensesList({
  expenses,
  categoryNameById,
  paymentMethodLabelById,
  isLoading,
  isError,
  monthLabel,
  hasActiveFilters,
  onEdit,
  onDelete,
}: ExpensesListProps) {
  if (isLoading) {
    return (
      <Card>
        <CardContent className="flex items-center justify-center gap-2 py-12 text-sm text-muted-foreground">
          <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
          <span>Cargando gastos variables…</span>
        </CardContent>
      </Card>
    );
  }

  if (isError) {
    return (
      <Card>
        <CardContent className="py-10 text-center text-sm text-destructive">
          No se pudieron cargar los gastos variables de {monthLabel}.
        </CardContent>
      </Card>
    );
  }

  if (expenses.length === 0) {
    return (
      <Card>
        <CardContent className="flex flex-col items-center justify-center gap-2 py-12 text-center text-muted-foreground">
          <Receipt className="h-8 w-8 opacity-40" aria-hidden="true" />
          <p className="text-sm">
            {hasActiveFilters
              ? "No hay gastos que coincidan con los filtros aplicados."
              : `No hay gastos variables registrados en ${monthLabel}.`}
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
                <th className="px-4 py-3">Fecha</th>
                <th className="px-4 py-3">Categoría</th>
                <th className="px-4 py-3">Concepto</th>
                <th className="px-4 py-3 text-right">Monto</th>
                <th className="px-4 py-3 text-right">Acciones</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {expenses.map((expense) => {
                const categoryName =
                  categoryNameById.get(expense.categoria_id) ?? `#${expense.categoria_id}`;
                return (
                  <tr
                    key={expense.id_gasto_variable}
                    className="transition-colors hover:bg-secondary/40"
                  >
                    <td className="whitespace-nowrap px-4 py-3 tabular-nums text-muted-foreground">
                      {formatDisplayDate(expense.fecha)}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="inline-flex rounded-md bg-secondary px-2 py-0.5 text-xs font-medium text-secondary-foreground">
                          {categoryName}
                        </span>
                        <PaymentMethodBadge
                          paymentMethodId={expense.medio_pago_id}
                          labelById={paymentMethodLabelById}
                        />
                      </div>
                    </td>
                    <td className="max-w-xs truncate px-4 py-3 text-foreground">
                      {expense.concepto ?? (
                        <span className="text-muted-foreground">Sin concepto</span>
                      )}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-right font-semibold tabular-nums text-foreground">
                      {formatMoney(expense.monto, "ARS")}
                    </td>
                    <td className="whitespace-nowrap px-4 py-2 text-right">
                      <div className="inline-flex items-center gap-1">
                        <Button
                          type="button"
                          variant="ghost"
                          size="icon"
                          className="h-8 w-8"
                          aria-label="Editar gasto"
                          onClick={() => onEdit(expense)}
                        >
                          <Pencil className="h-4 w-4" aria-hidden="true" />
                        </Button>
                        <Button
                          type="button"
                          variant="ghost"
                          size="icon"
                          className="h-8 w-8 text-muted-foreground hover:text-destructive"
                          aria-label="Eliminar gasto"
                          onClick={() => onDelete(expense)}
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
        {expenses.map((expense) => {
          const categoryName =
            categoryNameById.get(expense.categoria_id) ?? `#${expense.categoria_id}`;
          return (
            <Card key={expense.id_gasto_variable}>
              <CardContent className="p-4">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0 space-y-1">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="inline-flex rounded-md bg-secondary px-2 py-0.5 text-xs font-medium text-secondary-foreground">
                        {categoryName}
                      </span>
                      <PaymentMethodBadge
                        paymentMethodId={expense.medio_pago_id}
                        labelById={paymentMethodLabelById}
                      />
                      <span className="text-xs text-muted-foreground">
                        {formatShortDisplayDate(expense.fecha)}
                      </span>
                    </div>
                    <p className="truncate text-sm text-foreground">
                      {expense.concepto ?? (
                        <span className="text-muted-foreground">Sin concepto</span>
                      )}
                    </p>
                  </div>
                  <span className="shrink-0 text-base font-semibold tabular-nums text-foreground">
                    {formatMoney(expense.monto, "ARS")}
                  </span>
                </div>

                <div className="mt-3 flex justify-end gap-2 border-t border-border pt-2.5">
                  <Button type="button" variant="ghost" size="sm" onClick={() => onEdit(expense)}>
                    <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                    Editar
                  </Button>
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    className="text-muted-foreground hover:text-destructive"
                    onClick={() => onDelete(expense)}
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
