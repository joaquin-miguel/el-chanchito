import { AlertCircle, Check, Loader2 } from "lucide-react";

import {
  useSettingsQuery,
  useUpdateSettingsMutation,
  type ReferenceDollar,
} from "@/features/settings/api";
import { getApiErrorMessage } from "@/shared/api/errors";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/shared/components/ui/card";
import { cn } from "@/shared/lib/utils";

const DOLLAR_OPTIONS: readonly { value: ReferenceDollar; label: string; hint: string }[] = [
  { value: "mep", label: "Dólar MEP", hint: "Cotización financiera (bolsa)." },
  { value: "oficial", label: "Dólar Oficial", hint: "Referencia bancaria oficial." },
];

export function ReferenceDollarCard() {
  const settingsQuery = useSettingsQuery();
  const updateDollar = useUpdateSettingsMutation();

  const activeReference = settingsQuery.data?.dolar_referencia;
  const error = updateDollar.error ?? settingsQuery.error;
  const errorFallback = updateDollar.error
    ? "No se pudo guardar la preferencia."
    : "No se pudieron cargar las preferencias.";

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">Dólar de referencia</CardTitle>
        <CardDescription>
          Se usa por defecto en cotizaciones, análisis, tarjetas y viajes.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        {settingsQuery.isLoading ? (
          <p className="flex items-center gap-2 text-sm text-muted-foreground">
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> Cargando…
          </p>
        ) : activeReference ? (
          <div className="grid gap-3 sm:grid-cols-2">
            {DOLLAR_OPTIONS.map((option) => {
              const selected = activeReference === option.value;
              return (
                <button
                  key={option.value}
                  type="button"
                  aria-pressed={selected}
                  disabled={updateDollar.isPending}
                  onClick={() => {
                    if (!selected) updateDollar.mutate({ dolar_referencia: option.value });
                  }}
                  className={cn(
                    "flex cursor-pointer flex-col items-start gap-1 rounded-lg border p-4 text-left transition-colors disabled:cursor-not-allowed disabled:opacity-60",
                    selected
                      ? "border-primary bg-accent/50"
                      : "border-border hover:bg-secondary/60",
                  )}
                >
                  <div className="flex w-full items-center justify-between">
                    <span className="text-sm font-semibold">{option.label}</span>
                    {selected && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-primary/15 px-2 py-0.5 text-xs font-medium text-primary">
                        <Check className="h-3 w-3" aria-hidden="true" /> Activo
                      </span>
                    )}
                  </div>
                  <span className="text-xs text-muted-foreground">{option.hint}</span>
                </button>
              );
            })}
          </div>
        ) : null}

        {error && (
          <p role="alert" className="flex items-center gap-2 text-sm text-destructive">
            <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
            {getApiErrorMessage(error, errorFallback)}
          </p>
        )}
      </CardContent>
    </Card>
  );
}
