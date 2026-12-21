import { useState, type FormEvent } from "react";
import { AlertCircle, Check, Loader2, Trash2 } from "lucide-react";

import type { BudgetConfig, BudgetUpsert } from "@/features/budgets/api";
import { getApiErrorMessage } from "@/shared/api/errors";
import { Button } from "@/shared/components/ui/button";
import { Input } from "@/shared/components/ui/input";
import { Label } from "@/shared/components/ui/label";
import { Select } from "@/shared/components/ui/select";
import {
  formatMoney,
  formatMoneyForInput,
  parseMoneyInput,
  type CurrencyCode,
} from "@/shared/lib/money";

interface GlobalDraft {
  monto: string;
  moneda: CurrencyCode;
}

interface GlobalBudgetFormSectionProps {
  globalBudget: BudgetConfig | null;
  isSaving: boolean;
  isDeleting: boolean;
  onSave: (payload: BudgetUpsert) => Promise<void>;
  onRequestDelete: () => void;
}

export function GlobalBudgetFormSection({
  globalBudget,
  isSaving,
  isDeleting,
  onSave,
  onRequestDelete,
}: GlobalBudgetFormSectionProps) {
  // `null` mirrors server values directly until the user modifies an input.
  const [draft, setDraft] = useState<GlobalDraft | null>(null);
  const [saved, setSaved] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const currentDraft: GlobalDraft = draft ?? {
    monto: globalBudget ? formatMoneyForInput(globalBudget.monto) : "",
    moneda: globalBudget?.moneda ?? "ARS",
  };
  const isBusy = isSaving || isDeleting;

  function handleChange(next: Partial<GlobalDraft>): void {
    setSaved(false);
    setErrorMessage(null);
    setDraft({ ...currentDraft, ...next });
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    setErrorMessage(null);
    setSaved(false);

    const parsed = parseMoneyInput(currentDraft.monto);
    if (!parsed.ok) {
      setErrorMessage(parsed.error);
      return;
    }

    try {
      await onSave({ monto: parsed.value, moneda: currentDraft.moneda });
      setDraft(null);
      setSaved(true);
    } catch (error) {
      setErrorMessage(getApiErrorMessage(error, "No se pudo guardar el tope global mensual."));
    }
  }

  return (
    <div className="space-y-3 rounded-lg border border-border bg-secondary/25 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold text-foreground">Tope de gasto global mensual</h3>
          <p className="text-xs text-muted-foreground">
            Incluye gastos fijos, cuotas y variables del mes. Se muestra como línea de referencia en
            Análisis y con proyección en Inicio.
          </p>
        </div>
        {globalBudget && (
          <span className="rounded-md bg-card px-2.5 py-1 text-xs font-semibold tabular-nums text-foreground ring-1 ring-border">
            Vigente: {formatMoney(globalBudget.monto, globalBudget.moneda)}
          </span>
        )}
      </div>

      <form
        onSubmit={(event) => void handleSubmit(event)}
        className="flex flex-col gap-2 sm:flex-row sm:items-end"
      >
        <div className="flex-1 space-y-1">
          <Label htmlFor="global-budget-amount" className="text-xs text-muted-foreground">
            Monto tope mensual
          </Label>
          <Input
            id="global-budget-amount"
            type="text"
            inputMode="decimal"
            placeholder={currentDraft.moneda === "USD" ? "Ej. 1200" : "Ej. 1500000"}
            disabled={isBusy}
            value={currentDraft.monto}
            onChange={(event) => handleChange({ monto: event.target.value })}
            className="tabular-nums"
          />
        </div>
        <div className="w-full space-y-1 sm:w-28">
          <Label htmlFor="global-budget-currency" className="text-xs text-muted-foreground">
            Moneda
          </Label>
          <Select
            id="global-budget-currency"
            disabled={isBusy}
            value={currentDraft.moneda}
            onChange={(event) => handleChange({ moneda: event.target.value as CurrencyCode })}
          >
            <option value="ARS">ARS</option>
            <option value="USD">USD</option>
          </Select>
        </div>
        <div className="flex items-center gap-2">
          <Button
            type="submit"
            size="sm"
            disabled={isBusy || !currentDraft.monto.trim()}
            className="min-h-11 flex-1 sm:h-10 sm:min-h-0 sm:flex-none sm:px-4"
          >
            {isSaving ? (
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            ) : (
              <Check className="h-4 w-4" aria-hidden="true" />
            )}
            {globalBudget ? "Actualizar" : "Definir tope"}
          </Button>
          {globalBudget && (
            <Button
              type="button"
              variant="ghost"
              size="sm"
              aria-label="Quitar tope global mensual"
              disabled={isBusy}
              onClick={() => {
                setSaved(false);
                onRequestDelete();
              }}
              className="min-h-11 text-muted-foreground hover:text-destructive sm:h-10 sm:min-h-0"
            >
              <Trash2 className="h-4 w-4" aria-hidden="true" />
              <span className="sm:hidden">Quitar</span>
            </Button>
          )}
        </div>
      </form>

      {errorMessage && (
        <p role="alert" className="flex items-center gap-2 text-xs text-destructive">
          <AlertCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          {errorMessage}
        </p>
      )}
      {saved && (
        <p className="flex items-center gap-1.5 text-xs font-medium text-income">
          <Check className="h-3.5 w-3.5" aria-hidden="true" /> Tope global mensual guardado.
        </p>
      )}
    </div>
  );
}
