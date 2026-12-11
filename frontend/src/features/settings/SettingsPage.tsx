import { useState } from "react";
import { AlertCircle, AlertTriangle, Check, Loader2, RefreshCw } from "lucide-react";

import {
  DOLLAR_RATE_LABELS,
  RATE_SOURCE_LABELS,
  useRatesOverviewQuery,
  useRefreshRatesMutation,
  type DollarRateType,
} from "@/features/rates";
import type { ReferenceDollar } from "@/features/settings/api";
import {
  useSettingsQuery,
  useUpdateSettingsMutation,
} from "@/features/settings/queries";
import { getApiErrorMessage } from "@/shared/api/errors";
import { Button } from "@/shared/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/shared/components/ui/card";
import { formatArtDateTime, formatDisplayDate } from "@/shared/lib/dates";
import { formatRate } from "@/shared/lib/money";
import { cn } from "@/shared/lib/utils";

const DOLLAR_OPTIONS: readonly {
  value: ReferenceDollar;
  label: string;
  description: string;
}[] = [
  {
    value: "mep",
    label: "Dólar MEP",
    description: "Cotización financiera (bolsa). Recomendada como referencia personal.",
  },
  {
    value: "oficial",
    label: "Dólar Oficial",
    description: "Tipo de cambio oficial de referencia bancaria.",
  },
];

export function SettingsPage() {
  const settingsQuery = useSettingsQuery();
  const updateSettingsMutation = useUpdateSettingsMutation();
  const ratesQuery = useRatesOverviewQuery();
  const refreshRatesMutation = useRefreshRatesMutation();

  const [saveFeedback, setSaveFeedback] = useState<string | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [refreshError, setRefreshError] = useState<string | null>(null);

  const activeReference: DollarRateType = settingsQuery.data?.dolar_referencia ?? "mep";
  const rates = ratesQuery.data?.items ?? [];
  const hasFallback = rates.some((quote) => quote.is_fallback);

  async function handleSelectReference(nextReference: ReferenceDollar): Promise<void> {
    if (nextReference === activeReference || updateSettingsMutation.isPending) {
      return;
    }
    setSaveFeedback(null);
    setSaveError(null);
    try {
      await updateSettingsMutation.mutateAsync({ dolar_referencia: nextReference });
      setSaveFeedback(`Dólar de referencia actualizado a ${DOLLAR_RATE_LABELS[nextReference]}.`);
    } catch (error) {
      setSaveError(getApiErrorMessage(error, "No se pudo guardar la preferencia."));
    }
  }

  async function handleRefreshRates(): Promise<void> {
    setRefreshError(null);
    try {
      await refreshRatesMutation.mutateAsync();
    } catch (error) {
      setRefreshError(
        getApiErrorMessage(error, "No se pudo actualizar la cotización desde DolarAPI."),
      );
    }
  }

  return (
    <div className="space-y-6">
      <header className="space-y-1">
        <h1 className="text-2xl font-semibold tracking-tight text-foreground">Configuración</h1>
        <p className="text-sm text-muted-foreground">
          Preferencias de referencia cambiaria y estado actual de cotizaciones (DolarAPI).
        </p>
      </header>

      {/* Reference dollar preference */}
      <Card>
        <CardHeader>
          <CardTitle className="text-base">Dólar de referencia</CardTitle>
          <CardDescription>
            Elegí qué tipo de cambio usar por defecto para valuaciones y carga de inversiones.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {settingsQuery.isLoading ? (
            <div className="flex items-center gap-2 text-sm text-muted-foreground">
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              Cargando preferencias…
            </div>
          ) : settingsQuery.isError ? (
            <div
              role="alert"
              className="flex items-start gap-2 rounded-md border border-destructive/30 bg-destructive/10 px-3 py-2 text-sm text-destructive"
            >
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <span>
                {getApiErrorMessage(settingsQuery.error, "No se pudieron cargar las preferencias.")}
              </span>
            </div>
          ) : (
            <div className="grid gap-3 sm:grid-cols-2">
              {DOLLAR_OPTIONS.map((option) => {
                const selected = activeReference === option.value;
                return (
                  <button
                    key={option.value}
                    type="button"
                    disabled={updateSettingsMutation.isPending}
                    aria-pressed={selected}
                    onClick={() => void handleSelectReference(option.value)}
                    className={cn(
                      "flex flex-col items-start gap-1 rounded-lg border p-4 text-left transition-colors",
                      selected
                        ? "border-primary bg-accent/60 text-foreground"
                        : "border-border bg-card text-foreground hover:bg-secondary/60",
                    )}
                  >
                    <div className="flex w-full items-center justify-between gap-2">
                      <span className="text-sm font-semibold">{option.label}</span>
                      {selected && (
                        <span className="inline-flex items-center gap-1 rounded-full bg-primary/15 px-2 py-0.5 text-xs font-medium text-primary">
                          <Check className="h-3 w-3" aria-hidden="true" />
                          Activo
                        </span>
                      )}
                    </div>
                    <span className="text-xs text-muted-foreground">{option.description}</span>
                  </button>
                );
              })}
            </div>
          )}

          {settingsQuery.data?.updated_at && (
            <p className="text-xs text-muted-foreground">
              Último cambio: {formatArtDateTime(settingsQuery.data.updated_at)} (ART)
            </p>
          )}

          {saveFeedback && (
            <p className="text-xs font-medium text-primary" role="status">
              {saveFeedback}
            </p>
          )}

          {saveError && (
            <div
              role="alert"
              className="flex items-start gap-2 rounded-md border border-destructive/30 bg-destructive/10 px-3 py-2 text-sm text-destructive"
            >
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <span>{saveError}</span>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Current exchange rates */}
      <Card>
        <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="space-y-1">
            <CardTitle className="text-base">Cotizaciones USD</CardTitle>
            <CardDescription>
              Consultadas a DolarAPI con caché de 5 minutos, snapshot diario y respaldo automático.
            </CardDescription>
          </div>
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={refreshRatesMutation.isPending || ratesQuery.isLoading}
            onClick={() => void handleRefreshRates()}
          >
            <RefreshCw
              className={cn("h-4 w-4", refreshRatesMutation.isPending && "animate-spin")}
              aria-hidden="true"
            />
            {refreshRatesMutation.isPending ? "Actualizando…" : "Actualizar"}
          </Button>
        </CardHeader>

        <CardContent className="space-y-4">
          {hasFallback && (
            <div
              role="status"
              className="flex items-start gap-2 rounded-md border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-sm text-amber-800 dark:text-amber-200"
            >
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <span>
                DolarAPI no respondió. Se muestra el último snapshot guardado en PostgreSQL.
              </span>
            </div>
          )}

          {(refreshError || ratesQuery.isError) && (
            <div
              role="alert"
              className="flex items-start gap-2 rounded-md border border-destructive/30 bg-destructive/10 px-3 py-2 text-sm text-destructive"
            >
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <span>
                {refreshError ??
                  getApiErrorMessage(
                    ratesQuery.error,
                    "No hay cotizaciones disponibles en este momento.",
                  )}
              </span>
            </div>
          )}

          {ratesQuery.isLoading ? (
            <div className="flex items-center gap-2 text-sm text-muted-foreground">
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              Consultando cotizaciones…
            </div>
          ) : (
            <div className="grid gap-3 sm:grid-cols-2">
              {rates.map((quote) => {
                const isReference = quote.tipo === activeReference;
                return (
                  <div
                    key={quote.tipo}
                    className={cn(
                      "rounded-lg border p-4 space-y-3",
                      isReference ? "border-primary/50 bg-accent/30" : "border-border bg-card",
                    )}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm font-semibold text-foreground">
                        {DOLLAR_RATE_LABELS[quote.tipo]}
                      </span>
                      <div className="flex items-center gap-1.5">
                        {isReference && (
                          <span className="rounded-full bg-primary/15 px-2 py-0.5 text-[11px] font-medium text-primary">
                            Referencia
                          </span>
                        )}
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
                    </div>

                    <div className="grid grid-cols-2 gap-3">
                      <div>
                        <p className="text-xs text-muted-foreground">Compra</p>
                        <p className="text-lg font-semibold tabular-nums text-foreground">
                          {quote.compra ? formatRate(quote.compra) : "—"}
                        </p>
                      </div>
                      <div>
                        <p className="text-xs text-muted-foreground">Venta</p>
                        <p className="text-lg font-semibold tabular-nums text-foreground">
                          {formatRate(quote.venta)}
                        </p>
                      </div>
                    </div>

                    <p className="text-xs text-muted-foreground">
                      Snapshot {formatDisplayDate(quote.fecha)} · Act.{" "}
                      {formatArtDateTime(quote.actualizado_en)} (ART)
                    </p>
                  </div>
                );
              })}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
