import { AlertCircle, AlertTriangle, Check, Loader2, RefreshCw } from "lucide-react";

import {
  DOLLAR_RATE_LABELS,
  RATE_SOURCE_LABELS,
  useRatesOverviewQuery,
  useRefreshRatesMutation,
} from "@/features/rates";
import {
  useSettingsQuery,
  useUpdateSettingsMutation,
  type ReferenceDollar,
} from "@/features/settings/api";
import { getApiErrorMessage } from "@/shared/api/errors";
import { Button } from "@/shared/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/shared/components/ui/card";
import { formatArtDateTime, formatDisplayDate } from "@/shared/lib/dates";
import { formatRate } from "@/shared/lib/money";
import { cn } from "@/shared/lib/utils";

const DOLLAR_OPTIONS: readonly { value: ReferenceDollar; label: string; hint: string }[] = [
  { value: "mep", label: "Dólar MEP", hint: "Cotización financiera (bolsa)." },
  { value: "oficial", label: "Dólar Oficial", hint: "Referencia bancaria oficial." },
];

export function SettingsPage() {
  const settingsQuery = useSettingsQuery();
  const updateSettings = useUpdateSettingsMutation();
  const ratesQuery = useRatesOverviewQuery();
  const refreshRates = useRefreshRatesMutation();

  const activeReference = settingsQuery.data?.dolar_referencia;
  const rates = ratesQuery.data?.items ?? [];
  const hasFallback = rates.some((quote) => quote.is_fallback);
  // Ignore a stale manual-refresh error once the background query later succeeds.
  const activeRefreshError =
    refreshRates.isError && refreshRates.submittedAt > ratesQuery.dataUpdatedAt
      ? refreshRates.error
      : null;
  const ratesError = activeRefreshError ?? ratesQuery.error;

  return (
    <div className="space-y-6">
      <header className="space-y-1">
        <h1 className="text-2xl font-semibold tracking-tight text-foreground">Configuración</h1>
        <p className="text-sm text-muted-foreground">
          Dólar de referencia y estado actual de cotizaciones (DolarAPI).
        </p>
      </header>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Dólar de referencia</CardTitle>
          <CardDescription>Se usa por defecto en cotizaciones, análisis y viajes.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          {settingsQuery.isLoading ? (
            <p className="flex items-center gap-2 text-sm text-muted-foreground">
              <Loader2 className="h-4 w-4 animate-spin" /> Cargando…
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
                    disabled={updateSettings.isPending}
                    onClick={() => {
                      if (!selected) updateSettings.mutate(option.value);
                    }}
                    className={cn(
                      "flex flex-col items-start gap-1 rounded-lg border p-4 text-left transition-colors",
                      selected ? "border-primary bg-accent/60" : "border-border hover:bg-secondary/60",
                    )}
                  >
                    <div className="flex w-full items-center justify-between">
                      <span className="text-sm font-semibold">{option.label}</span>
                      {selected && (
                        <span className="inline-flex items-center gap-1 rounded-full bg-primary/15 px-2 py-0.5 text-xs font-medium text-primary">
                          <Check className="h-3 w-3" /> Activo
                        </span>
                      )}
                    </div>
                    <span className="text-xs text-muted-foreground">{option.hint}</span>
                  </button>
                );
              })}
            </div>
          ) : null}

          {settingsQuery.data?.updated_at && (
            <p className="text-xs text-muted-foreground">
              Último cambio: {formatArtDateTime(settingsQuery.data.updated_at)} (ART)
            </p>
          )}

          {(settingsQuery.error || updateSettings.error) && (
            <p role="alert" className="flex items-center gap-2 text-sm text-destructive">
              <AlertCircle className="h-4 w-4 shrink-0" />
              {getApiErrorMessage(
                updateSettings.error ?? settingsQuery.error,
                "No se pudo guardar la preferencia.",
              )}
            </p>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex flex-row items-center justify-between gap-3">
          <div>
            <CardTitle className="text-base">Cotizaciones USD</CardTitle>
            <CardDescription>Caché de 5 min, snapshot diario y fallback automático.</CardDescription>
          </div>
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={refreshRates.isPending || ratesQuery.isLoading}
            onClick={() => refreshRates.mutate()}
          >
            <RefreshCw className={cn("h-4 w-4", refreshRates.isPending && "animate-spin")} />
            Actualizar
          </Button>
        </CardHeader>

        <CardContent className="space-y-4">
          {hasFallback && (
            <div
              role="status"
              className="flex items-start gap-2 rounded-md border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-sm text-amber-800 dark:text-amber-200"
            >
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
              DolarAPI no respondió. Se muestra el último snapshot guardado en la base.
            </div>
          )}

          {ratesError && (
            <p role="alert" className="flex items-center gap-2 text-sm text-destructive">
              <AlertCircle className="h-4 w-4 shrink-0" />
              {getApiErrorMessage(ratesError, "No hay cotizaciones disponibles.")}
            </p>
          )}

          {ratesQuery.isLoading ? (
            <p className="flex items-center gap-2 text-sm text-muted-foreground">
              <Loader2 className="h-4 w-4 animate-spin" /> Consultando cotizaciones…
            </p>
          ) : (
            <div className="grid gap-3 sm:grid-cols-2">
              {rates.map((quote) => (
                <div
                  key={quote.tipo}
                  className={cn(
                    "space-y-3 rounded-lg border p-4",
                    quote.tipo === activeReference ? "border-primary/50 bg-accent/30" : "border-border",
                  )}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-semibold">{DOLLAR_RATE_LABELS[quote.tipo]}</span>
                    <span
                      className={cn(
                        "rounded-full px-2 py-0.5 text-[11px] font-medium",
                        quote.is_fallback
                          ? "bg-amber-500/15 text-amber-800 dark:text-amber-200"
                          : "bg-secondary text-muted-foreground",
                      )}
                    >
                      {RATE_SOURCE_LABELS[quote.source]}
                    </span>
                  </div>
                  <div className="grid grid-cols-2 gap-3 tabular-nums">
                    <div>
                      <p className="text-xs text-muted-foreground">Compra</p>
                      <p className="text-lg font-semibold">
                        {quote.compra ? formatRate(quote.compra) : "—"}
                      </p>
                    </div>
                    <div>
                      <p className="text-xs text-muted-foreground">Venta</p>
                      <p className="text-lg font-semibold">{formatRate(quote.venta)}</p>
                    </div>
                  </div>
                  <p className="text-xs text-muted-foreground">
                    Snapshot {formatDisplayDate(quote.fecha)} · {formatArtDateTime(quote.actualizado_en)}
                  </p>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
