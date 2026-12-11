import { useState, type FormEvent } from "react";
import { AlertCircle, Loader2 } from "lucide-react";

import type { Income, IncomeType, MovementCurrency } from "@/features/movements/api";
import { DateRangeWarning } from "@/features/movements/DateRangeWarning";
import {
  useCreateIncomeMutation,
  useUpdateIncomeMutation,
} from "@/features/movements/queries";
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

const INCOME_TYPE_OPTIONS: readonly { value: IncomeType; label: string }[] = [
  { value: "sueldo", label: "Sueldo" },
  { value: "bono", label: "Bono" },
  { value: "otro", label: "Otro" },
];

const CURRENCY_OPTIONS: readonly { value: MovementCurrency; label: string }[] = [
  { value: "ARS", label: "ARS ($)" },
  { value: "USD", label: "USD (US$)" },
];

interface IncomeFormDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  income: Income | null;
  defaultDate?: string;
}

interface IncomeFormFieldsProps {
  income: Income | null;
  defaultDate: string;
  onClose: () => void;
}

function IncomeFormFields({ income, defaultDate, onClose }: IncomeFormFieldsProps) {
  const createMutation = useCreateIncomeMutation();
  const updateMutation = useUpdateIncomeMutation();
  const isEditing = income !== null;
  const isSubmitting = createMutation.isPending || updateMutation.isPending;

  const [conceptInput, setConceptInput] = useState(() => income?.concepto ?? "");
  const [tipo, setTipo] = useState<IncomeType>(() => income?.tipo ?? "sueldo");
  const [moneda, setMoneda] = useState<MovementCurrency>(() => income?.moneda ?? "ARS");
  const [amountInput, setAmountInput] = useState(() =>
    income ? formatMoneyForInput(income.monto) : "",
  );
  const [dateInput, setDateInput] = useState(() => (income ? income.fecha : defaultDate));
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const showDateWarning = isDateFarFromToday(dateInput);

  async function handleSubmit(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    setErrorMessage(null);

    const trimmedConcept = conceptInput.trim();
    if (!trimmedConcept) {
      setErrorMessage("Ingresá un concepto para el ingreso.");
      return;
    }

    const parsedAmount = parseMoneyInput(amountInput);
    if (!parsedAmount.ok) {
      setErrorMessage(parsedAmount.error);
      return;
    }

    if (!isIsoDateWithinMovementBounds(dateInput)) {
      setErrorMessage(`Elegí una fecha válida entre ${MIN_MOVEMENT_YEAR} y ${MAX_MOVEMENT_YEAR}.`);
      return;
    }

    try {
      if (isEditing) {
        await updateMutation.mutateAsync({
          id: income.id_ingreso,
          payload: {
            concepto: trimmedConcept,
            tipo,
            moneda,
            monto: parsedAmount.value,
            fecha: dateInput,
          },
        });
      } else {
        await createMutation.mutateAsync({
          concepto: trimmedConcept,
          tipo,
          moneda,
          monto: parsedAmount.value,
          fecha: dateInput,
        });
      }
      onClose();
    } catch (error) {
      setErrorMessage(
        getApiErrorMessage(error, "No se pudo guardar el ingreso. Intentá nuevamente."),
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

      <div className="space-y-2">
        <Label htmlFor="income-dialog-concept">Concepto</Label>
        <Input
          id="income-dialog-concept"
          type="text"
          maxLength={CONCEPT_MAX_LENGTH}
          placeholder="Ej. Sueldo mensual, aguinaldo, freelance…"
          disabled={isSubmitting}
          value={conceptInput}
          onChange={(event) => setConceptInput(event.target.value)}
        />
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-2">
          <Label htmlFor="income-dialog-amount">Monto</Label>
          <Input
            id="income-dialog-amount"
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
          <Label htmlFor="income-dialog-currency">Moneda</Label>
          <Select
            id="income-dialog-currency"
            disabled={isSubmitting}
            value={moneda}
            onChange={(event) => setMoneda(event.target.value as MovementCurrency)}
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
          <Label htmlFor="income-dialog-type">Tipo</Label>
          <Select
            id="income-dialog-type"
            disabled={isSubmitting}
            value={tipo}
            onChange={(event) => setTipo(event.target.value as IncomeType)}
          >
            {INCOME_TYPE_OPTIONS.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </Select>
        </div>

        <div className="space-y-2">
          <Label htmlFor="income-dialog-date">Fecha</Label>
          <Input
            id="income-dialog-date"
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

      <DialogFooter className="pt-2">
        <Button type="button" variant="outline" disabled={isSubmitting} onClick={onClose}>
          Cancelar
        </Button>
        <Button type="submit" disabled={isSubmitting}>
          {isSubmitting ? (
            <>
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              Guardando…
            </>
          ) : isEditing ? (
            "Guardar cambios"
          ) : (
            "Guardar ingreso"
          )}
        </Button>
      </DialogFooter>
    </form>
  );
}

export function IncomeFormDialog({
  open,
  onOpenChange,
  income,
  defaultDate = getTodayArtIsoDate(),
}: IncomeFormDialogProps) {
  const formKey = income ? `edit-income-${income.id_ingreso}` : `new-income-${defaultDate}`;

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{income ? "Editar ingreso" : "Nuevo ingreso"}</DialogTitle>
          <DialogDescription>
            {income
              ? "Modificá los datos del ingreso seleccionado."
              : "Registrá un ingreso en pesos argentinos o dólares."}
          </DialogDescription>
        </DialogHeader>

        {open && (
          <IncomeFormFields
            key={formKey}
            income={income}
            defaultDate={defaultDate}
            onClose={() => onOpenChange(false)}
          />
        )}
      </DialogContent>
    </Dialog>
  );
}
