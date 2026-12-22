import { AlertCircle, AlertTriangle, Loader2, RefreshCw } from "lucide-react";

import {
  DOLLAR_RATE_LABELS,
  RATE_SOURCE_LABELS,
  useRatesOverviewQuery,
  useRefreshRatesMutation,
} from "@/features/rates";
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

export function RatesOverviewCard() {
  const ratesQuery = useRatesOverviewQuery();
  const refreshRates = useRefreshRatesMutation();

  const activeReference = ratesQuery.data?.dolar_referencia;
  const rates = ratesQuery.data?.items ?? [];
  const hasFallback = rates.some((quote) => quote.is_fallback);
  // Ignore a stale manual-refresh error once the background query later succeeds.
  const activeRefreshError =
    refreshRates.isError && refreshRates.submittedAt > ratesQuery.dataUpdatedAt
      ? refreshRates.error
      : null;
  const ratesError = activeRefreshError ?? ratesQuery.error;

  return (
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
          <RefreshCw
            className={cn("h-4 w-4", refreshRates.isPending && "animate-spin")}
            aria-hidden="true"
          />
          Actualizar
        </Button>
      </CardHeader>

      <CardContent className="space-y-4">
        {hasFallback && (
          <div
            role="status"
            className="flex items-start gap-2 rounded-md border border-warning/35 bg-warning/10 px-3 py-2 text-sm text-warning"
          >
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            DolarAPI no respondió. Se muestra el último snapshot guardado en la base.
          </div>
        )}

        {ratesError && (
          <p role="alert" className="flex items-center gap-2 text-sm text-destructive">
            <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
            {getApiErrorMessage(ratesError, "No hay cotizaciones disponibles.")}
          </p>
        )}

        {ratesQuery.isLoading ? (
          <p className="flex items-center gap-2 text-sm text-muted-foreground">
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> Consultando
            cotizaciones…
          </p>
        ) : rates.length > 0 ? (
          <div className="grid gap-3 sm:grid-cols-2">
            {rates.map((quote) => (
              <div
                key={quote.tipo}
                className={cn(
                  "space-y-3 rounded-lg border p-4",
                  quote.tipo === activeReference
                    ? "border-primary/40 bg-accent/50"
                    : "border-border",
                )}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm font-semibold">{DOLLAR_RATE_LABELS[quote.tipo]}</span>
                  <span
                    className={cn(
                      "rounded-full px-2 py-0.5 text-[11px] font-medium",
                      quote.is_fallback
                        ? "bg-warning/15 text-warning"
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
                  Snapshot {formatDisplayDate(quote.fecha)} ·{" "}
                  {formatArtDateTime(quote.actualizado_en)}
                </p>
              </div>
            ))}
          </div>
        ) : null}
      </CardContent>
    </Card>
  );
}
