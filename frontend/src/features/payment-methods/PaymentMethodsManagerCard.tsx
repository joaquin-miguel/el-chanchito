import { useState } from "react";
import { AlertCircle, CreditCard, EyeOff, Loader2, Pencil, Plus, RotateCcw } from "lucide-react";

import { formatPaymentMethodMeta, type PaymentMethod } from "@/features/payment-methods/api";
import { PaymentMethodFormDialog } from "@/features/payment-methods/PaymentMethodFormDialog";
import {
  usePaymentMethodsQuery,
  useUpdatePaymentMethodMutation,
} from "@/features/payment-methods/queries";
import { getApiErrorMessage } from "@/shared/api/errors";
import { Button } from "@/shared/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/shared/components/ui/card";
import { cn } from "@/shared/lib/utils";

export function PaymentMethodsManagerCard() {
  const methodsQuery = usePaymentMethodsQuery();
  const updateMutation = useUpdatePaymentMethodMutation();

  const [dialogOpen, setDialogOpen] = useState(false);
  const [editingMethod, setEditingMethod] = useState<PaymentMethod | null>(null);
  const [pendingId, setPendingId] = useState<number | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const methods = methodsQuery.data ?? [];
  const activeMethods = methods.filter((method) => method.activo);
  const inactiveMethods = methods.filter((method) => !method.activo);

  function openCreate(): void {
    setErrorMessage(null);
    setEditingMethod(null);
    setDialogOpen(true);
  }

  function openEdit(method: PaymentMethod): void {
    setErrorMessage(null);
    setEditingMethod(method);
    setDialogOpen(true);
  }

  async function handleToggleActive(method: PaymentMethod): Promise<void> {
    setErrorMessage(null);
    const nextActive = !method.activo;
    setPendingId(method.id_medio_pago);
    try {
      await updateMutation.mutateAsync({
        id: method.id_medio_pago,
        payload: { activo: nextActive },
      });
    } catch (error) {
      setErrorMessage(
        getApiErrorMessage(
          error,
          nextActive
            ? "No se pudo reactivar el medio de pago."
            : "No se pudo desactivar el medio de pago.",
        ),
      );
    } finally {
      setPendingId(null);
    }
  }

  function renderRow(method: PaymentMethod) {
    const isRowPending = pendingId === method.id_medio_pago && updateMutation.isPending;

    return (
      <li
        key={method.id_medio_pago}
        className={cn(
          "flex flex-wrap items-center justify-between gap-2 rounded-lg border px-3 py-2.5",
          method.activo ? "border-border bg-card" : "border-border/70 bg-muted/40",
        )}
      >
        <div className="min-w-0 flex-1 space-y-0.5">
          <div className="flex flex-wrap items-center gap-2">
            <span
              className={cn(
                "truncate text-sm font-medium",
                method.activo ? "text-foreground" : "text-muted-foreground line-through",
              )}
            >
              {method.nombre}
            </span>
            {!method.activo && (
              <span className="shrink-0 rounded-full bg-secondary px-2 py-0.5 text-[11px] font-medium text-muted-foreground">
                Inactivo
              </span>
            )}
          </div>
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
            disabled={updateMutation.isPending}
            onClick={() => openEdit(method)}
            className="min-h-11 min-w-11 px-2.5 text-xs text-muted-foreground hover:text-foreground sm:min-h-9 sm:min-w-0"
          >
            <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
            <span className="hidden sm:inline">Editar</span>
          </Button>

          {method.activo ? (
            <Button
              type="button"
              variant="ghost"
              size="sm"
              aria-label={`Desactivar ${method.nombre}`}
              title="Oculta el medio en nuevas cargas sin alterar el historial"
              disabled={updateMutation.isPending}
              onClick={() => void handleToggleActive(method)}
              className="min-h-11 min-w-11 px-2.5 text-xs text-muted-foreground hover:text-destructive sm:min-h-9 sm:min-w-0"
            >
              {isRowPending ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
              ) : (
                <EyeOff className="h-3.5 w-3.5" aria-hidden="true" />
              )}
              <span className="hidden sm:inline">Desactivar</span>
            </Button>
          ) : (
            <Button
              type="button"
              variant="outline"
              size="sm"
              aria-label={`Reactivar ${method.nombre}`}
              disabled={updateMutation.isPending}
              onClick={() => void handleToggleActive(method)}
              className="min-h-11 px-3 text-xs sm:min-h-9 sm:px-2.5"
            >
              {isRowPending ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
              ) : (
                <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
              )}
              Reactivar
            </Button>
          )}
        </div>
      </li>
    );
  }

  return (
    <Card id="medios-pago">
      <CardHeader className="flex flex-row flex-wrap items-start justify-between gap-3">
        <div>
          <CardTitle className="text-base">Tarjetas y medios de pago</CardTitle>
          <CardDescription>
            Creá, editá o desactivá tus tarjetas y cuentas para etiquetar gastos fijos, variables y
            cuotas.
          </CardDescription>
        </div>

        <Button type="button" size="sm" onClick={openCreate}>
          <Plus className="h-4 w-4" aria-hidden="true" />
          Nuevo medio
        </Button>
      </CardHeader>

      <CardContent className="space-y-4">
        {(errorMessage || methodsQuery.error) && (
          <p role="alert" className="flex items-center gap-2 text-sm text-destructive">
            <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
            {errorMessage ??
              getApiErrorMessage(methodsQuery.error, "No se pudieron cargar los medios de pago.")}
          </p>
        )}

        {methodsQuery.isLoading ? (
          <p className="flex items-center gap-2 text-sm text-muted-foreground">
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> Cargando medios de
            pago…
          </p>
        ) : methods.length === 0 ? (
          <div className="flex flex-col items-center justify-center gap-2 rounded-lg border border-dashed border-border py-8 text-center text-muted-foreground">
            <CreditCard className="h-7 w-7 opacity-40" aria-hidden="true" />
            <p className="text-sm">Todavía no cargaste tarjetas ni medios de pago.</p>
            <p className="text-xs">
              Podés crear uno ahora (ej. Visa, Débito, Efectivo) o dejar tus gastos sin asignar.
            </p>
          </div>
        ) : (
          <div className="space-y-4">
            {activeMethods.length > 0 && (
              <ul className="space-y-2" aria-label="Medios de pago activos">
                {activeMethods.map(renderRow)}
              </ul>
            )}

            {inactiveMethods.length > 0 && (
              <div className="space-y-2 border-t border-border pt-3">
                <p className="text-xs font-medium text-muted-foreground">
                  Desactivados ({inactiveMethods.length}) — ocultos en nuevas cargas, visibles en el
                  historial
                </p>
                <ul className="space-y-2" aria-label="Medios de pago desactivados">
                  {inactiveMethods.map(renderRow)}
                </ul>
              </div>
            )}
          </div>
        )}
      </CardContent>

      <PaymentMethodFormDialog
        open={dialogOpen}
        onOpenChange={setDialogOpen}
        paymentMethod={editingMethod}
      />
    </Card>
  );
}
