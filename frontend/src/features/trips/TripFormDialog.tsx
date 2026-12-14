import { useState, type FormEvent } from "react";
import { AlertCircle, Loader2 } from "lucide-react";

import {
  useCreateTripMutation,
  useUpdateTripMutation,
  type TripSummary,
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
import {
  getTodayArtIsoDate,
  isIsoDateWithinMovementBounds,
  MAX_MOVEMENT_DATE,
  MAX_MOVEMENT_YEAR,
  MIN_MOVEMENT_DATE,
  MIN_MOVEMENT_YEAR,
} from "@/shared/lib/dates";

interface TripFormDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  trip: TripSummary | null;
  defaultDate?: string;
  onSaved?: (saved: TripSummary) => void;
}

function TripForm({
  trip,
  defaultDate,
  onClose,
  onSaved,
}: {
  trip: TripSummary | null;
  defaultDate: string;
  onClose: () => void;
  onSaved?: (saved: TripSummary) => void;
}) {
  const createMutation = useCreateTripMutation();
  const updateMutation = useUpdateTripMutation();
  const isEditing = trip !== null;
  const isSubmitting = createMutation.isPending || updateMutation.isPending;

  const [nombre, setNombre] = useState(trip?.nombre ?? "");
  const [destino, setDestino] = useState(trip?.destino ?? "");
  const [fechaInicio, setFechaInicio] = useState(trip?.fecha_inicio ?? defaultDate);
  const [fechaFin, setFechaFin] = useState(trip?.fecha_fin ?? "");
  const [notas, setNotas] = useState(trip?.notas ?? "");
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    setError(null);

    const trimmedName = nombre.trim();
    const trimmedDest = destino.trim();
    if (!trimmedName) return setError("Ingresá un nombre para el viaje.");
    if (!trimmedDest) return setError("Ingresá un destino.");
    if (!isIsoDateWithinMovementBounds(fechaInicio)) {
      return setError(`Fecha de salida inválida (${MIN_MOVEMENT_YEAR}–${MAX_MOVEMENT_YEAR}).`);
    }
    if (fechaFin) {
      if (!isIsoDateWithinMovementBounds(fechaFin)) {
        return setError(`Fecha de regreso inválida (${MIN_MOVEMENT_YEAR}–${MAX_MOVEMENT_YEAR}).`);
      }
      if (fechaFin < fechaInicio) {
        return setError("La fecha de regreso no puede ser anterior a la de salida.");
      }
    }

    const base = { nombre: trimmedName, destino: trimmedDest, fecha_inicio: fechaInicio };
    const trimmedNotes = notas.trim();
    try {
      const saved = isEditing
        ? await updateMutation.mutateAsync({
            tripId: trip.id_viaje,
            payload: { ...base, fecha_fin: fechaFin || null, notas: trimmedNotes || null },
          })
        : await createMutation.mutateAsync({
            ...base,
            ...(fechaFin ? { fecha_fin: fechaFin } : {}),
            ...(trimmedNotes ? { notas: trimmedNotes } : {}),
          });
      onSaved?.(saved);
      onClose();
    } catch (err) {
      setError(getApiErrorMessage(err, "No se pudo guardar el viaje."));
    }
  }

  return (
    <form onSubmit={(e) => void handleSubmit(e)} className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-1.5">
          <Label htmlFor="trip-name">Nombre</Label>
          <Input
            id="trip-name"
            placeholder="Vacaciones invierno"
            maxLength={120}
            value={nombre}
            disabled={isSubmitting}
            required
            onChange={(e) => setNombre(e.target.value)}
          />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="trip-dest">Destino</Label>
          <Input
            id="trip-dest"
            placeholder="Bariloche / Madrid"
            maxLength={120}
            value={destino}
            disabled={isSubmitting}
            required
            onChange={(e) => setDestino(e.target.value)}
          />
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-1.5">
          <Label htmlFor="trip-start">Fecha de salida</Label>
          <Input
            id="trip-start"
            type="date"
            min={MIN_MOVEMENT_DATE}
            max={MAX_MOVEMENT_DATE}
            value={fechaInicio}
            disabled={isSubmitting}
            required
            onChange={(e) => setFechaInicio(e.target.value)}
          />
        </div>
        <div className="space-y-1.5">
          <Label htmlFor="trip-end">Fecha de regreso (opcional)</Label>
          <Input
            id="trip-end"
            type="date"
            min={fechaInicio || MIN_MOVEMENT_DATE}
            max={MAX_MOVEMENT_DATE}
            value={fechaFin}
            disabled={isSubmitting}
            onChange={(e) => setFechaFin(e.target.value)}
          />
        </div>
      </div>

      <div className="space-y-1.5">
        <Label htmlFor="trip-notes">Notas (opcional)</Label>
        <Input
          id="trip-notes"
          placeholder="Aerolínea, detalles o recordatorios"
          maxLength={500}
          value={notas}
          disabled={isSubmitting}
          onChange={(e) => setNotas(e.target.value)}
        />
      </div>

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
          {isEditing ? "Guardar cambios" : "Crear viaje"}
        </Button>
      </DialogFooter>
    </form>
  );
}

export function TripFormDialog({
  open,
  onOpenChange,
  trip,
  defaultDate,
  onSaved,
}: TripFormDialogProps) {
  const resolvedDate = defaultDate ?? getTodayArtIsoDate();
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{trip ? "Editar viaje" : "Nuevo viaje"}</DialogTitle>
          <DialogDescription>
            Planificación aislada del gasto mensual, con cálculo automático de ahorro.
          </DialogDescription>
        </DialogHeader>
        {open && (
          <TripForm
            key={trip ? `edit-${trip.id_viaje}` : `new-${resolvedDate}`}
            trip={trip}
            defaultDate={resolvedDate}
            onClose={() => onOpenChange(false)}
            onSaved={onSaved}
          />
        )}
      </DialogContent>
    </Dialog>
  );
}
