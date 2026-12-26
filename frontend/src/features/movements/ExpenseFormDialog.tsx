import { useState, type FormEvent } from "react";
import { AlertCircle, Loader2, Trash2 } from "lucide-react";

import {
  formatCategoryOptionLabel,
  selectSelectableCategories,
  type Category,
} from "@/features/categories";
import type { VariableExpense } from "@/features/movements/api";
import { DateRangeWarning } from "@/features/movements/DateRangeWarning";
import {
  useCreateExpenseMutation,
  useUpdateExpenseMutation,
} from "@/features/movements/queries";
import {
  parseOptionalPaymentMethodId,
  PaymentMethodFieldSelect,
  type PaymentMethod,
} from "@/features/payment-methods";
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
import {
  getTodayArtIsoDate,
  isDateFarFromToday,
  isIsoDateWithinMovementBounds,
  MAX_MOVEMENT_DATE,
  MAX_MOVEMENT_YEAR,
  MIN_MOVEMENT_DATE,
  MIN_MOVEMENT_YEAR,
} from "@/shared/lib/dates";
import { formatMoneyForInput, parseMoneyInput } from "@/shared/lib/money";

const CONCEPT_MAX_LENGTH = 120;

interface ExpenseFormDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  expense: VariableExpense | null;
  defaultDate?: string;
  categories: readonly Category[];
  isLoadingCategories?: boolean;
  paymentMethods: readonly PaymentMethod[];
  isLoadingPaymentMethods?: boolean;
  onDelete?: (expense: VariableExpense) => void;
}

interface ExpenseFormFieldsProps {
  expense: VariableExpense | null;
  defaultDate: string;
  categories: readonly Category[];
  isLoadingCategories: boolean;
  paymentMethods: readonly PaymentMethod[];
  isLoadingPaymentMethods: boolean;
  onDelete?: (expense: VariableExpense) => void;
  onClose: () => void;
}

function ExpenseFormFields({
  expense,
  defaultDate,
  categories,
  isLoadingCategories,
  paymentMethods,
  isLoadingPaymentMethods,
  onDelete,
  onClose,
}: ExpenseFormFieldsProps) {
  const createMutation = useCreateExpenseMutation();
  const updateMutation = useUpdateExpenseMutation();
  const isEditing = expense !== null;
  const isSubmitting = createMutation.isPending || updateMutation.isPending;

  const [amountInput, setAmountInput] = useState(() =>
    expense ? formatMoneyForInput(expense.monto) : "",
  );
  const [selectedCategoryId, setSelectedCategoryId] = useState<string>(() =>
    expense ? String(expense.categoria_id) : "",
  );
  const [selectedPaymentMethodId, setSelectedPaymentMethodId] = useState<string>(() =>
    expense?.medio_pago_id != null ? String(expense.medio_pago_id) : "",
  );
  const [dateInput, setDateInput] = useState(() => (expense ? expense.fecha : defaultDate));
  const [conceptInput, setConceptInput] = useState(() => expense?.concepto ?? "");
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const selectableCategories = selectSelectableCategories(categories, expense?.categoria_id);

  // Automatically default to the first active category once async categories finish loading.
  const effectiveCategoryId =
    selectedCategoryId ||
    (!isEditing && selectableCategories[0] ? String(selectableCategories[0].id_categoria) : "");

  const showDateWarning = isDateFarFromToday(dateInput);

  async function handleSubmit(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    setErrorMessage(null);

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

    if (!isIsoDateWithinMovementBounds(dateInput)) {
      setErrorMessage(`Elegí una fecha válida entre ${MIN_MOVEMENT_YEAR} y ${MAX_MOVEMENT_YEAR}.`);
      return;
    }

    const trimmedConcept = conceptInput.trim();
    const conceptValue = trimmedConcept.length > 0 ? trimmedConcept : null;
    const paymentMethodId = parseOptionalPaymentMethodId(selectedPaymentMethodId);

    try {
      if (isEditing) {
        await updateMutation.mutateAsync({
          id: expense.id_gasto_variable,
          payload: {
            monto: parsedAmount.value,
            categoria_id: parsedCategoryId,
            medio_pago_id: paymentMethodId,
            fecha: dateInput,
            concepto: conceptValue,
          },
        });
      } else {
        await createMutation.mutateAsync({
          monto: parsedAmount.value,
          categoria_id: parsedCategoryId,
          medio_pago_id: paymentMethodId,
          fecha: dateInput,
          concepto: conceptValue,
        });
      }
      onClose();
    } catch (error) {
      setErrorMessage(
        getApiErrorMessage(error, "No se pudo guardar el gasto. Intentá nuevamente."),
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

      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-2">
          <Label htmlFor="expense-dialog-amount">Monto (ARS)</Label>
          <Input
            id="expense-dialog-amount"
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
          <Label htmlFor="expense-dialog-date">Fecha</Label>
          <Input
            id="expense-dialog-date"
            type="date"
            min={MIN_MOVEMENT_DATE}
            max={MAX_MOVEMENT_DATE}
            disabled={isSubmitting}
            value={dateInput}
            onChange={(event) => setDateInput(event.target.value)}
          />
        </div>
      </div>

      <DateRangeWarning visible={showDateWarning} />

      <div className="space-y-2">
        <Label htmlFor="expense-dialog-category">Categoría</Label>
        <Select
          id="expense-dialog-category"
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
        id="expense-dialog-payment-method"
        value={selectedPaymentMethodId}
        onChange={setSelectedPaymentMethodId}
        paymentMethods={paymentMethods}
        currentPaymentMethodId={expense?.medio_pago_id}
        preferredGroup="non-credit"
        disabled={isSubmitting}
        isLoading={isLoadingPaymentMethods}
      />

      <div className="space-y-2">
        <Label htmlFor="expense-dialog-concept">
          Concepto <span className="font-normal text-muted-foreground">(opcional)</span>
        </Label>
        <Input
          id="expense-dialog-concept"
          type="text"
          maxLength={CONCEPT_MAX_LENGTH}
          placeholder="Ej. Supermercado, farmacia…"
          disabled={isSubmitting}
          value={conceptInput}
          onChange={(event) => setConceptInput(event.target.value)}
        />
      </div>

      <DialogFooter className="gap-2 pt-2 sm:justify-between">
        {isEditing && onDelete ? (
          <Button
            type="button"
            variant="ghost"
            disabled={isSubmitting}
            onClick={() => onDelete(expense)}
            className="text-muted-foreground hover:text-destructive sm:mr-auto"
          >
            <Trash2 className="h-4 w-4" aria-hidden="true" />
            Eliminar
          </Button>
        ) : (
          <span className="hidden sm:block" />
        )}

        <div className="flex flex-col-reverse gap-2 sm:flex-row">
          <Button type="button" variant="outline" disabled={isSubmitting} onClick={onClose}>
            Cancelar
          </Button>
          <Button
            type="submit"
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
              "Guardar gasto"
            )}
          </Button>
        </div>
      </DialogFooter>
    </form>
  );
}

export function ExpenseFormDialog({
  open,
  onOpenChange,
  expense,
  defaultDate = getTodayArtIsoDate(),
  categories,
  isLoadingCategories = false,
  paymentMethods,
  isLoadingPaymentMethods = false,
  onDelete,
}: ExpenseFormDialogProps) {
  const formKey = expense
    ? `edit-expense-${expense.id_gasto_variable}`
    : `new-expense-${defaultDate}`;

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{expense ? "Editar gasto variable" : "Nuevo gasto variable"}</DialogTitle>
          <DialogDescription>
            {expense
              ? "Actualizá los datos del movimiento seleccionado."
              : "Cargá un gasto variable en pesos argentinos."}
          </DialogDescription>
        </DialogHeader>

        {open && (
          <ExpenseFormFields
            key={formKey}
            expense={expense}
            defaultDate={defaultDate}
            categories={categories}
            isLoadingCategories={isLoadingCategories}
            paymentMethods={paymentMethods}
            isLoadingPaymentMethods={isLoadingPaymentMethods}
            onDelete={onDelete}
            onClose={() => onOpenChange(false)}
          />
        )}
      </DialogContent>
    </Dialog>
  );
}
