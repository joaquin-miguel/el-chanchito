import { useState, type FormEvent } from "react";
import { AlertCircle, EyeOff, Loader2, RotateCcw } from "lucide-react";

import {
  isCardPaymentMethodType,
  PAYMENT_METHOD_NAME_MAX_LENGTH,
  PAYMENT_METHOD_TYPE_OPTIONS,
  type PaymentMethod,
  type PaymentMethodType,
  type PaymentMethodUpdate,
} from "@/features/payment-methods/api";
import {
  useCreatePaymentMethodMutation,
  useUpdatePaymentMethodMutation,
} from "@/features/payment-methods/queries";
import { getApiErrorMessage } from "@/shared/api/errors";
import { Button } from "@/shared/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/shared/components/ui/dialog";
import { Input } from "@/shared/components/ui/input";
import { Label } from "@/shared/components/ui/label";
import { Select } from "@/shared/components/ui/select";

// Allow a few extra chars when pasting digits with spaces before trimming/validating 4 digits.
const LAST_DIGITS_INPUT_MAX_LENGTH = 8;

function parseBillingDayInput(
  raw: string,
  label: string,
): { ok: true; value: number | null } | { ok: false; error: string } {
  const trimmed = raw.trim();
  if (!trimmed) {
    return { ok: true, value: null };
  }
  if (!/^\d{1,2}$/.test(trimmed)) {
    return { ok: false, error: `${label} debe ser un número entero entre 1 y 31.` };
  }
  const parsed = Number.parseInt(trimmed, 10);
  if (parsed < 1 || parsed > 31) {
    return { ok: false, error: `${label} debe estar entre 1 y 31.` };
  }
  return { ok: true, value: parsed };
}

interface PaymentMethodFormDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  paymentMethod: PaymentMethod | null;
}

function PaymentMethodFormFields({
  paymentMethod,
  onClose,
}: {
  paymentMethod: PaymentMethod | null;
  onClose: () => void;
}) {
  const createMutation = useCreatePaymentMethodMutation();
  const updateMutation = useUpdatePaymentMethodMutation();
  const isEditing = paymentMethod !== null;
  const isSubmitting = createMutation.isPending || updateMutation.isPending;

  const [nombre, setNombre] = useState(() => paymentMethod?.nombre ?? "");
  const [tipo, setTipo] = useState<PaymentMethodType>(() => paymentMethod?.tipo ?? "credito");
  const [lastDigits, setLastDigits] = useState(() => paymentMethod?.ultimos_digitos ?? "");
  const [closingDay, setClosingDay] = useState(() =>
    paymentMethod?.dia_cierre !== null && paymentMethod?.dia_cierre !== undefined
      ? String(paymentMethod.dia_cierre)
      : "",
  );
  const [dueDay, setDueDay] = useState(() =>
    paymentMethod?.dia_vencimiento !== null && paymentMethod?.dia_vencimiento !== undefined
      ? String(paymentMethod.dia_vencimiento)
      : "",
  );
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [isTogglingActive, setIsTogglingActive] = useState(false);

  const isCard = isCardPaymentMethodType(tipo);
  const isCredit = tipo === "credito";

  const isDirty = isEditing
    ? nombre.trim().replace(/\s+/g, " ") !== paymentMethod.nombre ||
      tipo !== paymentMethod.tipo ||
      (isCard ? lastDigits.trim() || null : null) !== paymentMethod.ultimos_digitos ||
      (isCredit ? closingDay.trim() : "") !==
        (paymentMethod.dia_cierre !== null ? String(paymentMethod.dia_cierre) : "") ||
      (isCredit ? dueDay.trim() : "") !==
        (paymentMethod.dia_vencimiento !== null ? String(paymentMethod.dia_vencimiento) : "")
    : false;

  async function handleToggleActive(): Promise<void> {
    if (!paymentMethod) return;
    setErrorMessage(null);
    setIsTogglingActive(true);
    const nextActive = !paymentMethod.activo;
    try {
      await updateMutation.mutateAsync({
        id: paymentMethod.id_medio_pago,
        payload: { activo: nextActive },
      });
      onClose();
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
      setIsTogglingActive(false);
    }
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    setErrorMessage(null);

    const normalizedName = nombre.trim().replace(/\s+/g, " ");
    if (!normalizedName) {
      setErrorMessage("Ingresá un nombre para el medio de pago.");
      return;
    }

    const trimmedDigits = isCard ? lastDigits.trim() : "";
    if (trimmedDigits && !/^\d{4}$/.test(trimmedDigits)) {
      setErrorMessage("Los últimos dígitos deben ser exactamente 4 números.");
      return;
    }
    const resolvedDigits = trimmedDigits || null;

    const parsedClose = isCredit
      ? parseBillingDayInput(closingDay, "El día de cierre")
      : { ok: true as const, value: null };
    if (!parsedClose.ok) {
      setErrorMessage(parsedClose.error);
      return;
    }

    const parsedDue = isCredit
      ? parseBillingDayInput(dueDay, "El día de vencimiento")
      : { ok: true as const, value: null };
    if (!parsedDue.ok) {
      setErrorMessage(parsedDue.error);
      return;
    }

    try {
      if (isEditing) {
        const patchPayload: PaymentMethodUpdate = {};
        if (normalizedName !== paymentMethod.nombre) {
          patchPayload.nombre = normalizedName;
        }
        if (tipo !== paymentMethod.tipo) {
          patchPayload.tipo = tipo;
        }
        if (resolvedDigits !== paymentMethod.ultimos_digitos) {
          patchPayload.ultimos_digitos = resolvedDigits;
        }
        if (parsedClose.value !== paymentMethod.dia_cierre) {
          patchPayload.dia_cierre = parsedClose.value;
        }
        if (parsedDue.value !== paymentMethod.dia_vencimiento) {
          patchPayload.dia_vencimiento = parsedDue.value;
        }
        if (Object.keys(patchPayload).length > 0) {
          await updateMutation.mutateAsync({
            id: paymentMethod.id_medio_pago,
            payload: patchPayload,
          });
        }
      } else {
        await createMutation.mutateAsync({
          nombre: normalizedName,
          tipo,
          ultimos_digitos: resolvedDigits,
          dia_cierre: parsedClose.value,
          dia_vencimiento: parsedDue.value,
        });
      }
      onClose();
    } catch (error) {
      setErrorMessage(
        getApiErrorMessage(error, "No se pudo guardar el medio de pago. Intentá nuevamente."),
      );
    }
  }

  return (
    <form onSubmit={(event) => void handleSubmit(event)} className="space-y-4" noValidate>
      {errorMessage && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-md border border-destructive/30 bg-destructive/10 px-3 py-2 text-sm text-destructive"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{errorMessage}</span>
        </div>
      )}

      <div className="space-y-1.5">
        <Label htmlFor="pm-name">Nombre</Label>
        <Input
          id="pm-name"
          type="text"
          maxLength={PAYMENT_METHOD_NAME_MAX_LENGTH}
          placeholder="Ej. Visa Galicia, Débito Banco, Efectivo…"
          disabled={isSubmitting}
          value={nombre}
          onChange={(event) => setNombre(event.target.value)}
        />
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-1.5">
          <Label htmlFor="pm-type">Tipo</Label>
          <Select
            id="pm-type"
            disabled={isSubmitting}
            value={tipo}
            onChange={(event) => setTipo(event.target.value as PaymentMethodType)}
          >
            {PAYMENT_METHOD_TYPE_OPTIONS.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </Select>
        </div>

        {isCard && (
          <div className="space-y-1.5">
            <Label htmlFor="pm-digits">
              Últimos 4 dígitos <span className="font-normal text-muted-foreground">(opc.)</span>
            </Label>
            <Input
              id="pm-digits"
              type="text"
              inputMode="numeric"
              maxLength={LAST_DIGITS_INPUT_MAX_LENGTH}
              placeholder="4821"
              disabled={isSubmitting}
              value={lastDigits}
              onChange={(event) => setLastDigits(event.target.value)}
              className="tabular-nums"
            />
          </div>
        )}
      </div>

      {isCredit && (
        <div className="grid gap-4 sm:grid-cols-2">
          <div className="space-y-1.5">
            <Label htmlFor="pm-close-day">
              Día de cierre <span className="font-normal text-muted-foreground">(opc., 1–31)</span>
            </Label>
            <Input
              id="pm-close-day"
              type="number"
              inputMode="numeric"
              min={1}
              max={31}
              step={1}
              placeholder="Ej. 24"
              disabled={isSubmitting}
              value={closingDay}
              onChange={(event) => setClosingDay(event.target.value)}
              className="tabular-nums"
            />
          </div>

          <div className="space-y-1.5">
            <Label htmlFor="pm-due-day">
              Día de vencimiento{" "}
              <span className="font-normal text-muted-foreground">(opc., 1–31)</span>
            </Label>
            <Input
              id="pm-due-day"
              type="number"
              inputMode="numeric"
              min={1}
              max={31}
              step={1}
              placeholder="Ej. 5"
              disabled={isSubmitting}
              value={dueDay}
              onChange={(event) => setDueDay(event.target.value)}
              className="tabular-nums"
            />
          </div>
        </div>
      )}

      {isEditing && isDirty && (
        <p className="text-xs text-muted-foreground">
          Guardá o cancelá tus cambios para{" "}
          {paymentMethod.activo ? "desactivar" : "reactivar"} este medio.
        </p>
      )}

      <DialogFooter className="gap-2 pt-2 sm:justify-between">
        {isEditing ? (
          <Button
            type="button"
            variant="ghost"
            disabled={isSubmitting || isDirty}
            title={
              isDirty
                ? `Guardá o descartá tus cambios antes de ${paymentMethod.activo ? "desactivar" : "reactivar"}`
                : paymentMethod.activo
                  ? "Oculta el medio en nuevas cargas sin alterar el historial"
                  : "Vuelve a mostrar el medio en nuevas cargas"
            }
            onClick={() => void handleToggleActive()}
            className={
              paymentMethod.activo
                ? "text-muted-foreground hover:text-destructive sm:mr-auto"
                : "text-muted-foreground hover:text-foreground sm:mr-auto"
            }
          >
            {isTogglingActive ? (
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            ) : paymentMethod.activo ? (
              <EyeOff className="h-4 w-4" aria-hidden="true" />
            ) : (
              <RotateCcw className="h-4 w-4" aria-hidden="true" />
            )}
            {paymentMethod.activo ? "Desactivar" : "Reactivar"}
          </Button>
        ) : (
          <span className="hidden sm:block" />
        )}

        <div className="flex flex-col-reverse gap-2 sm:flex-row">
          <Button type="button" variant="outline" disabled={isSubmitting} onClick={onClose}>
            Cancelar
          </Button>
          <Button type="submit" disabled={isSubmitting}>
            {isSubmitting && !isTogglingActive ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                Guardando…
              </>
            ) : isEditing ? (
              "Guardar cambios"
            ) : (
              "Crear medio de pago"
            )}
          </Button>
        </div>
      </DialogFooter>
    </form>
  );
}

export function PaymentMethodFormDialog({
  open,
  onOpenChange,
  paymentMethod,
}: PaymentMethodFormDialogProps) {
  const formKey = paymentMethod ? `edit-pm-${paymentMethod.id_medio_pago}` : "new-pm";

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>
            {paymentMethod ? "Editar medio de pago" : "Nuevo medio de pago"}
          </DialogTitle>
          <DialogDescription>
            {paymentMethod
              ? "Actualizá los datos de la tarjeta o medio sin alterar tus movimientos históricos."
              : "Agregá tus tarjetas de crédito, débito, cuentas bancarias o efectivo."}
          </DialogDescription>
        </DialogHeader>

        {open && (
          <PaymentMethodFormFields
            key={formKey}
            paymentMethod={paymentMethod}
            onClose={() => onOpenChange(false)}
          />
        )}
      </DialogContent>
    </Dialog>
  );
}
