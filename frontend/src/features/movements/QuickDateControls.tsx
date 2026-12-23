import { Calendar } from "lucide-react";

import { Input } from "@/shared/components/ui/input";
import { Label } from "@/shared/components/ui/label";
import {
  formatShortDisplayDate,
  MAX_MOVEMENT_DATE,
  MIN_MOVEMENT_DATE,
} from "@/shared/lib/dates";

interface QuickDateToggleProps {
  dateInput: string;
  defaultDate: string;
  disabled: boolean;
  onOpenEditor: () => void;
}

export function QuickDateToggle({
  dateInput,
  defaultDate,
  disabled,
  onOpenEditor,
}: QuickDateToggleProps) {
  const isTodaySelected = dateInput === defaultDate;
  return (
    <button
      type="button"
      disabled={disabled}
      onClick={onOpenEditor}
      className="inline-flex min-h-11 cursor-pointer items-center gap-1.5 rounded-md px-2.5 text-xs font-medium text-muted-foreground transition-colors hover:bg-secondary hover:text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:pointer-events-none disabled:opacity-50 sm:min-h-9 sm:px-2"
    >
      <Calendar className="h-3.5 w-3.5" aria-hidden="true" />
      <span>
        {isTodaySelected
          ? `Hoy (${formatShortDisplayDate(dateInput)})`
          : formatShortDisplayDate(dateInput)}
      </span>
      <span className="text-primary">· Cambiar</span>
    </button>
  );
}

interface QuickDateEditorProps {
  id: string;
  dateInput: string;
  defaultDate: string;
  disabled: boolean;
  onChange: (next: string | null) => void;
}

export function QuickDateEditor({
  id,
  dateInput,
  defaultDate,
  disabled,
  onChange,
}: QuickDateEditorProps) {
  const isTodaySelected = dateInput === defaultDate;
  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between gap-2">
        <Label htmlFor={id}>Fecha</Label>
        {!isTodaySelected && (
          <button
            type="button"
            disabled={disabled}
            onClick={() => onChange(null)}
            className="inline-flex min-h-11 cursor-pointer items-center rounded-md px-2 text-xs font-medium text-primary hover:underline disabled:pointer-events-none disabled:opacity-50 sm:min-h-9"
          >
            Volver a hoy
          </button>
        )}
      </div>
      <Input
        id={id}
        name="fecha"
        type="date"
        min={MIN_MOVEMENT_DATE}
        max={MAX_MOVEMENT_DATE}
        disabled={disabled}
        value={dateInput}
        onChange={(event) => onChange(event.target.value || null)}
      />
    </div>
  );
}
