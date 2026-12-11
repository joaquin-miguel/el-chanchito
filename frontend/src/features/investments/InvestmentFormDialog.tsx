import { useState, type FormEvent } from "react";
import { AlertCircle, Loader2 } from "lucide-react";

import {
  INVESTMENT_TYPE_LABELS,
  useCreateInvestmentMutation,
  useUpdateInvestmentMutation,
  type Investment,
  type InvestmentType,
} from "@/features/investments/api";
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

const TYPES: readonly InvestmentType[] = ["compra_usd", "venta_usd", "otro"];

interface InvestmentFormDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  investment: Investment | null;
  defaultDate?: string;
}

function InvestmentForm({
  investment,
  defaultDate,
  onClose,
}: {
  investment: Investment | null;
  defaultDate: string;
  onClose: () => void;
}) {
  const createMutation = useCreateInvestmentMutation();
  const updateMutation = useUpdateInvestmentMutation();
  const referenceQuote = useCurrentRateQuery().data;
  const isEditing = investment !== null;
  const isSubmitting = createMutation.isPending || updateMutation.isPending;

  const [tipo, setTipo] = useState<InvestmentType>(investment?.tipo ?? "compra_usd");
  const [fecha, setFecha] = useState(investment?.fecha ?? defaultDate);
  const [montoArs, setMontoArs] = useState(investment ? formatMoneyForInput(investment.monto_ars) : "");
  const [montoUsd, setMontoUsd] = useState(investment ? formatMoneyForInput(investment.monto_usd) : "");
  const [cotizacion, setCotizacion] = useState(investment ? formatRateForInput(investment.cotizacion) : "");
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    setError(null);

    if (!isIsoDateWithinMovementBounds(fecha)) {
      setError(`Elegí una fecha válida entre ${MIN_MOVEMENT_YEAR} y ${MAX_MOVEMENT_YEAR}.`);
      return;
    }
    const ars = parseMoneyInput(montoArs);
    if (!ars.ok) return setError(`Monto ARS: ${ars.error}`);
    const usd = parseMoneyInput(montoUsd);
    if (!usd.ok) return setError(`Monto USD: ${usd.error}`);

    let rateValue: string | undefined;
    if (cotizacion.trim() || isEditing) {
      const rate = parseRateInput(cotizacion);
      if (!rate.ok) return setError(rate.error);
      rateValue = rate.value;
    }

    try {
      if (isEditing) {
        await updateMutation.mutateAsync({
          id: investment.id_inversion,
          payload: { fecha, tipo, monto_ars: ars.value, monto_usd: usd.value, cotizacion: rateValue },
        });
      } else {
        await createMutation.mutateAsync({
          fecha,
          tipo,
          monto_ars: ars.value,
          monto_usd: usd.value,
          ...(rateValue !== undefined ? { cotizacion: rateValue } : {}),
        });
      }
      onClose();
    } catch (err) {
      setError(getApiErrorMessage(err, "No se pudo guardar la inversión."));
    }
  }

  return (
    <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-1.5">
          <Label htmlFor="inv-type">Tipo</Label>
          <Select id="inv-type" value={tipo} disabled={isSubmitting} onChange={(e) => setTipo(e.target.value as InvestmentType)}>
            {TYPES.map((t) => (
              <option key={t} value={t}>{INVESTMENT_TYPE_LABELS[t]}</option>
            ))}
          </Select>
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="inv-date">Fecha</Label>
          <Input id="inv-date" type="date" min={MIN_MOVEMENT_DATE} max={MAX_MOVEMENT_DATE} value={fecha} disabled={isSubmitting} required onChange={(e) => setFecha(e.target.value)} />
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-1.5">
          <Label htmlFor="inv-ars">Monto ARS ($)</Label>
          <Input id="inv-ars" inputMode="decimal" placeholder="120000" value={montoArs} disabled={isSubmitting} required onChange={(e) => setMontoArs(e.target.value)} />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="inv-usd">Monto USD (US$)</Label>
          <Input id="inv-usd" inputMode="decimal" placeholder="100" value={montoUsd} disabled={isSubmitting} required onChange={(e) => setMontoUsd(e.target.value)} />
        </div>
      </div>

      <div className="space-y-1.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <Label htmlFor="inv-rate">Cotización ARS/USD {!isEditing && "(opcional)"}</Label>
          {referenceQuote && (
            <button
              type="button"
              disabled={isSubmitting}
              onClick={() => setCotizacion(formatRateForInput(referenceQuote.venta))}
              className="text-xs font-medium text-primary hover:underline"
            >
              Usar {DOLLAR_RATE_LABELS[referenceQuote.tipo]} ({formatRate(referenceQuote.venta)})
            </button>
          )}
        </div>
        <Input
          id="inv-rate"
          inputMode="decimal"
          placeholder={isEditing ? "1195,50" : "Auto: ARS / USD"}
          value={cotizacion}
          disabled={isSubmitting}
          required={isEditing}
          onChange={(e) => setCotizacion(e.target.value)}
        />
      </div>

      {error && (
        <p role="alert" className="flex items-center gap-2 text-sm text-destructive">
          <AlertCircle className="h-4 w-4 shrink-0" /> {error}
        </p>
      )}

      <DialogFooter>
        <Button type="button" variant="outline" disabled={isSubmitting} onClick={onClose}>
          Cancelar
        </Button>
        <Button type="submit" disabled={isSubmitting}>
          {isSubmitting && <Loader2 className="h-4 w-4 animate-spin" />}
          {isEditing ? "Guardar cambios" : "Guardar"}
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
  const resolvedDate = defaultDate ?? getTodayArtIsoDate();
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{investment ? "Editar inversión" : "Nueva inversión"}</DialogTitle>
          <DialogDescription>Operación expresada en ARS, USD y cotización.</DialogDescription>
        </DialogHeader>
        {open && (
          <InvestmentForm
            key={investment ? `edit-${investment.id_inversion}` : `new-${resolvedDate}`}
            investment={investment}
            defaultDate={resolvedDate}
            onClose={() => onOpenChange(false)}
          />
        )}
      </DialogContent>
    </Dialog>
  );
}
