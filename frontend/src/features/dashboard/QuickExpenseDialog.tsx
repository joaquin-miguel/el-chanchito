import { useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { AlertCircle, Calendar, Loader2 } from "lucide-react";

import { selectSelectableCategories, useCategoriesQuery } from "@/features/categories";
import { DateRangeWarning, useCreateExpenseMutation } from "@/features/movements";
import {
  parseOptionalPaymentMethodId,
  PaymentMethodFieldSelect,
  selectSelectablePaymentMethods,
  usePaymentMethodsQuery,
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
import {
  formatShortDisplayDate,
  isDateFarFromToday,
  isIsoDateWithinMovementBounds,
  MAX_MOVEMENT_DATE,
  MAX_MOVEMENT_YEAR,
  MIN_MOVEMENT_DATE,
  MIN_MOVEMENT_YEAR,
} from "@/shared/lib/dates";
import { parseMoneyInput } from "@/shared/lib/money";
import { cn } from "@/shared/lib/utils";

const CONCEPT_MAX_LENGTH = 120;

interface QuickExpenseDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  defaultDate: string;
}

interface QuickExpenseFormBodyProps {
  defaultDate: string;
  onClose: () => void;
}

function QuickExpenseFormBody({ defaultDate, onClose }: QuickExpenseFormBodyProps) {
  const {
    data: categories = [],
    isLoading: isLoadingCategories,
    isError: isCategoriesError,
  } = useCategoriesQuery();
  const activeCategories = selectSelectableCategories(categories);
  const { data: paymentMethods = [] } = usePaymentMethodsQuery();
  const activePaymentMethods = selectSelectablePaymentMethods(paymentMethods);
  const createExpenseMutation = useCreateExpenseMutation();

  const amountInputRef = useRef<HTMLInputElement>(null);
  const [amountInput, setAmountInput] = useState("");
  const [selectedCategoryId, setSelectedCategoryId] = useState<number | null>(null);
  const [selectedPaymentMethodId, setSelectedPaymentMethodId] = useState("");
  // Keep `null` while untouched so an overnight ART rollover updates `defaultDate` automatically.
  const [customDate, setCustomDate] = useState<string | null>(null);
  const [isDateEditorOpen, setIsDateEditorOpen] = useState(false);
  const [conceptInput, setConceptInput] = useState("");
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const effectiveSelectedCategoryId =
    selectedCategoryId !== null &&
    activeCategories.some((category) => category.id_categoria === selectedCategoryId)
      ? selectedCategoryId
      : null;

  const effectiveSelectedPaymentMethodId =
    selectedPaymentMethodId &&
    activePaymentMethods.some(
      (method) => String(method.id_medio_pago) === selectedPaymentMethodId,
    )
      ? selectedPaymentMethodId
      : "";

  const dateInput = customDate ?? defaultDate;
  const isTodaySelected = dateInput === defaultDate;
  const showDateWarning = isDateFarFromToday(dateInput, defaultDate);

  function handleAmountKeyDown(event: KeyboardEvent<HTMLInputElement>): void {
    if (event.key === "Enter" && effectiveSelectedCategoryId === null) {
      // Dismiss the soft keyboard instead of failing validation so category pills stay immediately reachable.
      event.preventDefault();
      event.currentTarget.blur();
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

    if (effectiveSelectedCategoryId === null) {
      setErrorMessage("Elegí una categoría para el gasto.");
      return;
    }

    if (!isIsoDateWithinMovementBounds(dateInput)) {
      setErrorMessage(`Elegí una fecha válida entre ${MIN_MOVEMENT_YEAR} y ${MAX_MOVEMENT_YEAR}.`);
      return;
    }

    const trimmedConcept = conceptInput.trim();

    try {
      await createExpenseMutation.mutateAsync({
        monto: parsedAmount.value,
        categoria_id: effectiveSelectedCategoryId,
        medio_pago_id: parseOptionalPaymentMethodId(effectiveSelectedPaymentMethodId),
        fecha: dateInput,
        concepto: trimmedConcept.length > 0 ? trimmedConcept : null,
      });
      onClose();
    } catch (error) {
      setErrorMessage(
        getApiErrorMessage(
          error,
          "No se pudo guardar el gasto. Verificá tu conexión e intentá nuevamente.",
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
        <Label htmlFor="quick-expense-amount">Monto (ARS)</Label>
        <div className="relative">
          <span
            aria-hidden="true"
            className="pointer-events-none absolute top-1/2 left-3.5 -translate-y-1/2 text-xl font-medium text-muted-foreground"
          >
            $
          </span>
          <Input
            ref={amountInputRef}
            id="quick-expense-amount"
            name="monto"
            type="text"
            inputMode="decimal"
            enterKeyHint="next"
            autoComplete="off"
            autoCorrect="off"
            spellCheck={false}
            autoFocus
            placeholder="0,00"
            disabled={createExpenseMutation.isPending}
            value={amountInput}
            onChange={(event) => setAmountInput(event.target.value)}
            onKeyDown={handleAmountKeyDown}
            className="h-14 pl-8 text-2xl font-semibold tabular-nums md:h-12 md:text-xl"
          />
        </div>
      </div>

      <div className="space-y-2">
        <Label>Categoría</Label>
        {isLoadingCategories ? (
          <div className="flex items-center gap-2 py-2 text-sm text-muted-foreground">
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            <span>Cargando categorías…</span>
          </div>
        ) : isCategoriesError ? (
          <p className="text-sm text-destructive">No se pudieron cargar las categorías.</p>
        ) : (
          <div role="group" aria-label="Seleccionar categoría" className="flex flex-wrap gap-2">
            {activeCategories.map((category) => {
              const isSelected = effectiveSelectedCategoryId === category.id_categoria;
              return (
                <button
                  key={category.id_categoria}
                  type="button"
                  aria-pressed={isSelected}
                  disabled={createExpenseMutation.isPending}
                  onClick={() => setSelectedCategoryId(category.id_categoria)}
                  className={cn(
                    "min-h-11 cursor-pointer rounded-full border px-4 py-2 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:pointer-events-none disabled:opacity-50 sm:min-h-9 sm:px-3 sm:py-1.5 sm:text-xs",
                    isSelected
                      ? "border-primary bg-primary text-primary-foreground shadow-xs"
                      : "border-input bg-card text-foreground hover:bg-secondary",
                  )}
                >
                  {category.nombre}
                </button>
              );
            })}
          </div>
        )}
      </div>

      <div className="space-y-3">
        <div className="space-y-2">
          <div className="flex items-center justify-between gap-2">
            <Label htmlFor="quick-expense-concept">
              Concepto <span className="font-normal text-muted-foreground">(opcional)</span>
            </Label>
            {!isDateEditorOpen && (
              <button
                type="button"
                disabled={createExpenseMutation.isPending}
                onClick={() => setIsDateEditorOpen(true)}
                className="inline-flex min-h-11 cursor-pointer items-center gap-1.5 rounded-md px-2.5 text-xs font-medium text-muted-foreground transition-colors hover:bg-secondary hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring sm:min-h-9 sm:px-2"
              >
                <Calendar className="h-3.5 w-3.5" aria-hidden="true" />
                <span>
                  {isTodaySelected
                    ? `Hoy (${formatShortDisplayDate(dateInput)})`
                    : formatShortDisplayDate(dateInput)}
                </span>
                <span className="text-primary">· Cambiar</span>
              </button>
            )}
          </div>
          <Input
            id="quick-expense-concept"
            name="concepto"
            type="text"
            enterKeyHint="done"
            maxLength={CONCEPT_MAX_LENGTH}
            placeholder="Ej. Café, súper, subte…"
            disabled={createExpenseMutation.isPending}
            value={conceptInput}
            onChange={(event) => setConceptInput(event.target.value)}
          />
        </div>

        {activePaymentMethods.length > 0 && (
          <PaymentMethodFieldSelect
            id="quick-expense-payment-method"
            value={effectiveSelectedPaymentMethodId}
            onChange={setSelectedPaymentMethodId}
            paymentMethods={activePaymentMethods}
            disabled={createExpenseMutation.isPending}
          />
        )}

        {isDateEditorOpen && (
          <div className="space-y-2">
            <div className="flex items-center justify-between gap-2">
              <Label htmlFor="quick-expense-date">Fecha</Label>
              {!isTodaySelected && (
                <button
                  type="button"
                  disabled={createExpenseMutation.isPending}
                  onClick={() => setCustomDate(null)}
                  className="inline-flex min-h-11 cursor-pointer items-center rounded-md px-2 text-xs font-medium text-primary hover:underline sm:min-h-9"
                >
                  Volver a hoy
                </button>
              )}
            </div>
            <Input
              id="quick-expense-date"
              name="fecha"
              type="date"
              min={MIN_MOVEMENT_DATE}
              max={MAX_MOVEMENT_DATE}
              disabled={createExpenseMutation.isPending}
              value={dateInput}
              onChange={(event) => setCustomDate(event.target.value)}
            />
          </div>
        )}
      </div>

      <DateRangeWarning visible={showDateWarning} />

      <DialogFooter className="pt-1">
        <Button
          type="button"
          variant="outline"
          disabled={createExpenseMutation.isPending}
          onClick={onClose}
        >
          Cancelar
        </Button>
        <Button
          type="submit"
          variant="expense"
          size="lg"
          disabled={createExpenseMutation.isPending || isLoadingCategories}
          className="md:h-10 md:px-4 md:text-sm"
        >
          {createExpenseMutation.isPending ? (
            <>
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              Guardando…
            </>
          ) : (
            "Guardar gasto"
          )}
        </Button>
      </DialogFooter>
    </form>
  );
}

export function QuickExpenseDialog({
  open,
  onOpenChange,
  defaultDate,
}: QuickExpenseDialogProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-lg">
        <DialogHeader>
          <DialogTitle>Carga rápida de gasto</DialogTitle>
          <DialogDescription>
            Monto y categoría alcanzan para registrar un gasto variable en segundos.
          </DialogDescription>
        </DialogHeader>

        {open && (
          <QuickExpenseFormBody
            defaultDate={defaultDate}
            onClose={() => onOpenChange(false)}
          />
        )}
      </DialogContent>
    </Dialog>
  );
}
