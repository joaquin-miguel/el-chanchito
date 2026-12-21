import { useState, type FormEvent } from "react";
import { AlertCircle, Info, Loader2, X } from "lucide-react";

import {
  formatCategoryOptionLabel,
  selectSelectableCategories,
  type Category,
} from "@/features/categories";
import {
  getFixedExpenseErrorMessage,
  type FixedExpense,
  type FixedExpenseCurrency,
  type FixedExpenseUpdate,
} from "@/features/fixed-expenses/api";
import {
  useCreateFixedExpenseMutation,
  useUpdateFixedExpenseMutation,
} from "@/features/fixed-expenses/queries";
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
  getTodayArtIsoDate,
  isIsoDateWithinMovementBounds,
  MAX_MOVEMENT_DATE,
  MAX_MOVEMENT_YEAR,
  MIN_MOVEMENT_DATE,
  MIN_MOVEMENT_YEAR,
} from "@/shared/lib/dates";
import { formatMoneyForInput, parseAmountToCents, parseMoneyInput } from "@/shared/lib/money";

const CONCEPT_MAX_LENGTH = 120;

const CURRENCY_OPTIONS: readonly { value: FixedExpenseCurrency; label: string }[] = [
  { value: "ARS", label: "ARS ($)" },
  { value: "USD", label: "USD (US$)" },
];

interface FixedExpenseFormDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  fixedExpense: FixedExpense | null;
  defaultStartDate?: string;
  categories: readonly Category[];
  isLoadingCategories?: boolean;
  paymentMethods: readonly PaymentMethod[];
  isLoadingPaymentMethods?: boolean;
}

interface FixedExpenseFormFieldsProps {
  fixedExpense: FixedExpense | null;
  defaultStartDate: string;
  categories: readonly Category[];
  isLoadingCategories: boolean;
  paymentMethods: readonly PaymentMethod[];
  isLoadingPaymentMethods: boolean;
  onClose: () => void;
}

function FixedExpenseFormFields({
  fixedExpense,
  defaultStartDate,
  categories,
  isLoadingCategories,
  paymentMethods,
  isLoadingPaymentMethods,
  onClose,
}: FixedExpenseFormFieldsProps) {
  const createMutation = useCreateFixedExpenseMutation();
  const updateMutation = useUpdateFixedExpenseMutation();
  const isEditing = fixedExpense !== null;
  const isSubmitting = createMutation.isPending || updateMutation.isPending;

  const [conceptInput, setConceptInput] = useState(() => fixedExpense?.concepto ?? "");
  const [selectedCategoryId, setSelectedCategoryId] = useState<string>(() =>
    fixedExpense ? String(fixedExpense.categoria_id) : "",
  );
  const [selectedPaymentMethodId, setSelectedPaymentMethodId] = useState<string>(() =>
    fixedExpense?.medio_pago_id != null ? String(fixedExpense.medio_pago_id) : "",
  );
  const [moneda, setMoneda] = useState<FixedExpenseCurrency>(() => fixedExpense?.moneda ?? "ARS");
  const [amountInput, setAmountInput] = useState(() =>
    fixedExpense ? formatMoneyForInput(fixedExpense.monto) : "",
  );
  const [startDateInput, setStartDateInput] = useState(() =>
    fixedExpense ? fixedExpense.vigente_desde : defaultStartDate,
  );
  const [endDateInput, setEndDateInput] = useState(() => fixedExpense?.vigente_hasta ?? "");
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const selectableCategories = selectSelectableCategories(categories, fixedExpense?.categoria_id);

  const effectiveCategoryId =
    selectedCategoryId ||
    (!isEditing && selectableCategories[0] ? String(selectableCategories[0].id_categoria) : "");

  async function handleSubmit(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    setErrorMessage(null);

    const trimmedConcept = conceptInput.trim().replace(/\s+/g, " ");
    if (!trimmedConcept) {
      setErrorMessage("Ingresá un concepto para el gasto fijo.");
      return;
    }

    const parsedAmount = parseMoneyInput(amountInput);
    if (!parsedAmount.ok) {
      setErrorMessage(parsedAmount.error);
      return;
    }

    const parsedCategoryId = Number.parseInt(effectiveCategoryId, 10);
    if (!Number.isFinite(parsedCategoryId) || parsedCategoryId <= 0) {
      setErrorMessage("Elegí una categoría válida.");
      return;
    }

    if (!isIsoDateWithinMovementBounds(startDateInput)) {
      setErrorMessage(
        `Elegí una fecha «Vigente desde» válida entre ${MIN_MOVEMENT_YEAR} y ${MAX_MOVEMENT_YEAR}.`,
      );
      return;
    }

    const trimmedEndDate = endDateInput.trim();
    const resolvedEndDate = trimmedEndDate.length > 0 ? trimmedEndDate : null;
    if (resolvedEndDate !== null) {
      if (!isIsoDateWithinMovementBounds(resolvedEndDate)) {
        setErrorMessage(
          `Elegí una fecha «Vigente hasta» válida entre ${MIN_MOVEMENT_YEAR} y ${MAX_MOVEMENT_YEAR}.`,
        );
        return;
      }
      if (resolvedEndDate < startDateInput) {
        setErrorMessage("La fecha «Vigente hasta» no puede ser anterior a «Vigente desde».");
        return;
      }
    }

    const paymentMethodId = parseOptionalPaymentMethodId(selectedPaymentMethodId);

    try {
      if (isEditing) {
        const patchPayload: FixedExpenseUpdate = {};
        if (trimmedConcept !== fixedExpense.concepto) {
          patchPayload.concepto = trimmedConcept;
        }
        if (parsedCategoryId !== fixedExpense.categoria_id) {
          patchPayload.categoria_id = parsedCategoryId;
        }
        if (paymentMethodId !== fixedExpense.medio_pago_id) {
          patchPayload.medio_pago_id = paymentMethodId;
        }
        if (parseAmountToCents(parsedAmount.value) !== parseAmountToCents(fixedExpense.monto)) {
          patchPayload.monto = parsedAmount.value;
        }
        if (moneda !== fixedExpense.moneda) {
          patchPayload.moneda = moneda;
        }
        if (startDateInput !== fixedExpense.vigente_desde) {
          patchPayload.vigente_desde = startDateInput;
        }
        if (resolvedEndDate !== fixedExpense.vigente_hasta) {
          patchPayload.vigente_hasta = resolvedEndDate;
        }

        if (Object.keys(patchPayload).length > 0) {
          await updateMutation.mutateAsync({
            id: fixedExpense.id_gasto_fijo,
            payload: patchPayload,
          });
        }
      } else {
        await createMutation.mutateAsync({
          concepto: trimmedConcept,
          categoria_id: parsedCategoryId,
          medio_pago_id: paymentMethodId,
          monto: parsedAmount.value,
          moneda,
          vigente_desde: startDateInput,
          vigente_hasta: resolvedEndDate,
        });
      }
      onClose();
    } catch (error) {
      setErrorMessage(
        getFixedExpenseErrorMessage(error, "No se pudo guardar el gasto fijo. Intentá nuevamente."),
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

      {isEditing && fixedExpense.vigente_hasta === null && (
        <div className="flex items-start gap-2 rounded-md border border-border bg-secondary/60 px-3 py-2 text-xs text-muted-foreground">
          <Info className="mt-0.5 h-4 w-4 shrink-0 text-primary" aria-hidden="true" />
          <span>
            Esta edición modifica la fila actual. Para registrar un aumento conservando el historial
            de meses anteriores, usá <strong>Actualizar monto</strong>.
          </span>
        </div>
      )}

      <div className="space-y-2">
        <Label htmlFor="fixed-expense-concept">Concepto</Label>
        <Input
          id="fixed-expense-concept"
          type="text"
          maxLength={CONCEPT_MAX_LENGTH}
          placeholder="Ej. Alquiler, Expensas, Internet, Spotify…"
          disabled={isSubmitting}
          value={conceptInput}
          onChange={(event) => setConceptInput(event.target.value)}
        />
        {isEditing && (
          <p className="text-xs text-muted-foreground">
            Si cambiás el concepto, también se renombrarán sus versiones históricas.
          </p>
        )}
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-2">
          <Label htmlFor="fixed-expense-amount">Monto</Label>
          <Input
            id="fixed-expense-amount"
            type="text"
            inputMode="decimal"
            autoComplete="off"
            placeholder="0,00"
            disabled={isSubmitting}
            value={amountInput}
            onChange={(event) => setAmountInput(event.target.value)}
            className="tabular-nums"
          />
        </div>

        <div className="space-y-2">
          <Label htmlFor="fixed-expense-currency">Moneda</Label>
          <Select
            id="fixed-expense-currency"
            disabled={isSubmitting}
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
        <div className="space-y-1.5">
          <Label htmlFor="fixed-expense-category">Categoría</Label>
          <Select
            id="fixed-expense-category"
            disabled={isSubmitting || isLoadingCategories}
            value={effectiveCategoryId}
            onChange={(event) => setSelectedCategoryId(event.target.value)}
          >
            <option value="" disabled>
              {isLoadingCategories ? "Cargando categorías…" : "Seleccioná una categoría"}
            </option>
            {selectableCategories.map((category) => (
              <option key={category.id_categoria} value={category.id_categoria}>
                {formatCategoryOptionLabel(category)}
              </option>
            ))}
          </Select>
        </div>

        <PaymentMethodFieldSelect
          id="fixed-expense-payment-method"
          value={selectedPaymentMethodId}
          onChange={setSelectedPaymentMethodId}
          paymentMethods={paymentMethods}
          currentPaymentMethodId={fixedExpense?.medio_pago_id}
          disabled={isSubmitting}
          isLoading={isLoadingPaymentMethods}
        />
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-2">
          <Label htmlFor="fixed-expense-start">Vigente desde</Label>
          <Input
            id="fixed-expense-start"
            type="date"
            min={MIN_MOVEMENT_DATE}
            max={MAX_MOVEMENT_DATE}
            disabled={isSubmitting}
            value={startDateInput}
            onChange={(event) => setStartDateInput(event.target.value)}
          />
        </div>

        <div className="space-y-2">
          <div className="flex items-center justify-between gap-2">
            <Label htmlFor="fixed-expense-end">
              Vigente hasta <span className="font-normal text-muted-foreground">(opcional)</span>
            </Label>
            {endDateInput && (
              <button
                type="button"
                className="inline-flex items-center gap-0.5 text-xs text-muted-foreground hover:text-foreground cursor-pointer"
                disabled={isSubmitting}
                onClick={() => setEndDateInput("")}
              >
                <X className="h-3 w-3" aria-hidden="true" />
                Quitar
              </button>
            )}
          </div>
          <Input
            id="fixed-expense-end"
            type="date"
            min={startDateInput || MIN_MOVEMENT_DATE}
            max={MAX_MOVEMENT_DATE}
            disabled={isSubmitting}
            value={endDateInput}
            onChange={(event) => setEndDateInput(event.target.value)}
          />
          <p className="text-xs text-muted-foreground">
            Dejalo vacío si sigue vigente; completalo para darlo de baja.
          </p>
        </div>
      </div>

      <DialogFooter className="pt-2">
        <Button type="button" variant="outline" disabled={isSubmitting} onClick={onClose}>
          Cancelar
        </Button>
        <Button
          type="submit"
          variant={isEditing ? "default" : "expense"}
          disabled={isSubmitting || isLoadingCategories || isLoadingPaymentMethods}
        >
          {isSubmitting ? (
            <>
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              Guardando…
            </>
          ) : isEditing ? (
            "Guardar cambios"
          ) : (
            "Guardar gasto fijo"
          )}
        </Button>
      </DialogFooter>
    </form>
  );
}

export function FixedExpenseFormDialog({
  open,
  onOpenChange,
  fixedExpense,
  defaultStartDate = getTodayArtIsoDate(),
  categories,
  isLoadingCategories = false,
  paymentMethods,
  isLoadingPaymentMethods = false,
}: FixedExpenseFormDialogProps) {
  const formKey = fixedExpense
    ? `edit-fixed-${fixedExpense.id_gasto_fijo}`
    : `new-fixed-${defaultStartDate}`;

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>
            {fixedExpense ? "Editar gasto fijo" : "Nuevo gasto fijo"}
          </DialogTitle>
          <DialogDescription>
            {fixedExpense
              ? "Corregí datos o definí una fecha de baja para esta vigencia."
              : "Registrá un gasto mensual recurrente en ARS o USD con su fecha de vigencia."}
          </DialogDescription>
        </DialogHeader>

        {open && (
          <FixedExpenseFormFields
            key={formKey}
            fixedExpense={fixedExpense}
            defaultStartDate={defaultStartDate}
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
