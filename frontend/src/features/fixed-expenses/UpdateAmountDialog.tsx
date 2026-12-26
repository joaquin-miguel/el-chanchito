import { useState, type FormEvent } from "react";
import { AlertCircle, ArrowRight, Loader2 } from "lucide-react";

import {
  formatCategoryOptionLabel,
  selectSelectableCategories,
  type Category,
} from "@/features/categories";
import {
  getFixedExpenseErrorMessage,
  type FixedExpense,
  type FixedExpenseCurrency,
} from "@/features/fixed-expenses/api";
import { useCreateFixedExpenseVersionMutation } from "@/features/fixed-expenses/queries";
import {
  parseOptionalPaymentMethodId,
  PaymentMethodFieldSelect,
  type PaymentMethod,
} from "@/features/payment-methods";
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
import {
  formatDisplayDate,
  getTodayArtIsoDate,
  isIsoDateWithinMovementBounds,
  MAX_MOVEMENT_DATE,
  MAX_MOVEMENT_YEAR,
  MIN_MOVEMENT_DATE,
  MIN_MOVEMENT_YEAR,
  shiftIsoDateByDays,
} from "@/shared/lib/dates";
import { formatMoney, parseMoneyInput } from "@/shared/lib/money";

const CURRENCY_OPTIONS: readonly { value: FixedExpenseCurrency; label: string }[] = [
  { value: "ARS", label: "ARS ($)" },
  { value: "USD", label: "USD (US$)" },
];

function resolveDefaultNewStartDate(currentStartIso: string): string {
  const today = getTodayArtIsoDate();
  if (today > currentStartIso && today <= MAX_MOVEMENT_DATE) {
    return today;
  }
  const nextDay = shiftIsoDateByDays(currentStartIso, 1);
  if (nextDay && nextDay <= MAX_MOVEMENT_DATE) {
    return nextDay;
  }
  return MAX_MOVEMENT_DATE;
}

interface UpdateAmountDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  fixedExpense: FixedExpense | null;
  categories: readonly Category[];
  isLoadingCategories?: boolean;
  paymentMethods: readonly PaymentMethod[];
  isLoadingPaymentMethods?: boolean;
}

interface UpdateAmountFormFieldsProps {
  fixedExpense: FixedExpense;
  categories: readonly Category[];
  isLoadingCategories: boolean;
  paymentMethods: readonly PaymentMethod[];
  isLoadingPaymentMethods: boolean;
  onClose: () => void;
}

function UpdateAmountFormFields({
  fixedExpense,
  categories,
  isLoadingCategories,
  paymentMethods,
  isLoadingPaymentMethods,
  onClose,
}: UpdateAmountFormFieldsProps) {
  const createVersionMutation = useCreateFixedExpenseVersionMutation();
  const isSubmitting = createVersionMutation.isPending;

  const selectableCategories = selectSelectableCategories(categories, fixedExpense.categoria_id);

  const canCreateLaterVersion = fixedExpense.vigente_desde < MAX_MOVEMENT_DATE;
  const rawNextDate = shiftIsoDateByDays(fixedExpense.vigente_desde, 1);
  const minNextDate =
    rawNextDate && rawNextDate <= MAX_MOVEMENT_DATE ? rawNextDate : MIN_MOVEMENT_DATE;

  const [amountInput, setAmountInput] = useState("");
  const [moneda, setMoneda] = useState<FixedExpenseCurrency>(fixedExpense.moneda);
  const [selectedCategoryId, setSelectedCategoryId] = useState(String(fixedExpense.categoria_id));
  const [selectedPaymentMethodId, setSelectedPaymentMethodId] = useState(
    fixedExpense.medio_pago_id != null ? String(fixedExpense.medio_pago_id) : "",
  );
  const [startDateInput, setStartDateInput] = useState(() =>
    resolveDefaultNewStartDate(fixedExpense.vigente_desde),
  );
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const isDateStrictlyAfterCurrent =
    canCreateLaterVersion &&
    isIsoDateWithinMovementBounds(startDateInput) &&
    startDateInput > fixedExpense.vigente_desde;
  const previousClosingDate = isDateStrictlyAfterCurrent
    ? shiftIsoDateByDays(startDateInput, -1)
    : null;

  async function handleSubmit(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    setErrorMessage(null);

    if (!canCreateLaterVersion) {
      setErrorMessage(
        `No es posible crear una nueva vigencia posterior al límite (${formatDisplayDate(MAX_MOVEMENT_DATE)}).`,
      );
      return;
    }

    const parsedAmount = parseMoneyInput(amountInput);
    if (!parsedAmount.ok) {
      setErrorMessage(parsedAmount.error);
      return;
    }

    const parsedCategoryId = Number.parseInt(selectedCategoryId, 10);
    if (!Number.isFinite(parsedCategoryId) || parsedCategoryId <= 0) {
      setErrorMessage("Elegí una categoría válida.");
      return;
    }

    if (!isIsoDateWithinMovementBounds(startDateInput)) {
      setErrorMessage(
        `Elegí una fecha de vigencia válida entre ${MIN_MOVEMENT_YEAR} y ${MAX_MOVEMENT_YEAR}.`,
      );
      return;
    }

    if (startDateInput <= fixedExpense.vigente_desde) {
      setErrorMessage(
        `La nueva vigencia debe empezar después del ${formatDisplayDate(fixedExpense.vigente_desde)}.`,
      );
      return;
    }

    try {
      await createVersionMutation.mutateAsync({
        id: fixedExpense.id_gasto_fijo,
        payload: {
          monto: parsedAmount.value,
          vigente_desde: startDateInput,
          moneda,
          categoria_id: parsedCategoryId,
          medio_pago_id: parseOptionalPaymentMethodId(selectedPaymentMethodId),
        },
      });
      onClose();
    } catch (error) {
      setErrorMessage(
        getFixedExpenseErrorMessage(
          error,
          "No se pudo actualizar el monto del gasto fijo. Intentá nuevamente.",
        ),
      );
    }
  }

  return (
    <form onSubmit={(event) => void handleSubmit(event)} className="space-y-4" noValidate>
      {!canCreateLaterVersion && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-md border border-destructive/30 bg-destructive/10 px-3 py-2 text-sm text-destructive"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>
            Este gasto ya inicia en la fecha máxima permitida ({formatDisplayDate(MAX_MOVEMENT_DATE)}
            ). Editá la fila actual en lugar de abrir una nueva vigencia.
          </span>
        </div>
      )}

      {errorMessage && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-md border border-destructive/30 bg-destructive/10 px-3 py-2 text-sm text-destructive"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{errorMessage}</span>
        </div>
      )}

      {/* Current active version summary */}
      <div className="rounded-lg border border-border bg-secondary/50 p-3 text-sm">
        <div className="flex items-baseline justify-between gap-2">
          <span className="truncate font-medium text-foreground">{fixedExpense.concepto}</span>
          <span className="shrink-0 font-semibold tabular-nums text-foreground">
            {formatMoney(fixedExpense.monto, fixedExpense.moneda)}
          </span>
        </div>
        <p className="mt-1 text-xs text-muted-foreground">
          Vigencia actual desde {formatDisplayDate(fixedExpense.vigente_desde)}
        </p>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-2">
          <Label htmlFor="version-dialog-amount">Nuevo monto</Label>
          <Input
            id="version-dialog-amount"
            type="text"
            inputMode="decimal"
            autoComplete="off"
            autoFocus
            placeholder="0,00"
            disabled={isSubmitting || !canCreateLaterVersion}
            value={amountInput}
            onChange={(event) => setAmountInput(event.target.value)}
            className="tabular-nums"
          />
        </div>

        <div className="space-y-2">
          <Label htmlFor="version-dialog-currency">Moneda</Label>
          <Select
            id="version-dialog-currency"
            disabled={isSubmitting || !canCreateLaterVersion}
            value={moneda}
            onChange={(event) => setMoneda(event.target.value as FixedExpenseCurrency)}
          >
            {CURRENCY_OPTIONS.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </Select>
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-2">
          <Label htmlFor="version-dialog-start">Vigente desde</Label>
          <Input
            id="version-dialog-start"
            type="date"
            min={minNextDate}
            max={MAX_MOVEMENT_DATE}
            disabled={isSubmitting || !canCreateLaterVersion}
            value={startDateInput}
            onChange={(event) => setStartDateInput(event.target.value)}
          />
        </div>

        <div className="space-y-2">
          <Label htmlFor="version-dialog-category">Categoría</Label>
          <Select
            id="version-dialog-category"
            disabled={isSubmitting || isLoadingCategories || !canCreateLaterVersion}
            value={selectedCategoryId}
            onChange={(event) => setSelectedCategoryId(event.target.value)}
          >
            {selectableCategories.map((category) => (
              <option key={category.id_categoria} value={category.id_categoria}>
                {formatCategoryOptionLabel(category)}
              </option>
            ))}
          </Select>
        </div>
      </div>

      <PaymentMethodFieldSelect
        id="version-dialog-payment-method"
        value={selectedPaymentMethodId}
        onChange={setSelectedPaymentMethodId}
        paymentMethods={paymentMethods}
        currentPaymentMethodId={fixedExpense.medio_pago_id}
        preferredGroup="credit"
        disabled={isSubmitting || !canCreateLaterVersion}
        isLoading={isLoadingPaymentMethods}
      />

      {/* Live SCD2 cutover preview */}
      {previousClosingDate && (
        <div className="flex items-start gap-2 rounded-md border border-accent-foreground/15 bg-accent/50 px-3 py-2 text-xs text-accent-foreground">
          <ArrowRight className="mt-0.5 h-4 w-4 shrink-0 text-primary" aria-hidden="true" />
          <span>
            La versión anterior ({formatMoney(fixedExpense.monto, fixedExpense.moneda)}) se cerrará
            el <strong>{formatDisplayDate(previousClosingDate)}</strong> y el nuevo valor regirá
            desde el <strong>{formatDisplayDate(startDateInput)}</strong>.
          </span>
        </div>
      )}

      <DialogFooter className="pt-2">
        <Button type="button" variant="outline" disabled={isSubmitting} onClick={onClose}>
          Cancelar
        </Button>
        <Button
          type="submit"
          disabled={
            isSubmitting ||
            isLoadingCategories ||
            isLoadingPaymentMethods ||
            !canCreateLaterVersion
          }
        >
          {isSubmitting ? (
            <>
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              Actualizando…
            </>
          ) : (
            "Guardar nueva vigencia"
          )}
        </Button>
      </DialogFooter>
    </form>
  );
}

export function UpdateAmountDialog({
  open,
  onOpenChange,
  fixedExpense,
  categories,
  isLoadingCategories = false,
  paymentMethods,
  isLoadingPaymentMethods = false,
}: UpdateAmountDialogProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Actualizar monto (nueva vigencia)</DialogTitle>
          <DialogDescription>
            Conserva el monto anterior para el histórico y abre una nueva vigencia sin
            solapamientos.
          </DialogDescription>
        </DialogHeader>

        {open && fixedExpense && (
          <UpdateAmountFormFields
            key={`version-${fixedExpense.id_gasto_fijo}`}
            fixedExpense={fixedExpense}
            categories={categories}
            isLoadingCategories={isLoadingCategories}
            paymentMethods={paymentMethods}
            isLoadingPaymentMethods={isLoadingPaymentMethods}
            onClose={() => onOpenChange(false)}
          />
        )}
      </DialogContent>
    </Dialog>
  );
}
