import { AlertTriangle } from "lucide-react";

interface DateRangeWarningProps {
  visible: boolean;
}

/** Non-blocking warning shown when a movement date is more than 1 year away from today ART. */
export function DateRangeWarning({ visible }: DateRangeWarningProps) {
  if (!visible) {
    return null;
  }

  return (
    <div
      role="status"
      className="flex items-start gap-2 rounded-md border border-amber-300 bg-amber-50 px-3 py-2 text-xs text-amber-900"
    >
      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" aria-hidden="true" />
      <span>
        La fecha elegida está a más de 1 año de hoy. Podés guardar igual si es un registro
        histórico o futuro.
      </span>
    </div>
  );
}
