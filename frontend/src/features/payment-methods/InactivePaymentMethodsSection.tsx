import { useState } from "react";
import { AlertCircle, ChevronDown, Loader2, Pencil, RotateCcw } from "lucide-react";

import { formatPaymentMethodMeta, type PaymentMethod } from "@/features/payment-methods/api";
import { useUpdatePaymentMethodMutation } from "@/features/payment-methods/queries";
import { getApiErrorMessage } from "@/shared/api/errors";
import { Button } from "@/shared/components/ui/button";
import { cn } from "@/shared/lib/utils";

interface InactivePaymentMethodsSectionProps {
  inactiveMethods: readonly PaymentMethod[];
  isCatalogError: boolean;
  onEdit: (method: PaymentMethod) => void;
}

export function InactivePaymentMethodsSection({
  inactiveMethods,
  isCatalogError,
  onEdit,
}: InactivePaymentMethodsSectionProps) {
  const updateMethodMutation = useUpdatePaymentMethodMutation();
  const [isExpanded, setIsExpanded] = useState(false);
  const [reactivatingId, setReactivatingId] = useState<number | null>(null);
  const [reactivateError, setReactivateError] = useState<string | null>(null);

  if (isCatalogError) {
    return (
      <div
        role="alert"
        className="flex items-start gap-2 rounded-md border border-destructive/30 bg-destructive/10 px-3 py-2.5 text-sm text-destructive"
      >
        <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
        <span>No se pudo cargar el listado de medios de pago desactivados.</span>
      </div>
    );
  }

  if (inactiveMethods.length === 0) {
    return null;
  }

  async function handleReactivate(method: PaymentMethod): Promise<void> {
    setReactivateError(null);
    setReactivatingId(method.id_medio_pago);
    try {
      await updateMethodMutation.mutateAsync({
        id: method.id_medio_pago,
        payload: { activo: true },
      });
    } catch (error) {
      setReactivateError(getApiErrorMessage(error, "No se pudo reactivar el medio de pago."));
    } finally {
      setReactivatingId(null);
    }
  }

  return (
    <div className="rounded-lg border border-border/70 bg-secondary/35 px-3.5 py-1.5">
      <button
        type="button"
        aria-expanded={isExpanded}
        onClick={() => setIsExpanded((prev) => !prev)}
        className="flex min-h-11 w-full cursor-pointer items-center justify-between gap-2 text-left text-xs font-medium text-muted-foreground transition-colors hover:text-foreground sm:min-h-9"
      >
        <span>
          Medios desactivados ({inactiveMethods.length}) — ocultos en nuevas cargas, visibles en el
          historial
        </span>
        <ChevronDown
          className={cn("h-4 w-4 shrink-0 transition-transform", isExpanded && "rotate-180")}
          aria-hidden="true"
        />
      </button>

      {isExpanded && (
        <div className="mt-1.5 space-y-2 border-t border-border/70 pt-3 pb-2">
          {reactivateError && (
            <p role="alert" className="flex items-center gap-2 text-xs text-destructive">
              <AlertCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              {reactivateError}
            </p>
          )}
          <ul className="space-y-2" aria-label="Medios de pago desactivados">
            {inactiveMethods.map((method) => {
              const isPending =
                reactivatingId === method.id_medio_pago && updateMethodMutation.isPending;
              return (
                <li
                  key={method.id_medio_pago}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-border/70 bg-card px-3 py-2"
                >
                  <div className="min-w-0 flex-1 space-y-0.5">
                    <p className="truncate text-sm font-medium text-muted-foreground line-through">
                      {method.nombre}
                    </p>
                    <p className="text-xs tabular-nums text-muted-foreground">
                      {formatPaymentMethodMeta(method)}
                    </p>
                  </div>
                  <div className="flex shrink-0 items-center gap-1">
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      aria-label={`Editar ${method.nombre}`}
                      disabled={updateMethodMutation.isPending}
                      onClick={() => onEdit(method)}
                      className="min-h-11 min-w-11 px-2.5 text-xs text-muted-foreground hover:text-foreground sm:min-h-9 sm:min-w-0"
                    >
                      <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                      <span className="hidden sm:inline">Editar</span>
                    </Button>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      aria-label={`Reactivar ${method.nombre}`}
                      disabled={updateMethodMutation.isPending}
                      onClick={() => void handleReactivate(method)}
                      className="min-h-11 px-3 text-xs sm:min-h-9 sm:px-2.5"
                    >
                      {isPending ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                      ) : (
                        <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                      )}
                      Reactivar
                    </Button>
                  </div>
                </li>
              );
            })}
          </ul>
        </div>
      )}
    </div>
  );
}
