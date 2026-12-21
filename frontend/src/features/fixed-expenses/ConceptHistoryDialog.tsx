import { AlertCircle, History, Loader2, Pencil, Trash2, TrendingUp } from "lucide-react";

import {
  getVigenciaStatus,
  type FixedExpense,
  type VigenciaStatus,
} from "@/features/fixed-expenses/api";
import { PaymentMethodBadge } from "@/features/payment-methods";
import { Button } from "@/shared/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/shared/components/ui/dialog";
import { formatDisplayDate } from "@/shared/lib/dates";
import { formatMoney } from "@/shared/lib/money";
import { cn } from "@/shared/lib/utils";

interface ConceptHistoryDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  concepto: string | null;
  versions: readonly FixedExpense[];
  categoryNameById: ReadonlyMap<number, string>;
  paymentMethodLabelById: ReadonlyMap<number, string>;
  todayIso: string;
  isLoading: boolean;
  isError: boolean;
  onUpdateAmount: (fixedExpense: FixedExpense) => void;
  onEdit: (fixedExpense: FixedExpense) => void;
  onDelete: (fixedExpense: FixedExpense) => void;
}

function StatusPill({ status }: { status: VigenciaStatus }) {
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

function formatRange(item: FixedExpense): string {
  if (item.vigente_hasta === null) {
    return `Desde ${formatDisplayDate(item.vigente_desde)}`;
  }
  return `${formatDisplayDate(item.vigente_desde)} – ${formatDisplayDate(item.vigente_hasta)}`;
}

export function ConceptHistoryDialog({
  open,
  onOpenChange,
  concepto,
  versions,
  categoryNameById,
  paymentMethodLabelById,
  todayIso,
  isLoading,
  isError,
  onUpdateAmount,
  onEdit,
  onDelete,
}: ConceptHistoryDialogProps) {
  function handleAction(action: () => void): void {
    onOpenChange(false);
    action();
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-xl">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2">
            <History className="h-4 w-4 text-muted-foreground" aria-hidden="true" />
            <span>Historial de {concepto ?? "gasto fijo"}</span>
          </DialogTitle>
          <DialogDescription>
            Evolución cronológica de vigencias y montos registrados (de la más reciente a la más
            antigua).
          </DialogDescription>
        </DialogHeader>

        {isLoading ? (
          <div className="flex items-center justify-center gap-2 py-8 text-sm text-muted-foreground">
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            <span>Cargando historial…</span>
          </div>
        ) : isError ? (
          <div
            role="alert"
            className="flex items-start gap-2 rounded-md border border-destructive/30 bg-destructive/10 px-3 py-2 text-sm text-destructive"
          >
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <span>No se pudo cargar el historial de vigencias.</span>
          </div>
        ) : versions.length === 0 ? (
          <p className="py-6 text-center text-sm text-muted-foreground">
            No se encontraron versiones registradas para este concepto.
          </p>
        ) : (
          <ol className="max-h-96 space-y-3 overflow-y-auto pr-1">
            {versions.map((version, index) => {
              const status = getVigenciaStatus(version, todayIso);
              const categoryName =
                categoryNameById.get(version.categoria_id) ?? `#${version.categoria_id}`;
              const canUpdateAmount = version.vigente_hasta === null;
              const isLast = index === versions.length - 1;

              return (
                <li key={version.id_gasto_fijo} className="relative flex gap-3">
                  {/* Timeline dot + connector */}
                  <div className="flex flex-col items-center pt-1.5">
                    <span
                      className={cn(
                        "h-2.5 w-2.5 shrink-0 rounded-full",
                        status === "active"
                          ? "bg-primary ring-4 ring-accent"
                          : status === "scheduled"
                            ? "border-2 border-primary bg-card"
                            : "bg-muted-foreground/40",
                      )}
                      aria-hidden="true"
                    />
                    {!isLast && <span className="mt-1 w-px flex-1 bg-border" aria-hidden="true" />}
                  </div>

                  {/* Version card */}
                  <div className="flex-1 rounded-lg border border-border bg-card p-3">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div className="space-y-1">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <StatusPill status={status} />
                          <span className="inline-flex rounded-md bg-secondary px-2 py-0.5 text-xs font-medium text-secondary-foreground">
                            {categoryName}
                          </span>
                          <PaymentMethodBadge
                            paymentMethodId={version.medio_pago_id}
                            labelById={paymentMethodLabelById}
                          />
                        </div>
                        <p className="text-xs tabular-nums text-muted-foreground">
                          {formatRange(version)}
                        </p>
                      </div>

                      <span
                        className={cn(
                          "text-base font-semibold tabular-nums",
                          version.moneda === "USD" ? "text-primary" : "text-foreground",
                        )}
                      >
                        {formatMoney(version.monto, version.moneda)}
                      </span>
                    </div>

                    <div className="mt-2.5 flex flex-wrap justify-end gap-1.5 border-t border-border pt-2">
                      {canUpdateAmount && (
                        <Button
                          type="button"
                          variant="outline"
                          size="sm"
                          className="h-8 px-2.5 text-xs"
                          onClick={() => handleAction(() => onUpdateAmount(version))}
                        >
                          <TrendingUp className="h-3.5 w-3.5" aria-hidden="true" />
                          Actualizar monto
                        </Button>
                      )}
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        className="h-8 px-2 text-xs"
                        onClick={() => handleAction(() => onEdit(version))}
                      >
                        <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                        Editar
                      </Button>
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        className="h-8 px-2 text-xs text-muted-foreground hover:text-destructive"
                        onClick={() => handleAction(() => onDelete(version))}
                      >
                        <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                        Eliminar
                      </Button>
                    </div>
                  </div>
                </li>
              );
            })}
          </ol>
        )}

        <DialogFooter>
          <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
            Cerrar
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
