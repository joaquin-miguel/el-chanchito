import { Loader2, Pencil, Trash2, Wallet } from "lucide-react";

import { INCOME_TYPE_LABELS, type Income } from "@/features/movements/api";
import { Button } from "@/shared/components/ui/button";
import { Card, CardContent } from "@/shared/components/ui/card";
import { formatDisplayDate, formatShortDisplayDate } from "@/shared/lib/dates";
import { formatMoney } from "@/shared/lib/money";

interface IncomesListProps {
  incomes: readonly Income[];
  isLoading: boolean;
  isError: boolean;
  monthLabel: string;
  hasActiveFilters: boolean;
  onEdit: (income: Income) => void;
  onDelete: (income: Income) => void;
}

export function IncomesList({
  incomes,
  isLoading,
  isError,
  monthLabel,
  hasActiveFilters,
  onEdit,
  onDelete,
}: IncomesListProps) {
  if (isLoading) {
    return (
      <Card>
        <CardContent className="flex items-center justify-center gap-2 py-12 text-sm text-muted-foreground">
          <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
          <span>Cargando ingresos…</span>
        </CardContent>
      </Card>
    );
  }

  if (isError) {
    return (
      <Card>
        <CardContent className="py-10 text-center text-sm text-destructive">
          No se pudieron cargar los ingresos de {monthLabel}.
        </CardContent>
      </Card>
    );
  }

  if (incomes.length === 0) {
    return (
      <Card>
        <CardContent className="flex flex-col items-center justify-center gap-2 py-12 text-center text-muted-foreground">
          <Wallet className="h-8 w-8 opacity-40" aria-hidden="true" />
          <p className="text-sm">
            {hasActiveFilters
              ? "No hay ingresos que coincidan con los filtros aplicados."
              : `No hay ingresos registrados en ${monthLabel}.`}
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
                <th className="px-4 py-3">Tipo</th>
                <th className="px-4 py-3">Concepto</th>
                <th className="px-4 py-3 text-right">Monto</th>
                <th className="px-4 py-3 text-right">Acciones</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {incomes.map((income) => (
                <tr key={income.id_ingreso} className="transition-colors hover:bg-secondary/40">
                  <td className="whitespace-nowrap px-4 py-3 tabular-nums text-muted-foreground">
                    {formatDisplayDate(income.fecha)}
                  </td>
                  <td className="whitespace-nowrap px-4 py-3">
                    <span className="inline-flex rounded-md bg-accent px-2 py-0.5 text-xs font-medium text-accent-foreground">
                      {INCOME_TYPE_LABELS[income.tipo]}
                    </span>
                  </td>
                  <td className="max-w-xs truncate px-4 py-3 text-foreground">{income.concepto}</td>
                  <td className="whitespace-nowrap px-4 py-3 text-right font-semibold tabular-nums text-primary">
                    {formatMoney(income.monto, income.moneda)}
                  </td>
                  <td className="whitespace-nowrap px-4 py-2 text-right">
                    <div className="inline-flex items-center gap-1">
                      <Button
                        type="button"
                        variant="ghost"
                        size="icon"
                        className="h-8 w-8"
                        aria-label="Editar ingreso"
                        onClick={() => onEdit(income)}
                      >
                        <Pencil className="h-4 w-4" aria-hidden="true" />
                      </Button>
                      <Button
                        type="button"
                        variant="ghost"
                        size="icon"
                        className="h-8 w-8 text-muted-foreground hover:text-destructive"
                        aria-label="Eliminar ingreso"
                        onClick={() => onDelete(income)}
                      >
                        <Trash2 className="h-4 w-4" aria-hidden="true" />
                      </Button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      {/* Mobile cards */}
      <div className="space-y-3 md:hidden">
        {incomes.map((income) => (
          <Card key={income.id_ingreso}>
            <CardContent className="p-4">
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0 space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="inline-flex rounded-md bg-accent px-2 py-0.5 text-xs font-medium text-accent-foreground">
                      {INCOME_TYPE_LABELS[income.tipo]}
                    </span>
                    <span className="text-xs text-muted-foreground">
                      {formatShortDisplayDate(income.fecha)}
                    </span>
                  </div>
                  <p className="truncate text-sm font-medium text-foreground">{income.concepto}</p>
                </div>
                <span className="shrink-0 text-base font-semibold tabular-nums text-primary">
                  {formatMoney(income.monto, income.moneda)}
                </span>
              </div>

              <div className="mt-3 flex justify-end gap-2 border-t border-border pt-2.5">
                <Button type="button" variant="ghost" size="sm" onClick={() => onEdit(income)}>
                  <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                  Editar
                </Button>
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  className="text-muted-foreground hover:text-destructive"
                  onClick={() => onDelete(income)}
                >
                  <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                  Eliminar
                </Button>
              </div>
            </CardContent>
          </Card>
        ))}
      </div>
    </>
  );
}
