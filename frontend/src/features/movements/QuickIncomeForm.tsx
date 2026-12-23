import { useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { AlertCircle, Loader2 } from "lucide-react";

import type { IncomeCreate, IncomeType, MovementCurrency } from "@/features/movements/api";
import { DateRangeWarning } from "@/features/movements/DateRangeWarning";
import { QuickDateEditor, QuickDateToggle } from "@/features/movements/QuickDateControls";
import { getApiErrorMessage } from "@/shared/api/errors";
import { SegmentedToggle } from "@/shared/components/SegmentedToggle";
import { Button } from "@/shared/components/ui/button";
import { DialogFooter } from "@/shared/components/ui/dialog";
import { Input } from "@/shared/components/ui/input";
import { Label } from "@/shared/components/ui/label";
import {
  isDateFarFromToday,
  isIsoDateWithinMovementBounds,
  MAX_MOVEMENT_YEAR,
  MIN_MOVEMENT_YEAR,
} from "@/shared/lib/dates";
import { parseMoneyInput } from "@/shared/lib/money";
import { cn } from "@/shared/lib/utils";

const CONCEPT_MAX_LENGTH = 120;

const CURRENCY_OPTIONS = [
  { value: "ARS" as const, label: "ARS" },
  { value: "USD" as const, label: "USD" },
] as const;

const INCOME_TYPE_OPTIONS: readonly { value: IncomeType; label: string }[] = [
  { value: "sueldo", label: "Sueldo" },
  { value: "bono", label: "Bono" },
  { value: "otro", label: "Otro" },
];

interface QuickIncomeFormProps {
  defaultDate: string;
  isSubmitting: boolean;
  onSubmitIncome: (payload: IncomeCreate) => Promise<unknown>;
  onClose: () => void;
}

export function QuickIncomeForm({
  defaultDate,
  isSubmitting,
  onSubmitIncome,
  onClose,
}: QuickIncomeFormProps) {
  const amountInputRef = useRef<HTMLInputElement>(null);
  const conceptInputRef = useRef<HTMLInputElement>(null);
  const [amountInput, setAmountInput] = useState("");
  const [moneda, setMoneda] = useState<MovementCurrency>("ARS");
  const [tipo, setTipo] = useState<IncomeType>("sueldo");
  const [conceptInput, setConceptInput] = useState("");
  const [customDate, setCustomDate] = useState<string | null>(null);
  const [isDateEditorOpen, setIsDateEditorOpen] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const dateInput = customDate ?? defaultDate;
  const showDateWarning = isDateFarFromToday(dateInput, defaultDate);

  function handleAmountKeyDown(event: KeyboardEvent<HTMLInputElement>): void {
    if (event.key === "Enter" && !conceptInput.trim()) {
      // Advance directly to Concept instead of triggering premature required-field validation.
      event.preventDefault();
      conceptInputRef.current?.focus();
    }
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    setErrorMessage(null);

    const parsedAmount = parseMoneyInput(amountInput);
    if (!parsedAmount.ok) {
      setErrorMessage(parsedAmount.error);
      amountInputRef.current?.focus();
      return;
    }

    const trimmedConcept = conceptInput.trim();
    if (!trimmedConcept) {
      setErrorMessage("Ingresá un concepto para el ingreso.");
      conceptInputRef.current?.focus();
      return;
    }

    if (!isIsoDateWithinMovementBounds(dateInput)) {
      setErrorMessage(`Elegí una fecha válida entre ${MIN_MOVEMENT_YEAR} y ${MAX_MOVEMENT_YEAR}.`);
      return;
    }

    try {
      await onSubmitIncome({
        monto: parsedAmount.value,
        moneda,
        tipo,
        concepto: trimmedConcept,
        fecha: dateInput,
      });
      onClose();
    } catch (error) {
      setErrorMessage(
        getApiErrorMessage(
          error,
          "No se pudo guardar el ingreso. Verificá tu conexión e intentá nuevamente.",
        ),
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
        <div className="flex items-center justify-between gap-2">
          <Label htmlFor="quick-income-amount">Monto ({moneda})</Label>
          <SegmentedToggle
            value={moneda}
            options={CURRENCY_OPTIONS}
            ariaLabel="Moneda del ingreso"
            disabled={isSubmitting}
            onChange={setMoneda}
          />
        </div>
        <div className="relative">
          <span
            aria-hidden="true"
            className="pointer-events-none absolute top-1/2 left-3.5 -translate-y-1/2 text-lg font-medium text-muted-foreground"
          >
            {moneda === "USD" ? "US$" : "$"}
          </span>
          <Input
            ref={amountInputRef}
            id="quick-income-amount"
            name="monto"
            type="text"
            inputMode="decimal"
            enterKeyHint="next"
            autoComplete="off"
            autoCorrect="off"
            spellCheck={false}
            autoFocus
            placeholder="0,00"
            disabled={isSubmitting}
            value={amountInput}
            onChange={(event) => setAmountInput(event.target.value)}
            onKeyDown={handleAmountKeyDown}
            className={cn(
              "h-14 text-2xl font-semibold tabular-nums md:h-12 md:text-xl",
              moneda === "USD" ? "pl-13" : "pl-8",
            )}
          />
        </div>
      </div>

      <div className="space-y-2">
        <Label>Tipo</Label>
        <div role="group" aria-label="Tipo de ingreso" className="flex flex-wrap gap-2">
          {INCOME_TYPE_OPTIONS.map((option) => {
            const isSelected = tipo === option.value;
            return (
              <button
                key={option.value}
                type="button"
                aria-pressed={isSelected}
                disabled={isSubmitting}
                onClick={() => setTipo(option.value)}
                className={cn(
                  "min-h-11 cursor-pointer rounded-full border px-4 py-2 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:pointer-events-none disabled:opacity-50 sm:min-h-9 sm:px-3.5 sm:py-1.5 sm:text-xs",
                  isSelected
                    ? "border-primary bg-primary text-primary-foreground shadow-xs"
                    : "border-input bg-card text-foreground hover:bg-secondary",
                )}
              >
                {option.label}
              </button>
            );
          })}
        </div>
      </div>

      <div className="space-y-3">
        <div className="space-y-2">
          <div className="flex items-center justify-between gap-2">
            <Label htmlFor="quick-income-concept">Concepto</Label>
            {!isDateEditorOpen && (
              <QuickDateToggle
                dateInput={dateInput}
                defaultDate={defaultDate}
                disabled={isSubmitting}
                onOpenEditor={() => setIsDateEditorOpen(true)}
              />
            )}
          </div>
          <Input
            ref={conceptInputRef}
            id="quick-income-concept"
            name="concepto"
            type="text"
            enterKeyHint="done"
            maxLength={CONCEPT_MAX_LENGTH}
            placeholder="Ej. Sueldo, aguinaldo, freelance…"
            disabled={isSubmitting}
            value={conceptInput}
            onChange={(event) => setConceptInput(event.target.value)}
          />
        </div>

        {isDateEditorOpen && (
          <QuickDateEditor
            id="quick-income-date"
            dateInput={dateInput}
            defaultDate={defaultDate}
            disabled={isSubmitting}
            onChange={setCustomDate}
          />
        )}
      </div>

      <DateRangeWarning visible={showDateWarning} />

      <DialogFooter className="pt-1">
        <Button type="button" variant="outline" disabled={isSubmitting} onClick={onClose}>
          Cancelar
        </Button>
        <Button
          type="submit"
          size="lg"
          disabled={isSubmitting}
          className="md:h-10 md:px-4 md:text-sm"
        >
          {isSubmitting ? (
            <>
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              Guardando…
            </>
          ) : (
            "Guardar ingreso"
          )}
        </Button>
      </DialogFooter>
    </form>
  );
}
