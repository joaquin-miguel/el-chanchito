import { useState, type FormEvent } from "react";
import { AlertCircle, Loader2 } from "lucide-react";

import {
  INVESTMENT_TYPE_LABELS,
  type Investment,
  type InvestmentType,
} from "@/features/investments/api";
import {
  useCreateInvestmentMutation,
  useUpdateInvestmentMutation,
} from "@/features/investments/queries";
import { DOLLAR_RATE_LABELS, useCurrentRateQuery } from "@/features/rates";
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
  isIsoDateWithinMovementBounds,
  MAX_MOVEMENT_DATE,
  MAX_MOVEMENT_YEAR,
  MIN_MOVEMENT_DATE,
  MIN_MOVEMENT_YEAR,
} from "@/shared/lib/dates";
import {
  formatMoneyForInput,
  formatRate,
  formatRateForInput,
  parseMoneyInput,
  parseRateInput,
} from "@/shared/lib/money";

const INVESTMENT_TYPE_OPTIONS: readonly InvestmentType[] = ["compra_usd", "venta_usd", "otro"];

interface InvestmentFormDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  investment: Investment | null;
  defaultDate?: string;
}

interface InvestmentFormFieldsProps {
  investment: Investment | null;
  defaultDate: string;
  onClose: () => void;
}

function InvestmentFormFields({
  investment,
  defaultDate,
  onClose,
}: InvestmentFormFieldsProps) {
  const createMutation = useCreateInvestmentMutation();
  const updateMutation = useUpdateInvestmentMutation();
  const currentRateQuery = useCurrentRateQuery();
  const isEditing = investment !== null;
  const isSubmitting = createMutation.isPending || updateMutation.isPending;

  const [tipo, setTipo] = useState<InvestmentType>(() => investment?.tipo ?? "compra_usd");
  const [dateInput, setDateInput] = useState(() => investment?.fecha ?? defaultDate);
  const [montoArsInput, setMontoArsInput] = useState(() =>
    investment ? formatMoneyForInput(investment.monto_ars) : "",
  );
  const [montoUsdInput, setMontoUsdInput] = useState(() =>
    investment ? formatMoneyForInput(investment.monto_usd) : "",
  );
  const [rateInput, setRateInput] = useState(() =>
    investment ? formatRateForInput(investment.cotizacion) : "",
  );
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const referenceQuote = currentRateQuery.data;

  async function handleSubmit(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    setErrorMessage(null);

    if (!isIsoDateWithinMovementBounds(dateInput)) {
      setErrorMessage(`Elegí una fecha válida entre ${MIN_MOVEMENT_YEAR} y ${MAX_MOVEMENT_YEAR}.`);
      return;
    }

    const parsedArs = parseMoneyInput(montoArsInput);
    if (!parsedArs.ok) {
      setErrorMessage(`Monto ARS: ${parsedArs.error}`);
      return;
    }

    const parsedUsd = parseMoneyInput(montoUsdInput);
    if (!parsedUsd.ok) {
      setErrorMessage(`Monto USD: ${parsedUsd.error}`);
      return;
    }

    const trimmedRate = rateInput.trim();
    let canonicalRate: string | undefined;
    if (trimmedRate || isEditing) {
      const parsedRate = parseRateInput(trimmedRate);
      if (!parsedRate.ok) {
        setErrorMessage(parsedRate.error);
        return;
      }
      canonicalRate = parsedRate.value;
    }

    try {
      if (isEditing) {
        await updateMutation.mutateAsync({
          id: investment.id_inversion,
          payload: {
            fecha: dateInput,
            tipo,
            monto_ars: parsedArs.value,
            monto_usd: parsedUsd.value,
            cotizacion: canonicalRate,
          },
        });
      } else {
        await createMutation.mutateAsync({
          fecha: dateInput,
          tipo,
          monto_ars: parsedArs.value,
          monto_usd: parsedUsd.value,
          ...(canonicalRate !== undefined ? { cotizacion: canonicalRate } : {}),
        });
      }
      onClose();
    } catch (error) {
      setErrorMessage(
        getApiErrorMessage(error, "No se pudo guardar la inversión. Revisá los datos."),
      );
    }
  }

  return (
    <form onSubmit={(event) => void handleSubmit(event)} className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-1.5">
          <Label htmlFor="investment-type">Tipo de operación</Label>
          <Select
            id="investment-type"
            value={tipo}
            disabled={isSubmitting}
            onChange={(event) => setTipo(event.target.value as InvestmentType)}
          >
            {INVESTMENT_TYPE_OPTIONS.map((option) => (
              <option key={option} value={option}>
                {INVESTMENT_TYPE_LABELS[option]}
              </option>
            ))}
          </Select>
        </div>

        <div className="space-y-1.5">
          <Label htmlFor="investment-date">Fecha</Label>
          <Input
            id="investment-date"
            type="date"
            min={MIN_MOVEMENT_DATE}
            max={MAX_MOVEMENT_DATE}
            value={dateInput}
            disabled={isSubmitting}
            required
            onChange={(event) => setDateInput(event.target.value)}
          />
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-1.5">
          <Label htmlFor="investment-ars">Monto en ARS ($)</Label>
          <Input
            id="investment-ars"
            inputMode="decimal"
            placeholder="Ej. 120000"
            value={montoArsInput}
            disabled={isSubmitting}
            required
            onChange={(event) => setMontoArsInput(event.target.value)}
          />
        </div>

        <div className="space-y-1.5">
          <Label htmlFor="investment-usd">Monto en USD (US$)</Label>
          <Input
            id="investment-usd"
            inputMode="decimal"
            placeholder="Ej. 100"
            value={montoUsdInput}
            disabled={isSubmitting}
            required
            onChange={(event) => setMontoUsdInput(event.target.value)}
          />
        </div>
      </div>

      <div className="space-y-1.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <Label htmlFor="investment-rate">
            Cotización ARS/USD {isEditing ? "" : "(opcional)"}
          </Label>
          {referenceQuote && (
            <button
              type="button"
              disabled={isSubmitting}
              onClick={() => setRateInput(formatRateForInput(referenceQuote.venta))}
              className="text-xs font-medium text-primary hover:underline"
            >
              Usar {DOLLAR_RATE_LABELS[referenceQuote.tipo]} ({formatRate(referenceQuote.venta)})
            </button>
          )}
        </div>
        <Input
          id="investment-rate"
          inputMode="decimal"
          placeholder={isEditing ? "Ej. 1195,50" : "Auto: ARS / USD"}
          value={rateInput}
          disabled={isSubmitting}
          required={isEditing}
          onChange={(event) => setRateInput(event.target.value)}
        />
        {!isEditing && (
          <p className="text-xs text-muted-foreground">
            Si lo dejás vacío se calcula automáticamente como ARS / USD con redondeo exacto.
          </p>
        )}
      </div>

      {errorMessage && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-md border border-destructive/30 bg-destructive/10 px-3 py-2 text-sm text-destructive"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{errorMessage}</span>
        </div>
      )}

      <DialogFooter>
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
            "Guardar inversión"
          )}
        </Button>
      </DialogFooter>
    </form>
  );
}

export function InvestmentFormDialog({
  open,
  onOpenChange,
  investment,
  defaultDate,
}: InvestmentFormDialogProps) {
  const resolvedDefaultDate = defaultDate ?? getTodayArtIsoDate();
  const formKey = investment ? `edit-${investment.id_inversion}` : `new-${resolvedDefaultDate}`;

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{investment ? "Editar inversión" : "Nueva inversión"}</DialogTitle>
          <DialogDescription>
            Registrá compras/ventas de USD u otras operaciones expresadas en ARS y USD.
          </DialogDescription>
        </DialogHeader>

        {open && (
          <InvestmentFormFields
            key={formKey}
            investment={investment}
            defaultDate={resolvedDefaultDate}
            onClose={() => onOpenChange(false)}
          />
        )}
      </DialogContent>
    </Dialog>
  );
}
