import { useState, type FormEvent } from "react";
import { AlertCircle, Loader2 } from "lucide-react";

import {
  MANUAL_RATE_REQUIRED_CURRENCIES,
  TRIP_CATEGORY_SUGGESTIONS,
  TRIP_CURRENCIES,
  TRIP_ITEM_STATUSES,
  TRIP_STATUS_LABELS,
  useCreateTripItemMutation,
  useUpdateTripItemMutation,
  type TripCurrency,
  type TripItem,
  type TripItemStatus,
} from "@/features/trips/api";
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
  formatMoneyForInput,
  formatRateForInput,
  parseMoneyInput,
  parseRateInput,
} from "@/shared/lib/money";

interface TripItemFormDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  tripId: number;
  item: TripItem | null;
  referenceDollarLabel: string;
}

function TripItemForm({
  tripId,
  item,
  referenceDollarLabel,
  onClose,
}: {
  tripId: number;
  item: TripItem | null;
  referenceDollarLabel: string;
  onClose: () => void;
}) {
  const createMutation = useCreateTripItemMutation();
  const updateMutation = useUpdateTripItemMutation();
  const isEditing = item !== null;
  const isSubmitting = createMutation.isPending || updateMutation.isPending;

  const [categoria, setCategoria] = useState(item?.categoria ?? "Vuelos");
  const [concepto, setConcepto] = useState(item?.concepto ?? "");
  const [monto, setMonto] = useState(item ? formatMoneyForInput(item.monto) : "");
  const [moneda, setMoneda] = useState<TripCurrency>(item?.moneda ?? "USD");
  const [estado, setEstado] = useState<TripItemStatus>(item?.estado ?? "estimado");
  const [tipoCambioManual, setTipoCambioManual] = useState(
    item?.tipo_cambio_manual ? formatRateForInput(item.tipo_cambio_manual) : "",
  );
  const [error, setError] = useState<string | null>(null);

  const needsManualRate = MANUAL_RATE_REQUIRED_CURRENCIES.has(moneda);
  const showManualRate = moneda !== "ARS";

  function handleCurrencyChange(nextCurrency: TripCurrency): void {
    setMoneda(nextCurrency);
    // Avoid carrying over a previous currency's manual exchange rate into a different currency.
    if (nextCurrency !== moneda) setTipoCambioManual("");
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    setError(null);

    const trimmedCategory = categoria.trim();
    const trimmedConcept = concepto.trim();
    if (!trimmedCategory) return setError("Ingresá una categoría.");
    if (!trimmedConcept) return setError("Ingresá un concepto.");
    const parsedAmount = parseMoneyInput(monto);
    if (!parsedAmount.ok) return setError(parsedAmount.error);

    let manualRateValue: string | null = null;
    if (showManualRate) {
      const trimmedRate = tipoCambioManual.trim();
      if (trimmedRate) {
        const parsedRate = parseRateInput(trimmedRate);
        if (!parsedRate.ok) return setError(parsedRate.error);
        manualRateValue = parsedRate.value;
      } else if (needsManualRate) {
        return setError(`Ingresá la cotización ARS por 1 ${moneda}.`);
      }
    }

    const base = {
      categoria: trimmedCategory,
      concepto: trimmedConcept,
      monto: parsedAmount.value,
      moneda,
      estado,
    };
    try {
      if (isEditing) {
        await updateMutation.mutateAsync({
          tripId,
          itemId: item.id_viaje_item,
          payload: { ...base, tipo_cambio_manual: manualRateValue },
        });
      } else {
        await createMutation.mutateAsync({
          tripId,
          payload: {
            ...base,
            ...(manualRateValue !== null ? { tipo_cambio_manual: manualRateValue } : {}),
          },
        });
      }
      onClose();
    } catch (err) {
      setError(getApiErrorMessage(err, "No se pudo guardar el ítem del viaje."));
    }
  }

  return (
    <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-1.5">
          <Label htmlFor="trip-item-cat">Categoría</Label>
          <Input
            id="trip-item-cat"
            list="trip-category-suggestions"
            placeholder="Vuelos, Alojamiento…"
            maxLength={60}
            value={categoria}
            disabled={isSubmitting}
            required
            onChange={(e) => setCategoria(e.target.value)}
          />
          <datalist id="trip-category-suggestions">
            {TRIP_CATEGORY_SUGGESTIONS.map((cat) => (
              <option key={cat} value={cat} />
            ))}
          </datalist>
        </div>

        <div className="space-y-1.5">
          <Label htmlFor="trip-item-status">Estado</Label>
          <Select
            id="trip-item-status"
            value={estado}
            disabled={isSubmitting}
            onChange={(e) => setEstado(e.target.value as TripItemStatus)}
          >
            {TRIP_ITEM_STATUSES.map((st) => (
              <option key={st} value={st}>
                {TRIP_STATUS_LABELS[st]}
              </option>
            ))}
          </Select>
        </div>
      </div>

      <div className="space-y-1.5">
        <Label htmlFor="trip-item-concept">Concepto</Label>
        <Input
          id="trip-item-concept"
          placeholder="Pasaje ida y vuelta, 5 noches hotel…"
          maxLength={120}
          value={concepto}
          disabled={isSubmitting}
          required
          onChange={(e) => setConcepto(e.target.value)}
        />
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-1.5">
          <Label htmlFor="trip-item-amount">Monto</Label>
          <Input
            id="trip-item-amount"
            type="text"
            inputMode="decimal"
            enterKeyHint="next"
            autoComplete="off"
            autoCorrect="off"
            spellCheck={false}
            placeholder="450,00"
            value={monto}
            disabled={isSubmitting}
            required
            onChange={(e) => setMonto(e.target.value)}
            className="tabular-nums"
          />
        </div>

        <div className="space-y-1.5">
          <Label htmlFor="trip-item-currency">Moneda</Label>
          <Select
            id="trip-item-currency"
            value={moneda}
            disabled={isSubmitting}
            onChange={(e) => handleCurrencyChange(e.target.value as TripCurrency)}
          >
            {TRIP_CURRENCIES.map((code) => (
              <option key={code} value={code}>
                {code}
              </option>
            ))}
          </Select>
        </div>
      </div>

      {showManualRate && (
        <div className="space-y-1.5">
          <Label htmlFor="trip-item-rate">
            Tipo de cambio ARS / {moneda} {needsManualRate ? "(obligatorio)" : "(opcional)"}
          </Label>
          <Input
            id="trip-item-rate"
            type="text"
            inputMode="decimal"
            enterKeyHint="done"
            autoComplete="off"
            autoCorrect="off"
            spellCheck={false}
            placeholder={
              moneda === "USD"
                ? `Vacío = dólar ${referenceDollarLabel} vigente`
                : `ARS por 1 ${moneda}`
            }
            value={tipoCambioManual}
            disabled={isSubmitting}
            required={needsManualRate}
            onChange={(e) => setTipoCambioManual(e.target.value)}
            className="tabular-nums"
          />
        </div>
      )}

      {error && (
        <p role="alert" className="flex items-center gap-2 text-sm text-destructive">
          <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
          {error}
        </p>
      )}

      <DialogFooter>
        <Button type="button" variant="outline" disabled={isSubmitting} onClick={onClose}>
          Cancelar
        </Button>
        <Button type="submit" disabled={isSubmitting}>
          {isSubmitting && <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />}
          {isEditing ? "Guardar cambios" : "Agregar ítem"}
        </Button>
      </DialogFooter>
    </form>
  );
}

export function TripItemFormDialog({
  open,
  onOpenChange,
  tripId,
  item,
  referenceDollarLabel,
}: TripItemFormDialogProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{item ? "Editar ítem del viaje" : "Nuevo ítem del viaje"}</DialogTitle>
          <DialogDescription>
            Cargá gastos estimados, reservados o pagados en cualquiera de las 6 monedas.
          </DialogDescription>
        </DialogHeader>
        {open && (
          <TripItemForm
            key={item ? `edit-item-${item.id_viaje_item}` : `new-item-${tripId}`}
            tripId={tripId}
            item={item}
            referenceDollarLabel={referenceDollarLabel}
            onClose={() => onOpenChange(false)}
          />
        )}
      </DialogContent>
    </Dialog>
  );
}
